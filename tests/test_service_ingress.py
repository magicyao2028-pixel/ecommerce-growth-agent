import unittest
from pathlib import Path
from unittest.mock import patch

from ecommerce_growth_agent import (
    MAX_CANONICAL_JSON_BYTES,
    MAX_REQUEST_ROWS,
    __version__,
    analyze_request,
    validate_request_limit_receipt,
)
from ecommerce_growth_agent.service import SERVICE_VERSION


ROOT = Path(__file__).parents[1]


def row(**overrides):
    value = {
        "date": "2026-07-01",
        "sku": "SKU-001",
        "product_name": "Sample Product",
        "category": "Food",
        "impressions": 1000,
        "clicks": 40,
        "orders": 4,
        "units": 5,
        "revenue": 500,
        "ad_spend": 100,
        "cost": 250,
        "stock": 30,
    }
    value.update(overrides)
    return value


class ServiceIngressTests(unittest.TestCase):
    def test_emits_reviewable_request_limit_receipt(self):
        result = analyze_request({"rows": [row()], "include_explanation": False})
        receipt = result["request_limit_receipt"]
        checked = validate_request_limit_receipt(receipt)

        self.assertTrue(checked["valid"])
        self.assertEqual(receipt["row_count"], 1)
        self.assertLessEqual(receipt["canonical_json_bytes"], MAX_CANONICAL_JSON_BYTES)
        self.assertEqual(receipt["limits"]["max_rows"], MAX_REQUEST_ROWS)
        self.assertTrue(receipt["checks"]["validated_before_analysis"])
        self.assertFalse(receipt["raw_http_body_limited"])
        self.assertFalse(receipt["persistence_executed"])

    def test_rejects_unknown_request_and_row_fields(self):
        with self.assertRaisesRegex(ValueError, "unknown service request fields"):
            analyze_request({"rows": [row()], "unexpected": True})
        with self.assertRaisesRegex(ValueError, "row 0 has unknown fields"):
            analyze_request({"rows": [row(unexpected=True)]})

    def test_rejects_non_string_object_keys(self):
        with self.assertRaisesRegex(ValueError, "object keys must be strings"):
            analyze_request({"rows": [row()], 7: "invalid"})
        changed = row()
        changed[7] = "invalid"
        with self.assertRaisesRegex(ValueError, "object keys must be strings"):
            analyze_request({"rows": [changed]})

    def test_row_limit_accepts_500_and_rejects_501(self):
        accepted = analyze_request(
            {"rows": [row(sku=f"SKU-{index:03d}") for index in range(MAX_REQUEST_ROWS)]}
        )
        self.assertEqual(accepted["report"]["summary"]["row_count"], MAX_REQUEST_ROWS)
        with self.assertRaisesRegex(ValueError, "rows exceed maximum of 500"):
            analyze_request(
                {"rows": [row(sku=f"SKU-{index:03d}") for index in range(MAX_REQUEST_ROWS + 1)]}
            )

    def test_rejects_oversized_canonical_json(self):
        with self.assertRaisesRegex(ValueError, "canonical JSON exceeds maximum"):
            analyze_request(
                {"rows": [row(product_name="x" * MAX_CANONICAL_JSON_BYTES)]}
            )

    @patch("ecommerce_growth_agent.service_contract.GrowthAgent.run")
    def test_include_explanation_is_validated_before_analysis(self, run):
        with self.assertRaisesRegex(ValueError, "include_explanation must be boolean"):
            analyze_request(
                {"rows": [row(clicks=2000)], "include_explanation": "yes"}
            )
        run.assert_not_called()

    def test_service_and_package_versions_match(self):
        project_lines = (ROOT / "pyproject.toml").read_text(encoding="utf-8").splitlines()
        metadata_version = next(
            line.split("=", 1)[1].strip().strip('"')
            for line in project_lines
            if line.startswith("version = ")
        )
        self.assertEqual(__version__, "1.1.0")
        self.assertEqual(SERVICE_VERSION, __version__)
        self.assertEqual(metadata_version, __version__)


if __name__ == "__main__":
    unittest.main()
