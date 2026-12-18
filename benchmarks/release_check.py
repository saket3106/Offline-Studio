"""The fixed check before a release: the same steps, in the same order, on the app's real code and real models.

    python benchmarks/release_check.py NAME [--minutes 480] [--only chat,voice,...] [--no-image]

It opens the real window (without a screen), backend, chat model, speech recognition, voice, picture model and document
reader on a temporary profile. It refuses while Offline Studio is open and never opens UserData. Nothing is played aloud,
nothing on the PC is opened or pressed: PC requests are planned, not run. With --minutes the steps repeat until the time
is up (8 hours = 480). It really ends the model process in mid-answer, the speech server and the page process, and sends
the window Windows' own sleep and wake messages; it does not put the PC to sleep and it has no microphone. Those two, and
the sound itself, need a person: see the list it prints last.

Every step says ok or FAIL with its measurement. Results: benchmarks/results/release-NAME.json (not in git).
"""
import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
import tempfile
import threading
import time
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
ROOT = SOURCE.parent
GiB, MiB = 1024 ** 3, 1024 ** 2
BY_HAND = ['Speak to it with a real microphone and hear the answer', 'Let the PC sleep during an answer and while idle, then wake it',
           'Unplug the charger / switch the graphics card during use', 'Start, use and close the installed program, not the source']


class Watch(threading.Thread):
    """Once a second: free RAM, this app's processes and their memory, engines running at the same time."""
    ENGINES = ('llama-server.exe', 'whisper-server.exe', 'sd-cli.exe')

    def __init__(self, psutil, gpu):
        super().__init__(daemon=True)
        self.ps, self.gpu, self.rows, self.ending = psutil, gpu, [], threading.Event()
        self.twice = []

    def run(self):
        me = self.ps.Process()
        while not self.ending.wait(1):
            used, names = 0, []
            for p in [me, *me.children(recursive=True)]:
                try:
                    used += p.memory_info().rss
                    names.append(p.name().lower())
                except self.ps.Error:
                    continue
            for name in self.ENGINES:
                if names.count(name) > 1:
                    self.twice.append((round(time.monotonic()), name, names.count(name)))
            self.rows.append((time.monotonic(), self.ps.virtual_memory().available, used, self.gpu().get('used') or 0, len(names)))

    def summary(self, since=0):
        rows = [r for r in self.rows if r[0] >= since] or self.rows
        low = min(rows, key=lambda r: r[1])
        return {'freeRamLowestGB': round(low[1] / GiB, 2), 'appRamThenGB': round(low[2] / GiB, 2), 'appRamHighestGB': round(max(r[2] for r in rows) / GiB, 2),
                'gpuHighestGB': round(max(r[3] for r in rows) / GiB, 2), 'processesHighest': max(r[4] for r in rows), 'secondsUnder1GB': sum(r[1] < GiB for r in rows)}


