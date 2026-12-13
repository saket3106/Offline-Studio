"""Watch outbound network use and keep a small local ledger of it.

Two observers, so the ledger does not depend on every module remembering to report:
- a Python audit hook sees every DNS lookup and socket connect made by the app's own Python code;
- a sweep every few seconds lists the open connections of the app and every process it started (the page's
  web engine, model servers, helpers), which catches native code the hook cannot see.
Loopback and home-network addresses are not recorded. Only host names or IP addresses, ports, times, purposes and
process names are stored: never URLs, paths, queries, request or response content. Nothing is sent anywhere."""
from __future__ import annotations

import contextlib
import ipaddress
import json
import os
import sys
import threading
import time
from pathlib import Path

KEEP_SECONDS = 30 * 86400
MAX_ENTRIES = 5000
REPEAT_SECONDS = 600      # the same host, purpose and process within 10 minutes is one entry with a count
SWEEP_SECONDS = 5

_purpose = threading.local()


@contextlib.contextmanager
def purpose(name: str):
    """Label the network use of this thread inside the block (for example 'Web search' or 'Update check')."""
    previous = getattr(_purpose, 'name', '')
    _purpose.name = str(name)[:60]
    try:
        yield
    finally:
        _purpose.name = previous


def label_thread(name: str):
    """Label a short-lived thread that exists only for one network job (it has no block to wrap)."""
    _purpose.name = str(name)[:60]


def current_purpose() -> str:
    return getattr(_purpose, 'name', '') or ''


_LOCAL_NAMES = {'localhost', 'localhost.localdomain', 'ip6-localhost', ''}
_HOME_NETWORKS = [ipaddress.ip_network(n) for n in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '169.254.0.0/16',
                                                     '127.0.0.0/8', '0.0.0.0/8', '::1/128', 'fc00::/7', 'fe80::/10',
                                                     '224.0.0.0/4', 'ff00::/8', '::/128')]


def is_local(host) -> bool:
    """True for this PC, the home network, link-local and multicast addresses (they never leave the house)."""
    text = str(host or '').strip().strip('[]').casefold()
    if text in _LOCAL_NAMES or text.endswith('.localhost') or text.endswith('.local'):
        return True
    try:
        address = ipaddress.ip_address(text.split('%')[0])
    except ValueError:
        return False  # a host name that needs a lookup: it is outside unless proven otherwise
    if address.version == 6 and address.ipv4_mapped:
        address = address.ipv4_mapped
    return any(address in network for network in _HOME_NETWORKS if network.version == address.version)


class NetworkLedger:
    def __init__(self, path, clock=time.time):
        self.path = Path(path)
        self.clock = clock
        self.lock = threading.Lock()
        self.entries = self._load()
        self.dirty = False

    def _load(self):
        try:
            rows = [json.loads(line) for line in self.path.read_text(encoding='utf-8').splitlines() if line.strip()]
        except (OSError, ValueError):
            return []
        cutoff = self.clock() - KEEP_SECONDS
        return [r for r in rows if isinstance(r, dict) and float(r.get('last', 0) or 0) >= cutoff][-MAX_ENTRIES:]

    def record(self, host, port=None, how='connect', process='Offline Studio', purpose_name=None):
        host = str(host or '').strip()[:255]
        if not host or is_local(host):
            return False
        label = (purpose_name if purpose_name is not None else current_purpose()) or ''
        now = self.clock()
        with self.lock:
            for entry in reversed(self.entries[-200:]):
                if entry['host'] == host and entry['purpose'] == label and entry['process'] == process \
                        and now - entry['last'] < REPEAT_SECONDS:
                    entry['last'] = now
                    entry['count'] += 1
                    if port and not entry.get('port'):
                        entry['port'] = int(port)
                    self.dirty = True
                    return True
            self.entries.append({'host': host, 'port': int(port) if port else None, 'how': how, 'process': process,
                                 'purpose': label, 'first': now, 'last': now, 'count': 1})
            del self.entries[:-MAX_ENTRIES]
            self.dirty = True
        return True

    def save(self):
        with self.lock:
            if not self.dirty:
                return
            cutoff = self.clock() - KEEP_SECONDS
            self.entries = [e for e in self.entries if e['last'] >= cutoff]
            text = ''.join(json.dumps(e, ensure_ascii=False) + '\n' for e in self.entries)
            self.dirty = False
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix('.tmp')
            temporary.write_text(text, encoding='utf-8')
            os.replace(temporary, self.path)
        except OSError:
            self.dirty = True

    def clear(self):
        with self.lock:
            self.entries = []
            self.dirty = True
        self.save()

    def summary(self, days=7):
        """What the Settings page shows: newest first, plus totals for the last `days` days."""
        cutoff = self.clock() - days * 86400
        with self.lock:
            recent = [dict(e) for e in self.entries if e['last'] >= cutoff]
        recent.sort(key=lambda e: e['last'], reverse=True)
        return {'days': days, 'connections': sum(e['count'] for e in recent), 'hosts': len({e['host'] for e in recent}),
                'entries': recent[:300], 'watching': True, 'strictOffline': _strict, 'blocked': blocked_summary()}


_ledger: NetworkLedger | None = None
_hook_installed = False

# Strict Offline (airplane mode): every lookup or connection the app's Python code makes outside this PC is refused here,
# at one place, so no feature can forget a check. The page has its own filter (app.py `_OfflineRequestFilter`).
_strict = False
_blocked = {'count': 0, 'recent': []}
_blocked_lock = threading.Lock()
_OWN_NAMES: set[str] = set()


