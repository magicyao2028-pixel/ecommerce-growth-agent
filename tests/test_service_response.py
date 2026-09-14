import unittest

from ecommerce_growth_agent.service_response import validate_service_response


class ServiceResponseTests(unittest.TestCase):
    def setUp(self):
        self.payload = {
            "schema_version": "1.0",
            "status": "ok",
            "report": {},
            "request_limit_receipt": {
                "schema_version": "1.0",
                "policy_id": "service-ingress-v1",
                "accepted": True,
                "request_fields": ["rows"],
                "row_count": 1,
                "canonical_json_bytes": 100,
                "limits": {
                    "max_rows": 500,
                    "max_canonical_json_bytes": 262144,
                },
                "checks": {
                    "known_request_fields": True,
                    "string_object_keys": True,
                    "include_explanation_boolean": True,
                    "canonical_json_within_limit": True,
                    "validated_before_analysis": True,
                },
                "canonicalization": "utf-8_sorted_keys_compact_json",
                "raw_http_body_limited": False,
                "persistence_executed": False,
                "external_action_executed": False,
            },
            "request_receipt": {
                "request_fingerprint": "sha256:" + "a" * 64,
                "persistence_executed": False,
                "deduplication_executed": False,
                "external_action_executed": False,
            },
            "governance": {
                "persistence_executed": False,
                "external_action_executed": False,
                "human_approval_required": True,
            },
        }

    def test_validates_non_writing_envelope(self):
        result = validate_service_response(self.payload)
        self.assertTrue(result["valid"])
        self.assertTrue(result["human_approval_required"])

    def test_rejects_bad_fingerprint(self):
        self.payload["request_receipt"]["request_fingerprint"] = "not-a-fingerprint"
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            validate_service_response(self.payload)

    def test_rejects_external_action_declaration(self):
        self.payload["governance"]["external_action_executed"] = True
        with self.assertRaisesRegex(ValueError, "governance"):
            validate_service_response(self.payload)

    def test_rejects_invalid_request_limit_receipt(self):
        self.payload["request_limit_receipt"]["row_count"] = 501
        with self.assertRaisesRegex(ValueError, "request-limit receipt"):
            validate_service_response(self.payload)


if __name__ == "__main__":
    unittest.main()
