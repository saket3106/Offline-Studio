"""Kokoro speed (DECISIONS 2026-11-30): quantized ConvInteger chains are rewritten as float Conv at load time."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import voice_runtime as vr  # noqa: E402

try:
    import onnxruntime as ort
except ImportError:  # pragma: no cover
    ort = None

KOKORO = ROOT.parent / 'Application' / 'kokoro'


def enc(fields):
    return vr._pb_enc(fields)


def s(text):
    return text.encode()


def node(op, inputs, outputs, attrs=()):
    return enc([(1, 2, s(i)) for i in inputs] + [(2, 2, s(o)) for o in outputs] + [(3, 2, s(outputs[0] + '_n')), (4, 2, s(op))] + [(5, 2, a) for a in attrs])


def int_attr(name, value):
    return enc([(1, 2, s(name)), (3, 0, value), (20, 0, 2)])


def tensor(name, arr, dtype):
    arr = np.ascontiguousarray(arr)
    return enc([(1, 2, b''.join(vr._pb_enc_varint(d) for d in arr.shape)), (2, 0, dtype), (8, 2, s(name)), (9, 2, arr.tobytes())])


def value_info(name, shape):
    dims = b''.join(enc([(1, 2, enc([(1, 0, d)]))]) for d in shape)
    return enc([(1, 2, s(name)), (2, 2, enc([(1, 2, enc([(1, 0, 1), (2, 2, dims)]))]))])


def quantized_conv_model(with_bias=True):
    """x[1,2,8] -> DynamicQuantizeLinear -> ConvInteger(W uint8) [+ quantized bias] -> Cast -> Mul(x_scale*w_scale)."""
    rng = np.random.default_rng(7)
    wq = rng.integers(0, 255, size=(3, 2, 3), dtype=np.uint8); wzp = np.array(128, dtype=np.uint8); wscale = np.array(0.02, dtype=np.float32)
    bias = np.array([0.3, -0.2, 0.05], dtype=np.float32)
    nodes = [node('DynamicQuantizeLinear', ['x'], ['xq', 'xs', 'xzp']), node('ConvInteger', ['xq', 'wq', 'xzp', 'wzp'], ['yi']),
             node('Mul', ['xs', 'wscale'], ['scale'])]
    inits = [tensor('wq', wq, 2), tensor('wzp', wzp, 2), tensor('wscale', wscale, 1)]
    last = 'yi'
    if with_bias:
        nodes += [node('Div', ['bias', 'scale'], ['bt']), node('Floor', ['bt'], ['bf']), node('Cast', ['bf'], ['bc'], [int_attr('to', 6)]),
                  node('Reshape', ['bc', 'bshape'], ['br']), node('Add', ['yi', 'br'], ['ya'])]
        inits += [tensor('bias', bias, 1), tensor('bshape', np.array([1, 3, 1], dtype=np.int64), 7)]
        last = 'ya'
    nodes += [node('Cast', [last], ['yf'], [int_attr('to', 1)]), node('Mul', ['yf', 'scale'], ['y'])]
    graph = enc([(1, 2, n) for n in nodes] + [(2, 2, s('g'))] + [(5, 2, t) for t in inits] + [(11, 2, value_info('x', [1, 2, 8])), (12, 2, value_info('y', [1, 3, 6]))])
    model = enc([(1, 0, 8), (8, 2, enc([(1, 2, b''), (2, 0, 13)])), (7, 2, graph)])
    dense = (wq.astype(np.float32) - 128) * 0.02
    return model, dense, bias if with_bias else np.zeros(3, np.float32)


def float_conv(x, w, b):
    out = np.zeros((1, w.shape[0], x.shape[2] - w.shape[2] + 1), np.float32)
    for o in range(w.shape[0]):
        for t in range(out.shape[2]):
            out[0, o, t] = np.sum(x[0, :, t:t + w.shape[2]] * w[o]) + b[o]
    return out


def ops(model):
    graph = vr._pb_fields(next(v for f, _w, v in vr._pb_fields(memoryview(model)) if f == 7))
    return [vr._pb_strings(vr._pb_fields(v), 4)[0] for f, _w, v in graph if f == 1]


@unittest.skipIf(ort is None, 'onnxruntime is not installed')
class FloatConvRewriteTests(unittest.TestCase):
    def run_model(self, model, x):
        return ort.InferenceSession(model, providers=['CPUExecutionProvider']).run(None, {'x': x})[0]

    def check(self, with_bias):
        model, dense, bias = quantized_conv_model(with_bias)
        x = np.random.default_rng(3).standard_normal((1, 2, 8)).astype(np.float32)
        quantized = self.run_model(model, x)
        new, count = vr.float_conv_model(model)
        self.assertEqual(count, 1)
        self.assertEqual(ops(new), ['Conv'])  # quantize, scale and bias nodes are gone
        rewritten = self.run_model(new, x); exact = float_conv(x, dense, bias)
        np.testing.assert_allclose(rewritten, exact, rtol=1e-5, atol=1e-5)
        # The int8 graph only differs by activation rounding.
        self.assertLess(float(np.max(np.abs(quantized - exact))), 0.05 * float(np.max(np.abs(exact))))

    def test_conv_with_quantized_bias_becomes_float_conv_with_the_float_bias(self):
        self.check(True)

    def test_conv_without_bias(self):
        self.check(False)

    def test_model_without_conv_integer_is_left_alone(self):
        graph = enc([(1, 2, node('Relu', ['x'], ['y'])), (2, 2, s('g')), (11, 2, value_info('x', [1, 2])), (12, 2, value_info('y', [1, 2]))])
        model = enc([(1, 0, 8), (8, 2, enc([(1, 2, b''), (2, 0, 13)])), (7, 2, graph)])
        self.assertEqual(vr.float_conv_model(model), (model, 0))


class CachedModelTests(unittest.TestCase):
    def test_built_once_reused_and_old_versions_removed(self):
        model, _dense, _bias = quantized_conv_model()
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'model_quantized.onnx'; source.write_bytes(model); cache = Path(tmp) / 'cache'
            cache.mkdir(); stale = cache / 'kokoro-floatconv-v0-1-1.onnx'; stale.write_bytes(b'old')
            first = vr.kokoro_float_conv_path(source, cache)
            self.assertIsNotNone(first); self.assertTrue(first.is_file()); self.assertFalse(stale.exists())
            self.assertEqual(list(cache.glob('*.partial')), [])
            stamp = first.stat().st_mtime_ns
            self.assertEqual(vr.kokoro_float_conv_path(source, cache), first)
            self.assertEqual(first.stat().st_mtime_ns, stamp)  # not rebuilt

    def test_unreadable_or_unconvertible_model_falls_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(vr.kokoro_float_conv_path(Path(tmp) / 'missing.onnx', tmp))
            broken = Path(tmp) / 'broken.onnx'; broken.write_bytes(b'\xff\xff\xff')
            self.assertIsNone(vr.kokoro_float_conv_path(broken, tmp))


@unittest.skipUnless((KOKORO / 'model_quantized.onnx').is_file() and ort is not None, 'Kokoro model is not installed')
class WorkerUsesFloatConvTests(unittest.TestCase):
    def test_worker_reports_float_conv_and_synthesizes(self):
        with tempfile.TemporaryDirectory() as cache:
            code = f'import sys;sys.path.insert(0,{str(ROOT)!r});import voice_runtime;voice_runtime.worker_main({str(KOKORO)!r},{cache!r})'
            proc = subprocess.Popen([sys.executable, '-c', code], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1)
            try:
                def ask(request):
                    proc.stdin.write(json.dumps(request) + '\n'); proc.stdin.flush()
                    while True:
                        reply = json.loads(proc.stdout.readline())
                        if reply.get('id') == request['id']:
                            return reply
                warm = ask({'action': 'warmup', 'id': 'w', 'voice': 'af_heart'})
                self.assertEqual(warm.get('tts_model'), 'float-conv')
                started = time.perf_counter()
                done = ask({'id': 'a', 'index': 0, 'text': 'Two plus two is four.', 'voice': 'af_heart', 'speed': 1.0, 'path': os.path.join(cache, 'a.wav')})
                self.assertNotIn('error', done)
                self.assertTrue(Path(done['path']).is_file())
                self.assertLess(time.perf_counter() - started, 5.0)
            finally:
                proc.stdin.close(); proc.wait(20)


if __name__ == '__main__':
    unittest.main()