class StrictOfflineBlocked(PermissionError):
    pass


def strict_mode(config) -> bool:
    """True when the settings choose Strict Offline. An unset mode is Strict Offline, as on the page."""
    try:
        from intelligence_engine import settings
        return settings(dict(config or {}))['intelligence_mode'] == 'offline'
    except Exception:
        return str((config or {}).get('intelligence_mode') or 'offline') == 'offline'


def set_strict_offline(on: bool):
    global _strict
    _strict = bool(on)
    if _strict and not _OWN_NAMES:
        import socket
        with contextlib.suppress(OSError):
            _OWN_NAMES.update({socket.gethostname().casefold(), socket.getfqdn().casefold()})
    if _strict and not _hook_installed:
        _install_hook()


def strict_offline() -> bool:
    return _strict


def on_this_pc(host) -> bool:
    """Loopback or this PC's own name: the only places Strict Offline lets the app reach."""
    text = str(host or '').strip().strip('[]').casefold()
    if text in _LOCAL_NAMES or text.endswith('.localhost') or text in _OWN_NAMES:
        return True
    try:
        address = ipaddress.ip_address(text.split('%')[0])
    except ValueError:
        return False
    if address.version == 6 and address.ipv4_mapped:
        address = address.ipv4_mapped
    return address.is_loopback or address.is_unspecified


def note_blocked(host, purpose_name=None):
    with _blocked_lock:
        _blocked['count'] += 1
        _blocked['recent'] = (_blocked['recent'] + [{'host': str(host)[:255], 'purpose': (purpose_name if purpose_name is not None else current_purpose()) or '',
                                                      'time': time.time()}])[-20:]


def blocked_summary():
    with _blocked_lock:
        return {'count': _blocked['count'], 'recent': list(reversed(_blocked['recent']))}


def _blocked_message():
    reason = current_purpose()
    return ('Strict Offline is on, so Offline Studio makes no internet connections' + (f' ({reason})' if reason else '')
            + '. Choose Web or Smart Hybrid in the composer to allow it.')


def _audit(event, args):
    if _strict and event in ('socket.getaddrinfo', 'socket.connect', 'socket.sendto', 'socket.gethostbyname'):
        host = args[0] if event in ('socket.getaddrinfo', 'socket.gethostbyname') else args[1]
        if event != 'socket.getaddrinfo' and event != 'socket.gethostbyname':
            host = host[0] if isinstance(host, tuple) and host else None
        if isinstance(host, bytes):
            host = host.decode('ascii', 'replace')
        if isinstance(host, str) and not on_this_pc(host):
            note_blocked(host)
            raise StrictOfflineBlocked(_blocked_message())
    ledger = _ledger
    if ledger is None:
        return
    try:
        if event == 'socket.getaddrinfo':
            host = args[0]
            if isinstance(host, bytes):
                host = host.decode('ascii', 'replace')
            if isinstance(host, str) and not is_local(host):
                ledger.record(host, args[1] if isinstance(args[1], int) else None, how='lookup')
                _purpose.lookup = time.monotonic()
        elif event == 'socket.connect':
            address = args[1]
            if isinstance(address, tuple) and len(address) >= 2 and isinstance(address[0], str):
                if time.monotonic() - getattr(_purpose, 'lookup', -1e9) < 10:
                    return  # the connect that follows a lookup on this thread: the named entry already covers it
                ledger.record(address[0], address[1] if isinstance(address[1], int) else None, how='connect')
    except Exception:
        pass  # an audit hook must never break the call it observes


def _process_tree():
    import psutil
    me = psutil.Process(os.getpid())
    tree = {}  # the app's own Python code is covered by the audit hook, by host name
    for child in me.children(recursive=True):
        try:
            tree[child.pid] = child.name()
        except psutil.Error:
            pass
    return tree


def sweep(ledger, connections=None, tree=None):
    """Record open outbound connections of the app and its child processes. Returns how many were outside."""
    import psutil
    tree = tree if tree is not None else _process_tree()
    try:
        rows = connections if connections is not None else psutil.net_connections(kind='inet')
    except (psutil.Error, OSError):
        return 0
    found = 0
    for row in rows:
        pid, remote = getattr(row, 'pid', None), getattr(row, 'raddr', None)
        if pid not in tree or not remote:
            continue
        host = getattr(remote, 'ip', None) or (remote[0] if remote else '')
        port = getattr(remote, 'port', None) or (remote[1] if len(remote) > 1 else None)
        if ledger.record(host, port, how='open', process=tree[pid], purpose_name=''):
            found += 1
    return found


def _install_hook():
    global _hook_installed
    if not _hook_installed:
        sys.addaudithook(_audit)
        _hook_installed = True


def start(path, sweep_seconds=SWEEP_SECONDS):
    """Install the hook (once per process) and start the sweep thread. Returns the ledger."""
    global _ledger
    if _ledger is None:
        _ledger = NetworkLedger(path)
    _install_hook()
    ledger = _ledger

    def loop():
        while True:
            time.sleep(sweep_seconds)
            try:
                sweep(ledger)
                ledger.save()
            except Exception:
                pass

    threading.Thread(target=loop, name='network-ledger', daemon=True).start()
    return ledger


def ledger() -> NetworkLedger | None:
    return _ledger
