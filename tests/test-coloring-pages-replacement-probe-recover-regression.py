#!/usr/bin/env python3
"""Regressions for 2026-12-21 stuck Confirm (activity 6828876 page 3).

1. Public probe sent the default Python-urllib User-Agent, which
   Cloudflare Browser Integrity Check blocks with 403, so a published
   replacement could never reach PUBLIC_VERIFIED.
2. Recovery projected validation rejected every older retained chain,
   so Recover failed with 'projected ADMIN terminal drift' once a
   second chain existed.
"""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'ops/lib'))

import coloring_pages_replacement_coordinator_v2 as coordinator
import coloring_pages_replacement_public_probe_v2 as probe


class ProbeUserAgentTest(unittest.TestCase):
    def test_read_public_identifies_client(self):
        seen = {}

        class Response:
            status = 200
            headers = {}

            def geturl(self):
                return probe.ORIGIN + '/catalog.json'

            def read(self, limit):
                return b'[]'

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        class Opener:
            def open(self, request, timeout=None):
                seen['ua'] = request.get_header('User-agent')
                return Response()

        with patch.object(probe.urllib.request, 'build_opener',
                          lambda *a: Opener()):
            self.assertEqual(probe.read_public('/catalog.json', 100), b'[]')
        self.assertEqual(seen['ua'], 'Ausmalwiese-Admin/1.0')
        self.assertNotIn('Python-urllib', seen['ua'])


class ProjectedCheckAdminTest(unittest.TestCase):
    def test_older_chains_use_actual_receipt_check(self):
        calls = []
        check = coordinator.ProductionBackend.projected_check_admin(
            'a' * 32, {'state': 'VERIFIED'}, b'png',
            lambda t, record, raw: calls.append(t))
        # The chain being recovered must match the projected terminal.
        check('a' * 32, {'state': 'VERIFIED'}, b'png')
        with self.assertRaises(Exception):
            check('a' * 32, {'state': 'DISPATCHING'}, b'png')
        # An older retained chain goes through the real receipt check.
        check('b' * 32, {'state': 'VERIFIED'}, b'old')
        self.assertEqual(calls, ['b' * 32])


if __name__ == '__main__':
    unittest.main()
