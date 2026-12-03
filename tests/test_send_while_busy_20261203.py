"""A message that arrives while an answer is being written must not stop that answer (audit 2026-12-03)."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import app


class SendWhileBusyTests(unittest.TestCase):
    def send(self, busy):
        backend = SimpleNamespace(busy=busy, send=Mock(), cancel_current=Mock(), push_messages=Mock())
        app.DesktopBridge.sendMessage(SimpleNamespace(backend=backend), 'second question', '[]')
        return backend

    def test_busy_keeps_the_running_answer_and_restores_the_real_list(self):
        backend = self.send(True)
        backend.send.assert_not_called()
        backend.cancel_current.assert_not_called()
        backend.push_messages.assert_called_once()

    def test_idle_sends(self):
        self.send(False).send.assert_called_once()


if __name__ == '__main__':
    unittest.main()