class Check:
    def __init__(self, psutil, minutes):
        self.ps, self.minutes, self.steps, self.kept = psutil, minutes, [], {}
        self.profile = Path(tempfile.mkdtemp(prefix='os-release-check-'))
        os.environ.update(OFFLINE_GPT_DATA_DIR=str(self.profile), QT_QPA_PLATFORM='offscreen', OFFLINE_STUDIO_DEV_UI_DIR=str(SOURCE / 'ui'),
                          QTWEBENGINE_CHROMIUM_FLAGS='--mute-audio --disable-gpu')
        os.environ.setdefault('OFFLINE_STUDIO_DEV_APP_DIR', str(ROOT / 'Application'))
        sys.path.insert(0, str(SOURCE))
        self.chat = ROOT / 'Models' / 'Chat' / 'Qwen3.5-9B-Q4_K_M.gguf'
        self.other = ROOT / 'Models' / 'Chat' / 'Qwen3-4B-Q4_K_M.gguf'
        self.config = self.profile / 'offline_gpt_config.json'
        self.config.write_text(json.dumps({'gpt_oss_gguf': str(self.chat), 'chat_model': self.chat.stem, 'chat_context': 16384, 'chat_context_v2': True,
                                           'diagnostics_enabled': False, 'intelligence_mode': 'offline', 'ui_welcome': 'done', 'model_warm_start': 'off',
                                           'auto_speak': False, 'summon_shortcut': False}), encoding='utf-8')
        started = time.perf_counter()
        import app
        from integrated_runtime import gpu_status_snapshot
        from PySide6.QtWidgets import QApplication
        self.app, self.qt = app, QApplication.instance() or QApplication([])
        assert Path(app.DATA_DIR) == self.profile.resolve(), 'must run on the temporary profile'
        self.watch = Watch(psutil, gpu_status_snapshot)
        self.free_before = psutil.virtual_memory().available
        self.backend = app.App(); self.backend.hide()
        self.window = app.DesktopWindow(self.backend); self.bridge = self.window.bridge
        self.window.view.page().setAudioMuted(True)
        self.window.show()
        self.backend.memory_watch.start(); app.warm_status(self.backend.engines)
        self.longest = 0.0
        self.turn = 0.0
        self.stalls = []
        threading.Thread(target=self._stalls, args=(threading.get_ident(),), daemon=True).start()
        self.notices = []
        self.bridge.event.connect(self._event)
        self.replies = {}
        ready = self.pump(lambda: self.js('document.querySelector("textarea")!==null') is True, 60)
        self.note('startup', ready, seconds=round(time.perf_counter() - started, 1))
        self.watch.start()

    # --- helpers
    def _event(self, raw):
        if '"notice"' in raw or '"backgroundReply"' in raw:
            event = json.loads(raw)
            if event.get('type') == 'notice': self.notices.append(event['text'])
            if event.get('type') == 'backgroundReply': self.replies[event['id']] = json.loads(event['reply'])

    def _stalls(self, window_thread):
        """Where the window's thread was, 150 and 400 ms into a turn of the window that does not end."""
        seen = None
        while True:
            time.sleep(.02)
            turn = self.turn; late = time.perf_counter() - turn if turn else 0
            step = 400 if late > .4 else 150 if late > .15 else 0
            if not step or seen == (turn, step): continue
            seen = (turn, step); frame = sys._current_frames().get(window_thread); stack = []
            while frame and len(stack) < 18:
                stack.append(f'{Path(frame.f_code.co_filename).name}:{frame.f_lineno} {frame.f_code.co_name}'); frame = frame.f_back
            self.stalls.append({'afterMs': step, 'step': len(self.steps), 'stack': stack})

    def pump(self, until, seconds):
        """Runs the window; remembers the longest time it was not drawn."""
        end = time.perf_counter() + seconds
        while time.perf_counter() < end:
            before = self.turn = time.perf_counter()
            self.qt.processEvents()
            self.turn = 0.0
            self.longest = max(self.longest, time.perf_counter() - before)
            if until(): return True
            time.sleep(.004)
        return False

    def js(self, code):
        box = []
        self.window.view.page().runJavaScript(code, box.append)
        end = time.perf_counter() + 5
        while not box and time.perf_counter() < end:
            self.qt.processEvents(); time.sleep(.004)
        return box[0] if box else None

    def note(self, step, ok, **more):
        row = {'step': step, 'ok': bool(ok), **more}
        self.steps.append(row)
        print('ok  ' if ok else 'FAIL', step, {k: v for k, v in more.items() if k != 'answer'}, '' if ok else str(more.get('answer', ''))[:200], flush=True)
        return ok

    def rows(self):
        return self.backend.store.messages(self.backend.current)

    def ask(self, text, files=(), limit=300, during=None):
        count = len(self.rows()) if self.backend.current else 0
        started = time.perf_counter(); self.longest = 0.0
        self.backend.send(text, json.dumps([str(f) for f in files]))
        def done():
            if during: during()
            rows = self.rows()
            return not self.backend.busy and len(rows) > count and rows[-1][0] == 'assistant'
        finished = self.pump(done, limit)
        rows = self.rows(); answer = rows[-1][1] if rows and rows[-1][0] == 'assistant' else ''
        if finished and answer:
            self.kept.setdefault(self.backend.current, []).append(hashlib.sha256(answer.encode()).hexdigest())
        return {'seconds': round(time.perf_counter() - started, 1), 'longestFreezeMs': round(self.longest * 1000), 'answer': answer, 'finished': finished}

    def worker(self, worker, seconds=120):
        worker.start(); return self.pump(lambda: worker.isFinished(), seconds)

    def engine_process(self):
        runtime = self.backend.engines.runtime
        return getattr(runtime, 'process', None) if runtime else None

    # --- steps
    def step_chat(self):
        self.backend.new_chat()
        for text, want in (('What is the capital of Australia? One word.', 'Canberra'), ('What is 15% of 850?', r'127\.5'),
                           ('And which country did I ask about first?', 'Australia')):
            r = self.ask(text); self.note('chat', r.pop('finished') and re.search(want, r['answer'], re.I), **r)

    def step_pc(self):
        """Typed PC requests are understood while the window stays drawn. Nothing is started."""
        host = self.bridge._assistant_host(); self.bridge._assistant_agent()
        for text, want in (('open notepad', True), ('could you get the thing for writing notes going', None), ('why is the sky blue', False)):
            ident = f'check-{len(self.steps)}'; self.longest = 0.0; started = time.perf_counter()
            sent = json.loads(self.bridge.askInBackground(ident, 'assistantPlan', json.dumps([text])))
            got = sent['ok'] and self.pump(lambda: ident in self.replies, 30)
            reply = self.replies.pop(ident, {}); card = reply.get('card') or reply.get('run') or reply.get('steps')
            for item in list(getattr(host, 'cards', {}).values()):
                if item.get('status') in ('ready', 'pending', 'awaiting'): host.cancel(item['id'])
            ok = got and self.longest < .25 and (want is None or bool(card) == want)
            self.note('pc request', ok, seconds=round(time.perf_counter() - started, 2), longestFreezeMs=round(self.longest * 1000), understood=bool(card), answer=json.dumps(reply)[:200])

    def speech_samples(self):
        sys.path.insert(0, str(SOURCE / 'benchmarks'))
        from studio_live import spoken
        text = 'The quick brown fox jumps over the lazy dog near the river.'
        return spoken([text], Path(os.environ['OFFLINE_STUDIO_DEV_APP_DIR']) / 'kokoro', Path(tempfile.gettempdir()) / 'offline-studio-voice-bench', 'af_heart')[text]

    def step_voice(self):
        """A spoken sentence (made by the bundled voice) goes through the real speech recognition."""
        self.longest = 0.0; started = time.perf_counter()
        worker = self.app.WhisperTranscriptionWorker(self.speech_samples().tobytes(), 16000, self.app.load_config())
        worker.engine = self.backend.engines; heard, errors = [], []
        worker.completed.connect(heard.append); worker.failed.connect(errors.append)
        self.worker(worker); self.pump(lambda: heard or errors, 5)
        text = ' '.join(heard)
        self.note('voice input', 'lazy dog' in text.lower(), seconds=round(time.perf_counter() - started, 2), backend=worker.metrics.get('selectedBackend'), answer=text or errors)

    def step_speech(self):
        """Three replies in quick succession: only the last is spoken, whole, and nothing fails without a word. No sound."""
        speech = self.bridge._speech_controller() if hasattr(self.bridge, '_speech_controller') else self.bridge.speech
        made = []
        keep = None
        if speech is not None:
            keep, speech._play_next = speech._play_next, lambda: None
        started = time.perf_counter(); replies = []
        for i in range(3):
            replies.append(json.loads(self.bridge.speakResponse(str(i), f'This is answer number {i}. It has a second sentence, and then it is over.')))
            speech = self.bridge.speech
            if keep is None and speech is not None: keep, speech._play_next = speech._play_next, lambda: None
            self.pump(lambda: False, .1)
        done = self.pump(lambda: speech.token and len(speech.ready) >= len(speech.chunks) > 0 or speech.state == 'error', 60)
        made = len(speech.ready)
        ok = done and speech.state != 'error' and speech.message_id == '2' and not any(r.get('error') for r in replies)
        self.note('spoken answer', ok, seconds=round(time.perf_counter() - started, 2), sentences=made, answer=speech.error or replies)
        speech.stop()
        if keep is not None: speech._play_next = keep

    def step_document(self):
        path = self.profile / 'trip.txt'
        path.write_text('Trip plan\n\nThe boat leaves from pier 7 at 06:45.\nThe hotel is called Blue Heron.\nBring the green folder.\n', encoding='utf-8')
        self.backend.new_chat(); r = self.ask('When does the boat leave and from where?', files=[path])
        self.note('document', r.pop('finished') and '6:45' in r['answer'] and '7' in r['answer'], **r)

    def step_switch(self):
        for model in (self.other, self.chat):
            assert self.bridge.newChatWithModel(str(model)), 'no conversation'
            r = self.ask('Name one fruit that is red. One word.')
            loaded = Path(str(getattr(self.backend.engines.runtime, 'model_path', ''))).name
            self.note('model switch', r.pop('finished') and loaded == model.name and len(r['answer']) > 2 and r['seconds'] > .1, model=loaded, **r)

    def step_image(self):
        self.backend.new_chat(); since = time.monotonic()
        had = {p.name for p in self.profile.rglob('flux_*.png')}
        r = self.ask('Generate an image of a red apple on a white table, 512x512', limit=900)
        made = [p for p in self.profile.rglob('flux_*.png') if p.name not in had and p.stat().st_size > 20000]
        self.note('picture', r.pop('finished') and made and 'Finished' in r['answer'], **self.watch.summary(since), **r)

    def step_lost_model(self):
        """The model process is ended in the middle of an answer, and once while idle."""
        self.backend.new_chat(); victim = []
        def kill():  # two seconds after the first words
            process, runtime = self.engine_process(), self.backend.engines.runtime
            begun = getattr(runtime, 'last_stream_at', 0) or 0
            if not victim and process and begun > asked:
                first.append(time.monotonic())
                if time.monotonic() - first[0] > 2: victim.append(process.pid); process.kill()
        asked, first = time.monotonic(), []
        started = time.perf_counter()
        r = self.ask('Explain in about 300 words how a lighthouse works.', during=kill)
        words = len(r['answer'].split()); marked = 'Response incomplete' in r['answer']
        self.note('model lost in an answer', r.pop('finished') and victim and (words > 150 or marked), words=words, markedIncomplete=marked, **r)
        process = self.engine_process()
        if process: process.kill()
        self.pump(lambda: False, 1); r = self.ask('Name the largest planet. One word.')
        self.note('model lost while idle', r.pop('finished') and process and 'jupiter' in r['answer'].lower() and r['seconds'] > .1, **r)
        # Once while it is loading: the same engine again, not the slow one for the rest of the day.
        self.backend.engines._unload_chat(); hit = []
        def kill_loading():
            process, runtime = self.engine_process(), self.backend.engines.runtime
            if not hit and process and process.poll() is None and self.backend.engines.chat_load_state != 'ready': hit.append(process.pid); process.kill()
        self.backend.new_chat(); r = self.ask('Name the coldest continent. One word.', during=kill_loading)
        same = not getattr(self.backend.engines.runtime, 'engine_routes', {})
        self.note('model lost while loading', r.pop('finished') and hit and same and 'antarctica' in r['answer'].lower(), normalEngineKept=same, **r)
        self.backend.engines._engine_losses = []  # the check itself ended them; the limit has its own test

    def step_lost_speech_server(self):
        process = self.app._WARM_WHISPER.get('process')
        if process and process.poll() is None: process.kill()
        self.step_voice()

    def step_lost_page(self):
        pid = self.window.view.page().renderProcessPid(); started = time.perf_counter()
        self.ps.Process(pid).kill()
        back = self.pump(lambda: self.window.view.page().renderProcessPid() not in (0, pid), 20) and self.pump(lambda: self.js('document.querySelector("textarea")!==null') is True, 30)
        self.note('page lost', back, seconds=round(time.perf_counter() - started, 1)); self.window._page_losses = []

    def step_sleep(self):
        """Windows' own messages; the model must still answer afterwards, or be replaced."""
        sleep = self.app.PowerFilter(lambda: self.app.before_sleep(self.window), lambda: self.app.after_wake(self.window, 1))
        self.app._woke[0] = -1e9
        sleep.handles(sleep.WM_POWERBROADCAST, sleep.SUSPEND); self.pump(lambda: False, 1)
        sleep.handles(sleep.WM_POWERBROADCAST, 0x0012); sleep.handles(sleep.WM_POWERBROADCAST, 0x0007)
        self.pump(lambda: not any(t.name == 'after-wake' for t in threading.enumerate()), 60)
        r = self.ask('Name the planet closest to the sun. One word.'); self.note('after sleep and wake messages', r.pop('finished') and 'mercury' in r['answer'].lower() and r['seconds'] > .1, **r)

    def data(self):
        """Every finished answer is still in the database, read by a fresh connection."""
        found = set()
        for db in self.profile.glob('*.sqlite3'):
            con = sqlite3.connect(f'file:{db.as_posix()}?mode=ro', uri=True)
            try: found |= {hashlib.sha256(str(r[0]).encode()).hexdigest() for r in con.execute('SELECT content FROM messages')}
            finally: con.close()
        want = [h for rows in self.kept.values() for h in rows]
        self.note('data kept', want and all(h in found for h in want), answers=len(want), missing=sum(h not in found for h in want))

    def close(self):
        children = self.ps.Process().children(recursive=True); hidden = []
        started = time.perf_counter(); self.window.close()
        def gone():
            if not self.window.isVisible() and not hidden: hidden.append(time.perf_counter() - started)
            return self.window._allow_close
        done = self.pump(gone, 30); seconds = time.perf_counter() - started; time.sleep(1)
        left = [p.name() for p in children if p.is_running() and p.name().lower() in Watch.ENGINES]
        self.note('shutdown', done and not left, windowGoneSeconds=round(hidden[0], 2) if hidden else None, seconds=round(seconds, 2), enginesLeft=left)


