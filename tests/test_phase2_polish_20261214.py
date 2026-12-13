"""Phase 2 polish (owner 2026-12-14): attention cache sized to the GPU, airplane mode that cannot leak."""
import os
import socket
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

import integrated_runtime as ir
import netwatch.ledger as netwatch

ROOT = Path(__file__).resolve().parents[1]
MIB = 1024 * 1024
# Qwen3 8B: 36 layers, 8 KV heads of 128 -> 147,456 bytes per token (f16), 2,304 MB at 16k
QWEN3_8B = {'general.architecture': 'qwen3', 'qwen3.block_count': 36, 'qwen3.attention.head_count_kv': 8,
            'qwen3.attention.key_length': 128, 'qwen3.attention.value_length': 128}


class AttentionCacheFitsTheGpu(unittest.TestCase):
    def choose(self, free_mb, weights_mb, context=16384, layers='auto', metadata=QWEN3_8B):
        s = ir._LocalLlamaServer.__new__(ir._LocalLlamaServer)
        with patch.object(ir, 'available_cuda_memory', return_value=free_mb * MIB), \
                patch.object(ir.os.path, 'isfile', return_value=True), \
                patch.object(ir.os.path, 'getsize', return_value=weights_mb * MIB), \
                patch.dict(os.environ, {'OFFLINE_STUDIO_KV_CACHE': ''}):
            return s._kv_cache_args(('model.gguf',), context, layers, 512, metadata), s

    def test_q8_0_when_f16_would_push_layers_off_the_gpu(self):
        args, s = self.choose(6831, 4579)  # measured: 41.8 -> 49.0 tok/s
        self.assertEqual(args, ['-ctk', 'q8_0', '-ctv', 'q8_0'])
        self.assertEqual((s.kv_cache_type, s.kv_cache_reason), ('q8_0', 'gpu_short'))

    def test_f16_stays_when_everything_fits(self):
        args, s = self.choose(6831, 2381, context=8192)
        self.assertEqual(args, [])
        self.assertEqual(s.kv_cache_type, 'f16')

    def test_processor_and_unknown_cases_keep_f16(self):
        self.assertEqual(self.choose(6831, 4579, layers='0')[0], [])
        self.assertEqual(self.choose(6831, 4579, metadata={})[0], [])
        with patch.object(ir, 'available_cuda_memory', return_value=None):
            s = ir._LocalLlamaServer.__new__(ir._LocalLlamaServer)
            self.assertEqual(s._kv_cache_args(('m',), 16384, 'auto', 512, QWEN3_8B), [])

    def test_a_forced_choice_wins(self):
        s = ir._LocalLlamaServer.__new__(ir._LocalLlamaServer)
        with patch.dict(os.environ, {'OFFLINE_STUDIO_KV_CACHE': 'q8_0'}):
            self.assertEqual(s._kv_cache_args(('m',), 512, '0', 512, {}), ['-ctk', 'q8_0', '-ctv', 'q8_0'])
        with patch.dict(os.environ, {'OFFLINE_STUDIO_KV_CACHE': 'f16'}):
            self.assertEqual(s._kv_cache_args(('m',), 16384, 'auto', 512, QWEN3_8B), [])

    def test_launch_command_uses_it_and_other_engines_keep_the_values(self):
        source = (ROOT / 'integrated_runtime.py').read_text(encoding='utf-8')
        self.assertIn('command.extend(self._kv_cache_args((target, projector or audio), self.context, layers, fit_target,', source)
        from model_library import adapt_server_command
        out = adapt_server_command(['server', '-ctk', 'q8_0', '-ctv', 'q8_0', '-m', 'x'], {'-ctk', '-ctv', '-m'})
        self.assertEqual(out, ['server', '-ctk', 'q8_0', '-ctv', 'q8_0', '-m', 'x'])


