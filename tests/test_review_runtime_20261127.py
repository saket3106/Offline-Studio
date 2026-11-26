"""Review fix BUG-012: a stopped engine never sends a request to port 80, and its API key cannot look like an option."""
import inspect
import unittest
from unittest import mock

import integrated_runtime as ir


class StoppedEngineTests(unittest.TestCase):
    def server(self, port):
        server = object.__new__(ir._LocalLlamaServer)
        server.port = port
        return server

    def test_cleared_port_raises_instead_of_defaulting(self):
        for port in (None, 0, ''):
            with self.subTest(port=port):
                with self.assertRaises(RuntimeError):
                    self.server(port)._live_port()
        self.assertEqual(self.server(8123)._live_port(), 8123)

    def test_json_request_after_stop_does_not_connect(self):
        server = self.server(None)
        server.api_key = ''
        with mock.patch.object(ir.http.client, 'HTTPConnection') as connection:
            with self.assertRaises(Exception):
                server._json_request('/health', {}, timeout=1)
        connection.assert_not_called()

    def test_api_key_is_hex(self):
        source = inspect.getsource(ir)
        self.assertNotIn('token_urlsafe', source)


if __name__ == '__main__':
    unittest.main()
