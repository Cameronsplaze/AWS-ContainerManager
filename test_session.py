import unittest
from unittest.mock import patch

import session


class SessionTest(unittest.TestCase):
    @patch("socket.gethostbyname", return_value="192.0.2.1")
    @patch("subprocess.check_output")
    def test_resolution(self, lookup, dns):
        lookup.return_value = "i-0123\n"
        self.assertEqual(session.instance_id("example.org"), "i-0123")
        self.assertIn("Name=ip-address,Values=192.0.2.1", lookup.call_args.args[0])
        for result in ("", "i-1 i-2"):
            lookup.return_value = result
            with self.assertRaises(ValueError):
                session.instance_id("example.org")