class AirplaneModeCannotLeak(unittest.TestCase):
    """Every way the app reaches the internet, with Strict Offline on: refused before a packet leaves."""

    def setUp(self):
        netwatch.set_strict_offline(True)
        self.addCleanup(netwatch.set_strict_offline, False)
        self.before = netwatch.blocked_summary()['count']

    def blocked(self, call):
        self.assertTrue(netwatch.strict_offline(), 'Strict Offline went off before this call; it must never reach out')
        with self.assertRaises(OSError) as caught:
            call()
        text = str(getattr(caught.exception, 'reason', caught.exception))
        self.assertIn('Strict Offline is on', text)

    def test_sockets_lookups_and_web_requests(self):
        self.blocked(lambda: socket.getaddrinfo('example.com', 443))
        self.blocked(lambda: socket.gethostbyname('example.com'))
        self.blocked(lambda: socket.create_connection(('1.1.1.1', 53), timeout=2))
        self.blocked(lambda: socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b'x', ('8.8.8.8', 53)))
        self.blocked(lambda: urllib.request.urlopen('https://example.com', timeout=3))
        self.blocked(lambda: socket.create_connection(('192.168.1.1', 80), timeout=2))  # nor the home network
        self.assertGreaterEqual(netwatch.blocked_summary()['count'] - self.before, 6)

    def test_every_app_feature_that_goes_online(self):
        import app
        from model_library import _open_download_inner
        from assistant_actions import _youtube_search_html
        # Even when a feature's own check would let it through, the hook holds (belt and braces).
        # The check stores its result in settings; that write must not carry the patched mode into Strict Offline
        # (saving settings makes Strict Offline follow them, as it should in the app).
        with patch.object(app, 'load_config', return_value={'intelligence_mode': 'hybrid'}), patch.object(app, 'update_config'):
            result = app.check_for_update(timeout=2)
        self.assertTrue(netwatch.strict_offline())
        self.assertFalse(result['ok'])
        self.assertIn('api.github.com', [e['host'] for e in netwatch.blocked_summary()['recent']])
        self.blocked(lambda: _open_download_inner('https://huggingface.co/x/y/resolve/main/m.gguf', 0))
        self.assertIsNone(_youtube_search_html('test', timeout=2))
        from research_network import SafeWebClient
        self.assertTrue(callable(SafeWebClient))  # web search: the engine refuses first (test_no_network_never)
        recent = [e['host'] for e in netwatch.blocked_summary()['recent']]
        self.assertIn('huggingface.co', recent)
        self.assertIn('www.youtube.com', recent)

    def test_this_pc_is_still_reachable(self):
        server = socket.socket(); server.bind(('127.0.0.1', 0)); server.listen(1)
        self.addCleanup(server.close)
        socket.create_connection(('127.0.0.1', server.getsockname()[1]), timeout=2).close()
        for host in ('localhost', '127.0.0.1', '::1', 'app.localhost', '0.0.0.0'):
            self.assertTrue(netwatch.on_this_pc(host), host)
        for host in ('example.com', '8.8.8.8', '192.168.1.5', 'printer.local'):
            self.assertFalse(netwatch.on_this_pc(host), host)

    def test_off_means_nothing_is_refused(self):
        netwatch.set_strict_offline(False)
        netwatch._audit('socket.getaddrinfo', ('example.com', 443, 0, 0, 0, 0))  # no exception

    def test_the_mode_follows_the_settings(self):
        self.assertTrue(netwatch.strict_mode({}))  # unset is Strict Offline, as on the page
        self.assertTrue(netwatch.strict_mode({'intelligence_mode': 'offline'}))
        self.assertFalse(netwatch.strict_mode({'intelligence_mode': 'hybrid'}))
        import app
        self.assertFalse(app.internet_blocked({}))  # saved settings always carry a mode; a bare one keeps DEFAULT_CONFIG's
        self.assertTrue(app.internet_blocked({'intelligence_mode': 'offline'}))
        source = (ROOT / 'integrated_runtime.py').read_text(encoding='utf-8')
        self.assertIn('netwatch.set_strict_offline(netwatch.strict_mode(value))', source)
        self.assertIn('_netwatch.set_strict_offline(_netwatch.strict_mode(load_config()))',
                      (ROOT / 'app.py').read_text(encoding='utf-8'))

    def test_the_page_cannot_fetch_from_the_web(self):
        source = (ROOT / 'app.py').read_text(encoding='utf-8')
        self.assertIn('class OfflineRequestFilter(QWebEngineUrlRequestInterceptor):', source)
        self.assertIn('self.view.page().profile().setUrlRequestInterceptor(self.offline_filter)', source)
        import app

        class Info:
            def __init__(self, url):
                from PySide6.QtCore import QUrl
                self.url, self.blocked = QUrl(url), False
            def requestUrl(self):
                return self.url
            def block(self, value):
                self.blocked = value
        page_filter = app.OfflineRequestFilter.__new__(app.OfflineRequestFilter)
        for url, refused in (('https://example.com/cat.png', True), ('http://127.0.0.1:8080/x', False),
                             ('file:///C:/ui/index.html', False), ('qrc:///qtwebchannel/qwebchannel.js', False)):
            info = Info(url)
            app.OfflineRequestFilter.interceptRequest(page_filter, info)
            self.assertEqual(info.blocked, refused, url)


if __name__ == '__main__':
    unittest.main()
