"""Phone access on the home network (owner 2026-12-01: "use it from my phone").

Off by default. When the person turns it on in Settings > Desktop & startup, a small page is served on this PC's
private network address only (never on a public interface, never through the internet). A phone opens the address,
types the 6-digit code shown on the PC, and can chat with the model loaded on this PC. Answers come from this PC;
the phone keeps the conversation in its own browser storage and nothing is sent anywhere else. Each finished exchange
is also handed to `on_exchange(conversation, messages, reply)`, which keeps phone chats in the PC's chat history
(2026-12-02; the owner can turn that off in Settings).

Protections: private client addresses only, Host header must be the served address (DNS rebinding), pairing code with a
lockout after wrong tries, HttpOnly SameSite=Strict session cookie plus a custom request header (CSRF), bounded bodies,
a strict Content-Security-Policy, and a new code (revoking every paired phone) whenever the person asks or restarts.
"""
from __future__ import annotations

import http.server
import ipaddress
import json
import secrets
import socket
import threading
import time
from typing import Callable

DEFAULT_PORT = 47615
MAX_BODY = 64 * 1024
MAX_MESSAGES = 40
MAX_MESSAGE_CHARS = 8000
LOCKOUT_TRIES = 5
LOCKOUT_SECONDS = 60
CODE_TRIES = 30  # wrong codes from all addresses together before a new code replaces the old one
COOKIE = 'studio_phone'


def private_ipv4_addresses() -> list[str]:
    """This PC's private IPv4 addresses (home network), without sending anything."""
    found = []
    try:
        infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
    except OSError:
        infos = []
    for info in infos:
        address = info[4][0]
        ip = ipaddress.ip_address(address)
        if allowed_client(address) and not ip.is_loopback and not ip.is_link_local and address not in found:
            found.append(address)
    # 192.168.x.x first: the usual home router range; virtual adapters (WSL, Hyper-V) tend to use 172.x.
    return sorted(found, key=lambda a: (not a.startswith('192.168.'), not a.startswith('10.'), a))


