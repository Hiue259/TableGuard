import io
import json
import unittest
from decimal import Decimal

from tableguard.engine import ContractError, load_contract, parse_contract, validate_csv


def column(name="id", typ="string", **kwargs):
    return dict(name=name, type=typ, **kwargs)


def contract(columns=None, **kwargs):
    return parse_contract(dict(version=1, columns=columns or [column()], **kwargs))


def report(csv_text, parsed=None, **kwargs):
    return validate_csv(io.StringIO(csv_text), parsed or contract(), **kwargs).as_dict()


class EngineTests(unittest.TestCase):
    def test_clean(self):
        r = report("id\n123\n456\n")
        self.assertEqual((r["status"], r["complete"], r["data_rows_scanned"]), ("passed", True, 2))

    def test_required(self):
        r = report('id\n""\n"  "\n')
        self.assertEqual(r["counts"], {"blank_required": 2})

    def test_nullable(self):
        self.assertEqual(report('id\n""\n', contract([column(nullable=True)]))["status"], "passed")

    def test_version_strict(self):
        for version in (True, 1.0, "1", None):
            with self.subTest(version=version), self.assertRaises(ContractError):
                parse_contract(dict(version=version, columns=[column()]))

    def test_duplicate_json_keys(self):
        with self.assertRaises(ContractError):
            load_contract(io.StringIO('{"version":1,"version":1,"columns":[]}'))

    def test_unknown_property_rejected(self):
        with self.assertRaises(ContractError):
            contract([column(minimum=0)])

    def test_wrong_types_rejected(self):
        for spec in [column(typ=[]), column(nullable=1), column(typ="date", min=1),
                     column(typ="integer", min=True), column(typ="integer", min="1"), column(max_length=-1),
                     column(min_length=3, max_length=2), column(enum=[""]), column(enum={})]:
            with self.subTest(spec=spec), self.assertRaises(ContractError):
                contract([spec])

    def test_key_missing_or_invalid(self):
        for columns, keys in [([column(nullable=True)], [["id"]]), ([column()], [["other"]]),
                               ([column()], [["id", "id"]]), ([column()], [["id"], ["id"]]),
                               ([column(required_column=False)], [["id"]]), ([column()], [[3]])]:
            with self.subTest(keys=keys), self.assertRaises(ContractError):
                contract(columns, unique_keys=keys)

    def test_reordered_headers(self):
        c = contract([column(), column("quantity", "integer")])
        self.assertEqual(report("quantity,id\n2,A\n", c)["status"], "passed")

    def test_optional_header_absent(self):
        c = contract([column(), column("other", required_column=False)])
        self.assertEqual(report("id\nA\n", c)["status"], "passed")

    def test_extra_allowed(self):
        self.assertEqual(report("id,other\nA,X\n", contract(allow_extra_columns=True))["status"], "passed")

    def test_missing_and_extra_header(self):
        r = report("PRIVATE-NAME\nPRIVATE-VALUE\n")
        self.assertEqual(r["counts"], {"missing_column": 1, "unexpected_column": 1})
        self.assertFalse(r["complete"])
        self.assertEqual(r["status"], "failed")
        self.assertNotIn("PRIVATE", json.dumps(r))
        self.assertEqual(r["data_rows_scanned"], 0)

    def test_empty_file(self):
        self.assertEqual(report("")["counts"], {"missing_header": 1})

    def test_blank_and_duplicate_headers(self):
        r = report("id,id, \nA,A,X\n", contract(allow_extra_columns=True))
        self.assertEqual(r["counts"], {"blank_header": 1, "duplicate_header": 1})

    def test_bad_row_width(self):
        r = report("id\nA,B\n\nC\n")
        self.assertEqual(r["counts"], {"row_width_mismatch": 2})
        self.assertEqual(r["data_rows_scanned"], 3)
        self.assertEqual(r["data_rows_with_violations"], 2)

    def test_multiline_quoted(self):
        r = report('id\n"line one\nline two"\n""\n')
        self.assertEqual(r["samples"], [{"code": "blank_required", "row": 2, "column": 1}])

    def test_composite_duplicate(self):
        c = contract([column(), column("branch")], unique_keys=[["id", "branch"]])
        r = report("id,branch\nA,X\nA,Y\nA,X\nA,Y\n", c)
        self.assertEqual(r["counts"], {"duplicate_key": 2})
        self.assertEqual([s["first_row"] for s in r["samples"]], [1, 2])

    def test_invalid_keys_skipped(self):
        c = contract(unique_keys=[["id"]])
        r = report('id\n""\n""\n', c)
        self.assertEqual(r["counts"], {"blank_required": 2})

    def test_key_exact_representation(self):
        c = contract([column("id", "integer")], unique_keys=[["id"]])
        self.assertEqual(report("id\n01\n1\n", c)["status"], "passed")

    def test_integer_syntax_and_boundary(self):
        c = contract([column("id", "integer", min=-1, max=1)])
        r = report("id\n-1\n+1\n0\n1.0\n1e0\n2\n-2\n١\n", c)
        self.assertEqual(r["counts"], {"above_max": 1, "below_min": 1, "invalid_integer": 3})

    def test_decimal_precision(self):
        c = contract([column("id", "number", min=Decimal("0.1"), max=Decimal("0.3"))])
        r = report("id\n0.3\n0.3000000000000000001\n0.09999999999999999\n1e-1\n", c)
        self.assertEqual(r["counts"], {"above_max": 1, "below_min": 1})

    def test_non_finite_and_extreme_numbers(self):
        c = contract([column("id", "number")])
        r = report("id\nNaN\nInfinity\n-Inf\n1e9999999\n" + "1" * 513 + "\n", c)
        self.assertEqual(r["counts"], {"invalid_number": 5})

    def test_invalid_range_contract(self):
        with self.assertRaises(ContractError):
            contract([column(typ="number", min=2, max=1)])

    def test_date_strict(self):
        c = contract([column("id", "date")])
        r = report("id\n2024-02-29\n2025-02-29\n2024-2-29\n20240229\n2024-W09-4\n", c)
        self.assertEqual(r["counts"], {"invalid_date": 4})

    def test_boolean_strict(self):
        c = contract([column("id", "boolean")])
        self.assertEqual(report("id\ntrue\nfalse\nTrue\n1\n", c)["counts"], {"invalid_boolean": 2})

    def test_enums_and_length(self):
        c = contract([column(enum=["ok"], min_length=2, max_length=2)])
        self.assertEqual(report("id\nok\nx\nlong\n", c)["counts"],
                         {"not_in_enum": 2, "too_long": 1, "too_short": 1})

    def test_sample_cap(self):
        r = report('id\n""\n""\n""\n', max_samples=1)
        self.assertEqual((r["violation_count"], len(r["samples"]), r["samples_omitted"]), (3, 1, 2))

    def test_limit_incomplete(self):
        r = report("id\nA\nB\n", max_rows=1)
        self.assertEqual(r["counts"], {"row_limit_exceeded": 1})
        self.assertFalse(r["complete"])
        self.assertEqual(r["status"], "error")
        self.assertEqual(r["data_rows_scanned"], 1)

    def test_exact_limit(self):
        self.assertTrue(report("id\nA\n", max_rows=1)["complete"])

    def test_bad_quote(self):
        r = report('id\n"SECRET')
        self.assertEqual(r["counts"], {"csv_read_error": 1})
        self.assertFalse(r["complete"])
        self.assertNotIn("SECRET", json.dumps(r))

    def test_public_report_does_not_echo_values(self):
        c = contract([column("SENSITIVE_HEADER", "integer")], unique_keys=[["SENSITIVE_HEADER"]])
        r = report("SENSITIVE_HEADER\nSENSITIVE_VALUE\n1234567890\n1234567890\n", c)
        serialized = json.dumps(r)
        for secret in ("SENSITIVE_HEADER", "SENSITIVE_VALUE", "1234567890"):
            self.assertNotIn(secret, serialized)


if __name__ == "__main__":
    unittest.main()
