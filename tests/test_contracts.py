"""F0 bridge contract: contracts/bridge.py, DesktopBridge, generated frontend files and ARCHITECTURE.md agree, and
a call or event that breaks the contract is refused loudly (dev) or reported (shipped), never silently."""
import ast
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from contracts import METHODS, EVENTS, METHOD_BY_NAME, ContractError, check_call, check_event, checked  # noqa: E402
from contracts import validate  # noqa: E402

GOOD = {'str': 'x', 'int': 1, 'bool': True, 'float': 1.5, 'object': {}, 'dict': {}}
BAD = {'str': 7.5, 'int': 'x', 'bool': 'yes', 'float': 'x', 'dict': 'x'}


def bridge_slots():
    """Public DesktopBridge slots from app.py: name -> (longest Qt signature, decorator names)."""
    tree = ast.parse((ROOT / 'app.py').read_text(encoding='utf-8'))
    cls = next(n for n in ast.walk(tree) if isinstance(n, ast.ClassDef) and n.name == 'DesktopBridge')
    out = {}
    for f in cls.body:
        if not isinstance(f, ast.FunctionDef) or f.name.startswith('_'):
            continue
        slots = [d for d in f.decorator_list if isinstance(d, ast.Call) and getattr(d.func, 'id', '') == 'Slot']
        if slots:
            sig = max(([ast.unparse(a) for a in d.args] for d in slots), key=len)
            out[f.name] = (sig, [ast.unparse(d) for d in f.decorator_list if not isinstance(d, ast.Call)])
    return out


class ContractMatchesBridge(unittest.TestCase):
    def test_every_public_slot_is_in_the_contract_with_its_qt_types(self):
        slots = bridge_slots()
        self.assertEqual(sorted(slots), sorted(METHOD_BY_NAME), 'DesktopBridge public slots and contracts.bridge differ')
        for name, (sig, _) in slots.items():
            self.assertEqual(sig, [p.type for p in METHOD_BY_NAME[name].params], name)

    def test_every_public_slot_is_checked(self):
        missing = [n for n, (_, decorators) in bridge_slots().items() if 'checked' not in decorators]
        self.assertEqual(missing, [])

    def test_generated_frontend_files_and_architecture_tables_are_current(self):
        run = subprocess.run([sys.executable, '-X', 'utf8', str(ROOT / 'tools' / 'gen_contracts.py'), '--check'], capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)

    def test_every_method_and_event_is_documented_in_architecture(self):
        doc = (ROOT / 'ARCHITECTURE.md').read_text(encoding='utf-8')
        self.assertEqual([m.name for m in METHODS if f'`{m.name}`' not in doc], [])
        self.assertEqual([e.type for e in EVENTS if f'`{e.type}`' not in doc], [])


class CallValidation(unittest.TestCase):
    def test_happy_path_call_shape_is_accepted_for_every_method(self):
        for m in METHODS:
            args = ['{}' if p.json else GOOD[p.type] for p in m.params]
            self.assertIsNone(check_call(m.name, args), m.name)
            self.assertIsNone(check_call(m.name, args[:m.required]), m.name + ' (required args only)')

    def test_wrong_type_wrong_arity_and_bad_json_are_refused_for_every_method(self):
        for m in METHODS:
            args = ['{}' if p.json else GOOD[p.type] for p in m.params]
            self.assertIsNotNone(check_call(m.name, args + ['extra']), m.name + ' extra argument')
            if m.required:
                self.assertIsNotNone(check_call(m.name, args[:m.required - 1]), m.name + ' missing argument')
            for i, p in enumerate(m.params):
                if p.type in BAD:
                    bad = list(args); bad[i] = BAD[p.type]
                    self.assertIsNotNone(check_call(m.name, bad), f'{m.name}.{p.name} wrong type')
                if p.json:
                    bad = list(args); bad[i] = '{not json'
                    self.assertIn('not valid JSON', check_call(m.name, bad), f'{m.name}.{p.name} bad JSON')

    def test_every_method_has_a_named_happy_path_test(self):
        import re
        texts = [p.read_text(encoding='utf-8', errors='ignore') for p in (ROOT / 'tests').glob('test_*.py') if p.name != 'test_contracts.py']
        untested = [m.name for m in METHODS if not any(re.search(r'\b' + m.name + r'\b', t) for t in texts)]
        self.assertEqual(untested, [], 'bridge methods with no test that calls them by name')

    def test_unknown_method_is_refused(self):
        self.assertIn('not in the bridge contract', check_call('noSuchMethod', []))