HOME_NETWORKS = tuple(ipaddress.ip_network(n) for n in (
    '10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '127.0.0.0/8', 'fc00::/7', 'fe80::/10', '::1/128'))


def allowed_client(address: str) -> bool:
    """Home-network (RFC 1918 / unique-local) and loopback addresses only. ipaddress' is_private also accepts
    documentation and other special ranges, so the list is explicit."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    if getattr(ip, 'ipv4_mapped', None):
        ip = ip.ipv4_mapped
    return any(ip in network for network in HOME_NETWORKS if network.version == ip.version)


class PhoneAccess:
    """The phone server. `answer(messages, on_token, cancel_event) -> str` runs one reply on this PC's model."""

    def __init__(self, answer: Callable, host: str | None = None, port: int = DEFAULT_PORT,
                 on_exchange: Callable | None = None):
        self.answer = answer
        self.on_exchange = on_exchange
        self.host = host
        self.port = port
        self.code = ''
        self.tokens: set[str] = set()
        self.failures: dict[str, list[float]] = {}
        self.wrong = 0
        self.fixed_host = host is not None
        self.lock = threading.Lock()
        self.server = None
        self.thread = None
        self.error = ''

    # Life cycle -------------------------------------------------------------------------------------------------
    @property
    def running(self) -> bool:
        return self.server is not None

    @property
    def url(self) -> str:
        return f'http://{self.host}:{self.port}/' if self.running else ''

    def new_code(self) -> str:
        with self.lock:
            self.code = f'{secrets.randbelow(1_000_000):06d}'
            self.tokens.clear()  # every paired phone has to pair again
            self.failures.clear()
        return self.code

    def start(self) -> bool:
        if self.running:
            return True
        self.error = ''
        # Asked again at every start: the router may have given this PC another address since the last one.
        hosts = [self.host] if self.fixed_host else private_ipv4_addresses()
        if not hosts:
            self.error = 'This PC is not on a home network (no private network address was found).'
            return False
        handler = _handler(self)
        for host in hosts:
            for port in range(self.port, self.port + 10):
                try:
                    server = http.server.ThreadingHTTPServer((host, port), handler)
                except OSError:
                    continue
                server.daemon_threads = True
                self.server, self.host, self.port = server, host, server.server_address[1]  # port 0 = any free port
                self.new_code()
                self.thread = threading.Thread(target=server.serve_forever, name='phone-access', daemon=True)
                self.thread.start()
                return True
        self.error = 'No free network port was found for phone access.'
        return False

    def stop(self) -> None:
        server, self.server = self.server, None
        with self.lock:
            self.tokens.clear()
            self.code = ''
        if server is not None:
            server.shutdown()
            server.server_close()

    # Pairing ----------------------------------------------------------------------------------------------------
    def pair(self, client: str, code: str) -> str | None:
        now = time.monotonic()
        with self.lock:
            recent = [t for t in self.failures.get(client, []) if now - t < LOCKOUT_SECONDS]
            self.failures[client] = recent
            if len(recent) >= LOCKOUT_TRIES:
                raise PermissionError('Too many wrong codes. Wait a minute and try again.')
            if not self.code or not secrets.compare_digest(str(code).strip().encode('utf-8', 'replace'), self.code.encode()):
                recent.append(now)
                # A guesser can change address, so wrong codes from everywhere together also retire the code.
                self.wrong += 1
                if self.wrong >= CODE_TRIES:
                    self.code = f'{secrets.randbelow(1_000_000):06d}'
                    self.wrong = 0
                return None
            self.wrong = 0
            token = secrets.token_urlsafe(32)
            self.tokens.add(token)
            return token

    def authorized(self, token: str) -> bool:
        with self.lock:
            return bool(token) and any(secrets.compare_digest(token.encode('utf-8', 'replace'), known.encode()) for known in self.tokens)


def clean_messages(value) -> list[dict]:
    if not isinstance(value, list) or not value or len(value) > MAX_MESSAGES:
        raise ValueError('Send between 1 and 40 messages.')
    messages = []
    for item in value:
        if not isinstance(item, dict) or item.get('role') not in ('user', 'assistant'):
            raise ValueError('Each message needs a role of user or assistant.')
        content = item.get('content')
        if not isinstance(content, str) or not content.strip() or len(content) > MAX_MESSAGE_CHARS:
            raise ValueError('Each message needs text of at most 8,000 characters.')
        messages.append({'role': item['role'], 'content': content})
    if messages[-1]['role'] != 'user':
        raise ValueError('The last message must be yours.')
    return messages


CONVERSATION_CHARS = frozenset('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_')


def clean_conversation(value) -> str:
    """The phone's conversation id (made by the page): 1-64 letters, digits, '-' or '_', else '' (not saved)."""
    if not isinstance(value, str) or not 0 < len(value) <= 64 or not set(value) <= CONVERSATION_CHARS:
        return ''
    return value


def _handler(access: PhoneAccess):
    class Handler(http.server.BaseHTTPRequestHandler):
        server_version = 'OfflineStudio'
        sys_version = ''
        protocol_version = 'HTTP/1.0'

        def log_message(self, *_):  # nothing about requests or their content goes to the logs
            pass

        def _headers(self, status, kind, extra=None):
            self.send_response(status)
            self.send_header('Content-Type', kind)
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('X-Frame-Options', 'DENY')
            self.send_header('Content-Security-Policy', "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                             "connect-src 'self'; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
            for key, value in (extra or {}).items():
                self.send_header(key, value)
            self.end_headers()

        def _json(self, status, value, extra=None):
            body = json.dumps(value).encode()
            self._headers(status, 'application/json', {'Content-Length': str(len(body)), **(extra or {})})
            self.wfile.write(body)

        def _guard(self) -> bool:
            if not allowed_client(self.client_address[0]):
                self._json(403, {'error': 'Only devices on this home network can connect.'})
                return False
            if self.headers.get('Host', '') != f'{access.host}:{access.port}':
                self._json(421, {'error': 'Open the address shown on the PC.'})
                return False
            return True

        def _token(self) -> str:
            for part in self.headers.get('Cookie', '').split(';'):
                name, _, value = part.strip().partition('=')
                if name == COOKIE:
                    return value
            return ''

        def _body(self):
            if self.headers.get('X-Studio') != '1' or not self.headers.get('Content-Type', '').startswith('application/json'):
                raise PermissionError('This request did not come from the Offline Studio page.')
            if not self._raw:
                raise ValueError('The request is empty or too large.')
            return json.loads(self._raw.decode('utf-8'))

        def _read_raw(self):
            """Read the whole body before any reply: on Windows, closing a socket with unread data resets the
            connection, so the phone would see a dropped connection instead of the 401 or 403."""
            try:
                length = int(self.headers.get('Content-Length') or 0)
            except ValueError:
                length = -1
            if 0 < length <= MAX_BODY:
                self._raw = self.rfile.read(length)
            else:
                self._raw = b''
                if length:
                    self.close_connection = True  # an oversized or bad length is never read; drop the connection

        def do_GET(self):
            if not self._guard():
                return
            if self.path.split('?')[0] != '/':
                self._json(404, {'error': 'Not found.'})
                return
            body = PAGE.encode('utf-8')
            self._headers(200, 'text/html; charset=utf-8', {'Content-Length': str(len(body))})
            self.wfile.write(body)

        def do_POST(self):
            self._read_raw()
            if not self._guard():
                return
            try:
                if self.path == '/api/pair':
                    token = access.pair(self.client_address[0], str(self._body().get('code', '')))
                    if not token:
                        self._json(401, {'error': 'That code is not right. Check the code on the PC.'})
                        return
                    self._json(200, {'ok': True}, {'Set-Cookie': f'{COOKIE}={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age=2592000'})
                    return
                if self.path == '/api/state':
                    self._body()
                    self._json(200, {'paired': access.authorized(self._token())})
                    return
                if self.path == '/api/chat':
                    if not access.authorized(self._token()):
                        self._json(401, {'error': 'Pair this phone again with the code on the PC.'})
                        return
                    body = self._body()
                    self._stream(clean_messages(body.get('messages')), clean_conversation(body.get('conversation')))
                    return
                self._json(404, {'error': 'Not found.'})
            except PermissionError as exc:
                self._json(403, {'error': str(exc)})
            except (ValueError, json.JSONDecodeError) as exc:
                self._json(400, {'error': str(exc)})

        def _stream(self, messages, conversation=''):
            self._headers(200, 'text/plain; charset=utf-8')
            cancel = threading.Event()
            parts = []

            def on_token(text):
                if cancel.is_set():
                    return
                parts.append(str(text))
                try:
                    self.wfile.write(str(text).encode('utf-8'))
                    self.wfile.flush()
                except OSError:
                    cancel.set()  # the phone closed the page or lost Wi-Fi: stop generating
            try:
                access.answer(messages, on_token, cancel)
            except Exception as exc:
                if not cancel.is_set():
                    try:
                        self.wfile.write(('\n\n[' + (str(exc)[:300] or 'The PC could not answer.') + ']').encode('utf-8'))
                    except OSError:
                        pass
                return
            reply = ''.join(parts)
            if access.on_exchange is not None and conversation and not cancel.is_set() and reply.strip():
                try:
                    access.on_exchange(conversation, messages, reply)
                except Exception:
                    pass  # saving on the PC must never break the phone's answer; nothing about content is logged

    return Handler


PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="color-scheme" content="dark light"><title>Offline Studio</title><style>
:root{--bg:#000;--fg:#f2f2f2;--muted:#9a9a9a;--line:#262626;--raised:#141414;--accent:#e8e8e8;--accent-fg:#000}
@media (prefers-color-scheme:light){:root{--bg:#fff;--fg:#141414;--muted:#666;--line:#e4e4e4;--raised:#f4f4f4;--accent:#141414;--accent-fg:#fff}}
*{box-sizing:border-box}html,body{margin:0;height:100%;background:var(--bg);color:var(--fg);font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
main{display:flex;flex-direction:column;height:100%;max-width:760px;margin:0 auto}
header{display:flex;align-items:center;justify-content:space-between;padding:14px 16px;border-bottom:1px solid var(--line)}
header b{font-weight:600}header small{color:var(--muted)}
#log{flex:1;overflow-y:auto;padding:16px;display:flex;flex-direction:column;gap:14px}
.m{white-space:pre-wrap;word-wrap:break-word;max-width:100%}.u{align-self:flex-end;background:var(--raised);padding:10px 14px;border-radius:18px;max-width:85%}
.empty{margin:auto;text-align:center;color:var(--muted)}
form{display:flex;gap:8px;padding:12px 16px calc(12px + env(safe-area-inset-bottom));border-top:1px solid var(--line)}
textarea,input{flex:1;background:var(--raised);color:var(--fg);border:1px solid var(--line);border-radius:14px;padding:12px;font:inherit;resize:none}
button{background:var(--accent);color:var(--accent-fg);border:0;border-radius:14px;padding:0 18px;font:inherit;font-weight:600}
button:disabled{opacity:.5}.pair{margin:auto;padding:24px;max-width:360px;text-align:center}.pair form{border:0;padding:0;margin-top:16px}
.err{color:#ff8a80;min-height:1.5em}
</style></head><body><main id="app"></main><script>
const app=document.getElementById('app');let busy=false;
const kept={get(k){try{return localStorage.getItem(k)}catch{return null}},set(k,v){try{localStorage.setItem(k,v)}catch{}}};
const newId=()=>Date.now().toString(36)+'-'+Math.random().toString(36).slice(2,10);
let conv=kept.get('studio-conv')||newId();let history=[];
try{const saved=JSON.parse(kept.get('studio-history')||'[]');if(Array.isArray(saved))history=saved.filter(m=>m&&typeof m.content==='string'&&(m.role==='user'||m.role==='assistant'))}catch{}
const keep=()=>{kept.set('studio-conv',conv);kept.set('studio-history',JSON.stringify(history.slice(-40)))};
// What goes to the PC: the newest messages that fit in one request, never an empty one, starting with yours.
const outgoing=()=>{const all=history.slice(0,-1).filter(m=>m.content.trim()).map(m=>({role:m.role,content:m.role==='assistant'?m.content.slice(0,8000):m.content})).slice(-40);
 const size=v=>new TextEncoder().encode(JSON.stringify(v)).length;while(all.length>1&&(size(all)>60000||all[0].role!=='user'))all.shift();return all};
const fresh=()=>{history=[];conv=newId();keep()};
const post=(path,body)=>fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Studio':'1'},body:JSON.stringify(body||{}),credentials:'same-origin'});
function el(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=text;return e}
function pairView(message){app.replaceChildren();const box=el('div','pair');box.append(el('h2',null,'Offline Studio'),el('p',null,'Type the 6-digit code shown on your PC in Settings › Desktop & startup › Phone.'));
 const f=el('form');const i=el('input');i.inputMode='numeric';i.autocomplete='one-time-code';i.maxLength=6;i.placeholder='Code';i.setAttribute('aria-label','Pairing code');const b=el('button',null,'Pair');f.append(i,b);const err=el('p','err',message||'');box.append(f,err);app.append(box);i.focus();
 f.onsubmit=async e=>{e.preventDefault();b.disabled=true;try{const r=await post('/api/pair',{code:i.value});const v=await r.json();if(r.ok)chatView();else{err.textContent=v.error;b.disabled=false}}catch{err.textContent='The PC did not answer. Is Offline Studio open?';b.disabled=false}}}
function chatView(){app.replaceChildren();const h=el('header');const t=el('div');t.append(el('b',null,'Offline Studio'),el('br'),el('small',null,'Answers come from your PC'));const n=el('button',null,'New');n.onclick=()=>{if(!busy){fresh();render()}};h.append(t,n);
 const log=el('div');log.id='log';const f=el('form');const q=el('textarea');q.rows=1;q.placeholder='Message';q.setAttribute('aria-label','Message');const s=el('button',null,'Send');f.append(q,s);app.append(h,log,f);
 q.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey&&!matchMedia('(pointer:coarse)').matches){e.preventDefault();f.requestSubmit()}});
 window.render=()=>{log.replaceChildren();if(!history.length)log.append(el('p','empty',"Ask anything. It's answered by the model on your PC."));for(const m of history)log.append(el('div','m'+(m.role==='user'?' u':''),m.content||'…'));log.scrollTop=log.scrollHeight;s.disabled=busy};render();
 f.onsubmit=async e=>{e.preventDefault();const text=q.value.trim();if(!text||busy)return;q.value='';busy=true;history.push({role:'user',content:text});const reply={role:'assistant',content:''};history.push(reply);render();
  try{const r=await post('/api/chat',{messages:outgoing(),conversation:conv});if(r.status===401){busy=false;fresh();pairView('Pair this phone again.');return}
   if(!r.ok){const why=(await r.json()).error;history.splice(-2);busy=false;keep();render();q.value=text;log.append(el('p','err',why));log.scrollTop=log.scrollHeight;return}else{const rd=r.body.getReader();const dec=new TextDecoder();for(;;){const {done,value}=await rd.read();if(done)break;reply.content+=dec.decode(value,{stream:true});render()}}}
  catch{reply.content+='\n[The connection to the PC was lost.]'}busy=false;if(!reply.content)reply.content='[No answer.]';keep();render();q.focus()}}
post('/api/state').then(r=>r.json()).then(v=>v.paired?chatView():pairView()).catch(()=>pairView('The PC did not answer. Is Offline Studio open?'));
</script></body></html>"""
