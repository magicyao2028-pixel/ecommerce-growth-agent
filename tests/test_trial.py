import json
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from ecommerce_growth_agent.trial import (
    load_json_object,
    run_trial,
    validate_evidence_index,
    validate_external_intake,
    validate_feedback,
    write_trial_report,
)


ROOT = Path(__file__).parents[1]


class TrialReadinessTests(unittest.TestCase):
    def test_complete_trial_passes(self):
        report = run_trial(ROOT)
        self.assertTrue(report["overall_passed"])
        self.assertEqual(report["feedback_regression"]["retry_status"], "duplicate_skipped")
        self.assertEqual(report["feedback_regression"]["changed_guardrail_status"], "stored")
        self.assertEqual(report["feedback_regression"]["stored_records"], 2)
        self.assertTrue(report["failure_path"]["passed"])
        self.assertTrue(report["explanation_boundary"]["passed"])
        self.assertTrue(report["explanation_boundary"]["unsafe_probe_fallback"])
        self.assertEqual(report["explanation_boundary"]["external_actions"], 0)
        self.assertTrue(report["service_receipt"]["passed"])
        self.assertTrue(report["service_receipt"]["retry_same_fingerprint"])
        self.assertFalse(report["service_receipt"]["persistence_executed"])
        self.assertTrue(report["service_ingress"]["passed"])
        self.assertEqual(report["service_ingress"]["max_rows"], 500)
        self.assertEqual(report["service_ingress"]["max_canonical_json_bytes"], 262144)
        self.assertTrue(all(
            item["passed"] for item in report["service_ingress"]["probes"].values()
        ))
        self.assertTrue(report["observability_summary"]["passed"])
        self.assertEqual(report["observability_summary"]["request_count"], 5)

    def test_evidence_index_links_real_files(self):
        payload = load_json_object(ROOT / "evidence" / "evidence_index.json")
        checked = validate_evidence_index(ROOT, payload)
        self.assertGreaterEqual(len(checked), 6)
        self.assertTrue(all(item["passed"] for item in checked))

    def test_external_intake_rejects_short_commit(self):
        payload = load_json_object(ROOT / "evidence" / "external_intake.json")
        changed = deepcopy(payload)
        changed["candidates"][0]["commit"] = "abc123"
        with self.assertRaisesRegex(ValueError, "full SHA"):
            validate_external_intake(changed)

    def test_feedback_source_must_be_explicit(self):
        payload = load_json_object(ROOT / "evidence" / "feedback_case.json")
        changed = deepcopy(payload)
        changed["source_type"] = "customer"
        with self.assertRaisesRegex(ValueError, "real or synthetic"):
            validate_feedback(ROOT, changed)

    def test_governance_metadata_rejects_inconsistent_adoption_and_bad_date(self):
        external = load_json_object(ROOT / "evidence" / "external_intake.json")
        inconsistent = deepcopy(external)
        inconsistent["candidates"][0]["code_adopted"] = True
        with self.assertRaisesRegex(ValueError, "must agree"):
            validate_external_intake(inconsistent)

        feedback = load_json_object(ROOT / "evidence" / "feedback_case.json")
        bad_date = deepcopy(feedback)
        bad_date["recorded_on"] = "August 17"
        with self.assertRaisesRegex(ValueError, "ISO-8601"):
            validate_feedback(ROOT, bad_date)

    def test_report_is_reproducible(self):
        with TemporaryDirectory() as directory:
            json_path = Path(directory) / "trial.json"
            md_path = Path(directory) / "trial.md"
            first = write_trial_report(ROOT, json_path, md_path)
            second = write_trial_report(ROOT, json_path, md_path)
        self.assertEqual(first, second)
        self.assertTrue(json.loads(json.dumps(first))["overall_passed"])


if __name__ == "__main__":
    unittest.main()