class SurfacedNotSwallowed(unittest.TestCase):
    """The invalid-input test for every bridge method: the slot body never runs, and the error is surfaced."""

    class Untouchable:
        def __getattr__(self, name):
            raise AssertionError('slot body ran for an invalid call: ' + name)

    def _invalid_args(self, m):
        args = ['{}' if p.json else GOOD[p.type] for p in m.params]
        return args + ['extra']

    def test_shipped_app_returns_a_human_error_and_logs_it(self):
        import app
        with patch.object(validate, 'strict', return_value=False):
            for m in METHODS:
                fn = getattr(app.DesktopBridge, m.name)
                with self.assertLogs('offline_studio.contracts', 'ERROR'):
                    result = fn(self.Untouchable(), *self._invalid_args(m))
                if m.returns == 'json':
                    body = json.loads(result)
                    self.assertFalse(body['ok'], m.name)
                    self.assertTrue(body['contractError'], m.name)
                    self.assertTrue(body['error'].endswith('app log.'), m.name)

    def test_development_run_raises(self):
        import app
        with patch.object(validate, 'strict', return_value=True):
            for m in METHODS:
                with self.assertRaises(ContractError, msg=m.name), self.assertLogs('offline_studio.contracts', 'ERROR'):
                    getattr(app.DesktopBridge, m.name)(self.Untouchable(), *self._invalid_args(m))

    def test_strict_mode_follows_the_dev_environment(self):
        with patch.dict(os.environ, {'OFFLINE_STUDIO_STRICT_CONTRACTS': '1'}):
            self.assertTrue(validate.strict())
        env = {k: v for k, v in os.environ.items() if k not in ('OFFLINE_STUDIO_STRICT_CONTRACTS', 'OFFLINE_STUDIO_DEV_UI_DIR')}
        with patch.dict(os.environ, env, clear=True):
            self.assertFalse(validate.strict())
        with patch.dict(os.environ, {'OFFLINE_STUDIO_DEV_UI_DIR': 'x'}), patch.object(sys, 'frozen', True, create=True):
            self.assertFalse(validate.strict(), 'a frozen build is never strict through the dev UI variable')

    def test_checked_refuses_a_method_outside_the_contract(self):
        def notInContract(self):
            return 1
        with self.assertRaises(ContractError):
            checked(notInContract)


class EventValidation(unittest.TestCase):
    def test_every_event_accepts_its_required_fields(self):
        sample = {'str': 's', 'int': 1, 'number': 1.5, 'bool': False, 'object': {}, 'array': [], 'id': 3, 'any': 'x'}
        for e in EVENTS:
            event = {'type': e.type, **{k: sample[v.rstrip('?')] for k, v in e.fields.items() if not v.endswith('?')}}
            self.assertIsNone(check_event(json.dumps(event)), e.type)

    def test_missing_or_mistyped_fields_and_unknown_types_are_refused(self):
        self.assertIn('missing id', check_event({'type': 'chat', 'message': {}}))
        self.assertIn('expected bool', check_event({'type': 'busy', 'value': 'yes', 'status': 'Ready'}))
        self.assertIn('not in the bridge contract', check_event({'type': 'mystery'}))
        self.assertIn('not valid JSON', check_event('{oops'))

    def test_backend_emit_sites_with_literal_types_match_the_contract(self):
        """Every event dict literal sent to the frontend names a contract type and carries its required fields."""
        problems = []
        for path in ROOT.glob('*.py'):
            tree = ast.parse(path.read_text(encoding='utf-8'))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call) or not node.args:
                    continue
                fn = ast.unparse(node.func)
                if not (fn.endswith('emit_frontend') or fn.endswith('event.emit')):
                    continue
                arg = node.args[0]
                if isinstance(arg, ast.Call) and ast.unparse(arg.func) == 'json.dumps' and arg.args:
                    arg = arg.args[0]
                if not isinstance(arg, ast.Dict):
                    continue
                keys = [k.value if isinstance(k, ast.Constant) else '**' for k in arg.keys]
                if 'type' not in keys or not isinstance(arg.values[keys.index('type')], ast.Constant):
                    continue
                kind = arg.values[keys.index('type')].value
                spec = next((e for e in EVENTS if e.type == kind), None)
                if spec is None:
                    problems.append(f'{path.name}:{node.lineno} {kind} not in contract')
                    continue
                if '**' in keys:
                    continue
                missing = [k for k, v in spec.fields.items() if not v.endswith('?') and k not in keys]
                if missing:
                    problems.append(f'{path.name}:{node.lineno} {kind} lacks {missing}')
        self.assertEqual(problems, [])


if __name__ == '__main__':
    unittest.main()
