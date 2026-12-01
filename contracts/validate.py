"""Runtime checks for the bridge contract.

``checked`` wraps a DesktopBridge slot (it sits under ``@Slot``). A call that breaks the contract never reaches the
slot body. In a development run (from source with ``OFFLINE_STUDIO_DEV_UI_DIR`` set, or
``OFFLINE_STUDIO_STRICT_CONTRACTS=1``) it raises ContractError so the mistake is loud. Otherwise the problem goes to the
app log and the call returns ``{"ok": false, "error": <human message>, "contractError": true}``, which the frontend
shows as an error toast. It is never silent.
"""
import functools
import json
import logging
import os
import sys
import time

from .bridge import METHOD_BY_NAME, EVENT_BY_TYPE

log = logging.getLogger('offline_studio.contracts')
HUMAN_ERROR = "That action couldn't run. The details are in the app log."


class ContractError(ValueError):
    pass


def strict():
    if os.environ.get('OFFLINE_STUDIO_STRICT_CONTRACTS') == '1':
        return True
    return not getattr(sys, 'frozen', False) and bool(os.environ.get('OFFLINE_STUDIO_DEV_UI_DIR'))


def _type_ok(kind, value):
    if value is None:  # QWebChannel passes null/undefined as None; the slot decides what empty means
        return kind in ('str', 'object')
    if kind == 'str':
        return isinstance(value, str)
    if kind == 'bool':
        return isinstance(value, bool)
    if kind == 'int':
        return isinstance(value, int) and not isinstance(value, bool)
    if kind == 'float':
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if kind == 'dict':
        return isinstance(value, dict)
    return True  # 'object': any QVariant


def check_call(name, args):
    """Return None when ``args`` (without self) satisfy the contract of method ``name``, else a description."""
    spec = METHOD_BY_NAME.get(name)
    if spec is None:
        return f'{name}: not in the bridge contract'
    if not spec.required <= len(args) <= len(spec.params):
        return f'{name}: expected {spec.required}..{len(spec.params)} arguments, got {len(args)}'
    for p, value in zip(spec.params, args):
        if not _type_ok(p.type, value):
            return f'{name}.{p.name}: expected {p.type}, got {type(value).__name__}'
        if p.json and isinstance(value, str) and value.strip():
            try:
                json.loads(value)
            except ValueError:
                return f'{name}.{p.name}: not valid JSON'
    return None


def _field_ok(kind, value):
    return {
        'str': lambda v: isinstance(v, str),
        'int': lambda v: isinstance(v, int) and not isinstance(v, bool),
        'number': lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
        'bool': lambda v: isinstance(v, bool),
        'object': lambda v: isinstance(v, dict),
        'array': lambda v: isinstance(v, list),
        'id': lambda v: isinstance(v, (str, int)) and not isinstance(v, bool),
        'any': lambda v: True,
    }[kind](value)


def check_event(event):
    """Return None when ``event`` (a dict or JSON string) matches its contract, else a description."""
    if isinstance(event, str):
        try:
            event = json.loads(event)
        except ValueError:
            return 'event: not valid JSON'
    if not isinstance(event, dict):
        return 'event: not an object'
    spec = EVENT_BY_TYPE.get(event.get('type'))
    if spec is None:
        return f"event {event.get('type')!r}: not in the bridge contract"
    for key, kind in spec.fields.items():
        optional = kind.endswith('?')
        kind = kind.rstrip('?')
        if key not in event or event[key] is None:
            if optional:
                continue
            return f'event {spec.type}: missing {key}'
        if not _field_ok(kind, event[key]):
            return f'event {spec.type}.{key}: expected {kind}, got {type(event[key]).__name__}'
    return None


def report(problem):
    log.error('bridge contract: %s', problem)
    if strict():
        raise ContractError(problem)


# Run diagnostics (thread_diagnostics.DIAG) set this to observer(method, elapsed_ms, result) to time every bridge call.
OBSERVER = None


def checked(fn):
    """Validate the call against contracts.bridge before running the slot body."""
    spec = METHOD_BY_NAME.get(fn.__name__)
    if spec is None:
        raise ContractError(f'{fn.__name__}: decorated with @checked but not in contracts.bridge')

    @functools.wraps(fn)
    def wrapper(self, *args, **kwargs):
        names = [p.name for p in spec.params]
        merged = list(args) + [kwargs[n] for n in names[len(args):] if n in kwargs]
        problem = check_call(fn.__name__, merged)
        if problem:
            report(problem)
            return json.dumps({'ok': False, 'error': HUMAN_ERROR, 'contractError': True, 'detail': problem}) if spec.returns == 'json' else None
        observer = OBSERVER
        if observer is None:
            return fn(self, *args, **kwargs)
        start = time.perf_counter(); result = None
        try:
            result = fn(self, *args, **kwargs)
            return result
        finally:
            try:
                observer(fn.__name__, (time.perf_counter() - start) * 1000, result)
            except Exception:
                pass

    wrapper.__contract__ = spec
    return wrapper