ORDER = ['chat', 'pc', 'voice', 'speech', 'document', 'switch', 'image', 'lost_model', 'lost_speech_server', 'lost_page', 'sleep']


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('name'); ap.add_argument('--minutes', type=float, default=0); ap.add_argument('--only', default=''); ap.add_argument('--no-image', action='store_true')
    ap.add_argument('--settle', type=float, default=0, help='seconds the window runs before the first step (a person starts a few seconds after the window shows)')
    args = ap.parse_args()
    import psutil
    if any((p.info['name'] or '').lower() == 'offline studio.exe' for p in psutil.process_iter(['name'])):
        sys.exit('Offline Studio is open: close it first.')
    order = [s for s in ORDER if (not args.only or s in args.only.split(',')) and not (args.no_image and s == 'image')]
    started = time.monotonic(); check = Check(psutil, args.minutes); rounds = 0
    if args.settle: check.pump(lambda: False, args.settle)
    path = SOURCE / 'benchmarks' / 'results' / f'release-{args.name}.json'; path.parent.mkdir(exist_ok=True)

    def save():
        path.write_text(json.dumps({'name': args.name, 'settleSeconds': args.settle, 'when': time.strftime('%Y-%m-%d %H:%M'), 'minutes': round((time.monotonic() - started) / 60, 1), 'rounds': rounds,
                                    'failed': sum(not s['ok'] for s in check.steps), 'freeRamBeforeGB': round(check.free_before / GiB, 2), 'memory': check.watch.summary(),
                                    'memoryLevel': check.backend.memory_watch.level, 'sameEngineTwice': check.watch.twice, 'notices': check.notices, 'stalls': check.stalls, 'steps': check.steps,
                                    'notCoveredHere': BY_HAND}, indent=1, ensure_ascii=False), encoding='utf-8')
    while True:
        for step in order:
            try: getattr(check, 'step_' + step)()
            except Exception as exc:
                import traceback
                check.note(step, False, answer=f'{type(exc).__name__}: {exc}', where=traceback.format_exc().strip().splitlines()[-3].strip()[:120])
            save()
        rounds += 1
        if time.monotonic() - started >= args.minutes * 60: break
    check.data(); check.close(); check.note('never two of the same engine', not check.watch.twice, seen=check.watch.twice[:5]); check.watch.ending.set(); save()
    print('\nmemory', check.watch.summary(), '\nfailed', sum(not s['ok'] for s in check.steps), 'of', len(check.steps), 'in', rounds, 'round(s);', path.name)
    print('Still to do by hand:', *BY_HAND, sep='\n  - '); sys.stdout.flush(); os._exit(int(any(not s['ok'] for s in check.steps)))


if __name__ == '__main__':
    main()
