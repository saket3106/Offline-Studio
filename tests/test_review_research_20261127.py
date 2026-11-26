"""Review fixes BUG-008, BUG-024 and BUG-048 (research part): SSRF address filtering, parser robustness, keeper cleanup."""
import ipaddress
import socket
import unittest
from unittest import mock

import research_network as rn


def _resolver(address):
    family = socket.AF_INET6 if ':' in address else socket.AF_INET
    return lambda host, port, type=None: [(family, socket.SOCK_STREAM, 6, '', (address, port))]


class AddressFilterTests(unittest.TestCase):
    def test_nat64_and_ipv4_compatible_loopback_are_refused(self):
        for address in ['64:ff9b::127.0.0.1', '::127.0.0.1', '64:ff9b::10.0.0.1', '64:ff9b:1::a00:1',
                        '::ffff:127.0.0.1', '2002:7f00:1::1', 'fe80::1', '::1', '::', '127.0.0.1',
                        '10.1.2.3', '169.254.169.254', '100.64.0.1', '192.168.1.1']:
            with self.subTest(address=address):
                self.assertFalse(rn.address_is_public(ipaddress.ip_address(address)))
                with self.assertRaises(rn.ResearchError):
                    rn.public_addresses('example.com', 443, resolver=_resolver(address))

    def test_public_addresses_are_still_allowed(self):
        for address in ['93.184.216.34', '2606:4700:4700::1111']:
            with self.subTest(address=address):
                self.assertEqual(rn.public_addresses('example.com', 443, resolver=_resolver(address)), [address])

    def test_result_urls_with_nat64_literals_are_rejected(self):
        with self.assertRaises(rn.ResearchError):
            rn.SearchProviders.checked_url('http://[64:ff9b::7f00:1]/')


class ParserRobustnessTests(unittest.TestCase):
    def test_valueless_attributes_do_not_crash(self):
        parser = rn.PageExtractor('https://example.com/')
        parser.feed('<html><head><meta property><link rel><meta name content></head><body>text</body></html>')
        parser.close()

    def test_empty_offers_list_is_ignored(self):
        html = ('<script type="application/ld+json">{"@type":"Product","name":"Thing","offers":[],"color":"red"}</script>'
                '<p>' + 'words ' * 40 + '</p>')
        parser = rn.PageExtractor('https://example.com/')
        parser.feed(html)
        parser.close()
        self.assertTrue(any('color' in line for line in parser.ld_lines))

    def test_malformed_json_page_is_a_research_error(self):
        result = {'url': 'https://example.com/a.json', 'status': 200, 'headers': {'content-type': 'application/json'},
                  'body': b'{not json' + b' ' * 100, 'sha256': '0' * 64}
        with self.assertRaises(rn.ResearchError):
            rn.extract_page(result)


class KeeperTests(unittest.TestCase):
    def test_keeper_is_terminated_when_start_times_out(self):
        class Keeper:
            terminated = False

            def poll(self):
                return None if not self.terminated else 1

            def terminate(self):
                self.terminated = True

        keeper = Keeper()
        clock = iter([0.0, 0.0, 0.0, 100.0, 100.0, 100.0, 100.0])
        with mock.patch.object(rn.os, 'name', 'nt'), \
                mock.patch.object(rn, '_local_get', side_effect=OSError('down')), \
                mock.patch.object(rn.time, 'monotonic', side_effect=lambda: next(clock, 100.0)), \
                mock.patch.object(rn.time, 'sleep'), \
                mock.patch.dict(rn._LOCAL_SEARCH, {'ok': None, 'checked': 0.0}, clear=True):
            self.assertFalse(rn.local_search_available(start=True, runner=lambda *a, **k: keeper))
        self.assertTrue(keeper.terminated)


if __name__ == '__main__':
    unittest.main()
