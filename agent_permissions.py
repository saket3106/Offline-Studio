"""One-use, argument-bound approval tickets. Models cannot grant permissions."""
from __future__ import annotations
import hashlib
import hmac
import json
import secrets
import threading
import time


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


def argument_digest(tool, arguments):
    return hashlib.sha256(canonical({'tool': tool, 'arguments': arguments}).encode()).hexdigest()


def standing_key(tool, preview, workspace=None):
    """What an "Always allow" answer covers: the tool for file operations, the exact text for a command,
    in the one authorized folder it was given for (review BUG-021: it must not carry over to another folder).
    Reviewed-code execution (a plan digest the user must trust each time) never becomes standing."""
    preview = preview if isinstance(preview, dict) else {}
    if tool == 'run_python_tests' or preview.get('planSha256'):
        return None
    where = () if workspace is None else (canonical(str(workspace)),)
    if tool == 'run_command':
        command = preview.get('command')
        return ('command', *where, command.strip()) if isinstance(command, str) and command.strip() else None
    return ('tool', *where, str(tool))


class StandingApprovals:
    """'Always allow' answers for this application session only (memory, never saved; cleared on restart)."""
    def __init__(self):
        self.lock = threading.Lock()
        self.keys = set()

    def add(self, key):
        if key is None:
            return False
        with self.lock:
            self.keys.add(key)
        return True

    def covers(self, key):
        with self.lock:
            return key is not None and key in self.keys

    def clear(self):
        with self.lock:
            self.keys.clear()

    def list(self):
        with self.lock:
            return sorted(self.keys)


SESSION_STANDING = StandingApprovals()


class ApprovalBroker:
    def __init__(self, clock=time.monotonic, standing=None):
        self.clock = clock
        self.condition = threading.Condition()
        self.pending = {}
        self.standing = standing if standing is not None else StandingApprovals()

    def request(self, task, tool, arguments, preview, notify, cancel, timeout=90, workspace=None):
        # Freeze before presenting the request; no mutable caller-owned object survives.
        frozen = json.loads(canonical(arguments))
        digest = argument_digest(tool, frozen)
        key = standing_key(tool, preview, workspace)
        if self.standing.covers(key) and not cancel.is_set():
            return frozen
        rid = secrets.token_hex(16)
        deadline = self.clock() + min(90, max(0.01, timeout))
        with self.condition:
            self.pending[rid] = {'task': task, 'digest': digest, 'decision': None, 'deadline': deadline, 'key': key}
        try:
            notify({'requestId': rid, 'digest': digest, 'tool': tool, 'canAlwaysAllow': key is not None,
                    'arguments': frozen, 'preview': preview, 'expiresInSeconds': max(0, deadline-self.clock())})
            with self.condition:
                while not cancel.is_set() and self.clock() < deadline:
                    entry = self.pending.get(rid)
                    if entry is None or entry['decision'] is False:
                        raise PermissionError('The proposed operation was denied or cancelled.')
                    if entry['decision'] is True:
                        return frozen
                    self.condition.wait(min(0.1, max(0, deadline-self.clock())))
            raise PermissionError('Approval expired or task cancelled; no operation was authorized.')
        finally:
            with self.condition:
                self.pending.pop(rid, None)

    def decide(self, task, rid, digest, allow, always=False):
        if type(allow) is not bool or type(always) is not bool:
            return False
        with self.condition:
            entry = self.pending.get(rid)
            if not entry or entry['task'] != task or entry['digest'] != digest or entry['decision'] is not None or self.clock() >= entry['deadline']:
                return False
            if always and (not allow or not self.standing.add(entry.get('key'))):
                return False
            entry['decision'] = allow
            self.condition.notify_all()
            return True

    def cancel(self, task):
        with self.condition:
            for entry in self.pending.values():
                if entry['task'] == task:
                    entry['decision'] = False
            self.condition.notify_all()


class GrantAuthority:
    """Per-process connection secret; grants never enter the model conversation."""
    def __init__(self, key, clock=time.time):
        if not isinstance(key, bytes) or len(key) != 32:
            raise ValueError('A 256-bit private connection key is required.')
        self.key, self.clock = key, clock
        self.used = {}
        self.lock = threading.Lock()

    def issue(self, tool, arguments):
        ticket = {'id': secrets.token_hex(16), 'expires': self.clock()+60,
                  'digest': argument_digest(tool, arguments)}
        ticket['signature'] = hmac.new(self.key, canonical(ticket).encode(), hashlib.sha256).hexdigest()
        return canonical(ticket)

    def consume(self, raw, tool, arguments):
        try:
            ticket = json.loads(raw)
            signature = ticket.pop('signature')
            expected = hmac.new(self.key, canonical(ticket).encode(), hashlib.sha256).hexdigest()
            if not hmac.compare_digest(signature, expected) or ticket['digest'] != argument_digest(tool, arguments):
                raise ValueError('Argument identity mismatch')
            now = self.clock()
            if not now < ticket['expires'] <= now+61:
                raise ValueError('Expired grant')
            with self.lock:
                # Expired ids can never validate again, so forgetting them keeps one-use semantics
                # while a long session is no longer locked out after 64 approvals.
                self.used = {k: v for k, v in self.used.items() if v > now}
                if ticket['id'] in self.used or len(self.used) >= 4096:
                    raise ValueError('Replayed or exhausted connection grant')
                self.used[ticket['id']] = ticket['expires']
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise PermissionError('A valid, fresh approval for these exact arguments is required.') from exc
