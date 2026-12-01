from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import arrow_polynomial
import audit_spherical_connections as audit


class SphericalConnectionAuditTests(unittest.TestCase):
    def test_crossing_relabeling_transports_signs_and_ignores_auxiliary_arcs(self):
        self.assertEqual(audit.parse_code("-2 1 -1 2|+-|88,91", "fixture"), ("-1 2 -2 1", "-+"))
        self.assertEqual(audit.parse_code("||0", "empty"), ("", ""))

    def test_malformed_crossing_data_fails_closed(self):
        for value in ("1 1|+|0", "1 -1|--|0", "-1 1|? |0", "1 -1|+|bad"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                audit.parse_code(value, "bad")

    def test_every_certificate_move_family_is_converted_for_the_shared_auditor(self):
        cases = {
            "r1-:-1": "RemoveR1(-1)",
            "r2-:0,1,2,3:-1,2,1,-2": "RemoveR2([0, 1, 2, 3])",
            "r1+:0:-1:1": "AddR1 { arc: 0, sign: -1, over: 1 }",
            "r2+:0,1:2,3:1:0": "AddR2 { a: (0, 1), b: (2, 3), over: 1, region: 0 }",
            "r3:0,1;2,3;4,5:1,1;2,-1;3,1": (
                "R3 { where_: [(0, 1), (2, 3), (4, 5)], "
                "triangle: [(1, 1), (2, -1), (3, 1)] }"
            ),
        }
        for encoded, expected in cases.items():
            with self.subTest(encoded=encoded):
                self.assertEqual(audit.debug_move(encoded), expected)

    def test_certificate_path_continuity_and_terminal_are_checked(self):
        source = audit.parse_code("-1 1|-|1", "source")
        empty = ("", "")
        certificate = (
            "connected-sphere-v1\tri\tidentity\t||0\t||0\t1\tsphere-v1\n"
            "step\tL\t0\t-1,1|-|0,1,2\tr1-:-1\t||0\n"
            "transform\tidentity\t||0\n"
        )
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "ri.cert"
            path.write_text(certificate)
            parsed = audit.parse_certificate(path, "ri", source, empty)
            self.assertEqual(parsed["declared_steps"], 1)
            self.assertEqual(parsed["paths"]["L"][0]["move"], "RemoveR1(-1)")
            path.write_text(certificate.replace("step\tL\t0", "step\tL\t1"))
            with self.assertRaisesRegex(ValueError, "nonconsecutive"):
                audit.parse_certificate(path, "ri", source, empty)

    def test_normalized_a_inversion_orbit(self):
        self.assertEqual(
            arrow_polynomial.orbit_key("+ A^2 + L1"),
            arrow_polynomial.orbit_key("+ A^(-2) + L1"),
        )


if __name__ == "__main__":
    unittest.main()
