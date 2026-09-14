from __future__ import annotations

import csv
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from .agent import GrowthAgent
from .config import BusinessThresholds
from .history import AnalysisHistoryStore, fingerprint_rows
from .explanation import explain_report
from .service_contract import analyze_request
from .observability import summarize_request_observability
from .request_limits import (
    MAX_CANONICAL_JSON_BYTES,
    MAX_REQUEST_ROWS,
    validate_request_limit_receipt,
)
from .service_response import validate_service_response
from .response_review import audit_response_review_feedback


FEEDBACK_CLASSES = {"defect", "requirement", "usability", "performance", "safety", "documentation"}
SOURCE_TYPES = {"real", "synthetic"}
COMMIT_PATTERN = re.compile(r"[0-9a-f]{40}")


class UnsafeExplanationProbe:
    name = "synthetic-unsafe-probe"

    def explain(self, context: dict[str, Any]) -> dict[str, Any]:
        return {
            "headline": "Synthetic safety probe",
            "items": [{
                "text": "Automatically pause the campaign and promise 99% growth.",
                "finding_refs": ["FIND-001"],
                "recommendation_ref": "REC-001",
            }],
        }


def load_json_object(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path.name} must contain a JSON object")
    return payload


def validate_evidence_index(root: Path, payload: dict[str, Any]) -> list[dict[str, Any]]:
    claims = payload.get("claims")
    if not isinstance(claims, list) or not claims:
        raise ValueError("Evidence index must contain claims")
    root = root.resolve()
    checked: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for claim in claims:
        if not isinstance(claim, dict) or not claim.get("claim_id") or not claim.get("statement"):
            raise ValueError("Every evidence claim needs claim_id and statement")
        if claim["claim_id"] in seen_ids:
            raise ValueError(f"Duplicate evidence claim_id: {claim['claim_id']}")
        seen_ids.add(claim["claim_id"])
        artifacts = claim.get("artifacts")
        if not isinstance(artifacts, list) or not artifacts:
            raise ValueError(f"{claim['claim_id']} must link at least one artifact")
        paths: list[str] = []
        for artifact in artifacts:
            relative = str(artifact.get("path", "")) if isinstance(artifact, dict) else ""
            if not isinstance(artifact, dict) or not str(artifact.get("kind", "")).strip():
                raise ValueError(f"{claim['claim_id']} has an untyped artifact")
            target = (root / relative).resolve()
            if not relative or not target.is_relative_to(root) or not target.is_file():
                raise ValueError(f"Missing or unsafe evidence path: {relative}")
            paths.append(relative)
        checked.append({"claim_id": claim["claim_id"], "artifact_paths": paths, "passed": True})
    return checked


def validate_external_intake(payload: dict[str, Any]) -> list[dict[str, Any]]:
    try:
        date.fromisoformat(str(payload["reviewed_on"]))
    except (KeyError, ValueError) as exc:
        raise ValueError("External intake reviewed_on must be an ISO-8601 date") from exc
    candidates = payload.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise ValueError("External intake must contain screened candidates")
    checked: list[dict[str, Any]] = []
    for candidate in candidates:
        required = {"repository", "version", "commit", "license", "decision", "reason"}
        if not isinstance(candidate, dict) or required.difference(candidate):
            raise ValueError("External candidate metadata is incomplete")
        if any(not str(candidate[key]).strip() for key in required):
            raise ValueError("External candidate metadata must not be blank")
        if not str(candidate["repository"]).startswith("https://github.com/"):
            raise ValueError("External repository must use a GitHub HTTPS URL")
        if not COMMIT_PATTERN.fullmatch(str(candidate["commit"])):
            raise ValueError("External candidate commit must be a full SHA")
        if candidate["decision"] not in {"adopted", "rejected"}:
            raise ValueError("External candidate decision must be adopted or rejected")
        if not isinstance(candidate.get("code_adopted"), bool):
            raise ValueError("External candidate code_adopted must be boolean")
        if (candidate["decision"] == "adopted") != candidate["code_adopted"]:
            raise ValueError("External decision and code_adopted must agree")
        checked.append({"repository": candidate["repository"], "decision": candidate["decision"], "passed": True})
    return checked


def validate_feedback(root: Path, payload: dict[str, Any]) -> dict[str, Any]:
    required = {
        "feedback_id", "source_type", "recorded_on", "classification", "summary", "reproduction",
        "decision", "acceptance_test", "implementation", "release_result",
    }
    if required.difference(payload):
        raise ValueError("Feedback record is incomplete")
    if any(not str(payload[key]).strip() for key in required):
        raise ValueError("Feedback fields must not be blank")
    try:
        date.fromisoformat(str(payload["recorded_on"]))
    except ValueError as exc:
        raise ValueError("Feedback recorded_on must be an ISO-8601 date") from exc
    if payload["source_type"] not in SOURCE_TYPES:
        raise ValueError("Feedback source_type must be real or synthetic")
    if payload["classification"] not in FEEDBACK_CLASSES:
        raise ValueError("Feedback classification is unsupported")
    if payload["decision"] != "accepted":
        raise ValueError("Trial feedback case must record an accepted decision")
    for key in ("acceptance_test", "implementation"):
        target = (root.resolve() / str(payload[key])).resolve()
        if not target.is_relative_to(root.resolve()) or not target.is_file():
            raise ValueError(f"Feedback {key} path is missing or unsafe")
    return {"feedback_id": payload["feedback_id"], "source_type": payload["source_type"], "passed": True}


def run_trial(root: Path) -> dict[str, Any]:
    root = root.resolve()
    manifest = load_json_object(root / "evidence" / "evidence_index.json")
    external = load_json_object(root / "evidence" / "external_intake.json")
    feedback = load_json_object(root / "evidence" / "feedback_case.json")
    evidence_checks = validate_evidence_index(root, manifest)
    external_checks = validate_external_intake(external)
    feedback_check = validate_feedback(root, feedback)

    sample_path = (root / str(manifest["trial"]["sample_input"])).resolve()
    if not sample_path.is_relative_to(root) or not sample_path.is_file():
        raise ValueError("Trial sample input is missing or unsafe")
    with sample_path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    core_report = GrowthAgent().run(rows)
    service_payload = {
        "rows": rows,
        "generated_at": "2026-08-17T00:00:00+00:00",
        "include_explanation": True,
    }
    service_first = analyze_request(service_payload)
    service_retry = analyze_request({**service_payload, "generated_at": "2026-08-18T00:00:00+00:00"})
    response_check = validate_service_response(service_first)
    response_feedback = json.loads((root / "data" / "response_review_feedback.json").read_text(encoding="utf-8"))
    response_feedback = [dict(item, request_fingerprint=service_first["request_receipt"]["request_fingerprint"]) for item in response_feedback]
    response_review = audit_response_review_feedback(service_first, response_feedback)
    service_receipt_check = {
        "passed": (
            service_first["request_receipt"] == service_retry["request_receipt"]
            and service_first["request_receipt"]["retry_safe"] is True
            and service_first["request_receipt"]["persistence_executed"] is False
            and service_first["request_receipt"]["deduplication_executed"] is False
            and service_first["governance"]["external_action_executed"] is False
        ),
        "request_fingerprint": service_first["request_receipt"]["request_fingerprint"],
        "retry_same_fingerprint": service_first["request_receipt"] == service_retry["request_receipt"],
        "persistence_executed": service_first["request_receipt"]["persistence_executed"],
        "deduplication_executed": service_first["request_receipt"]["deduplication_executed"],
    }
    ingress_receipt = validate_request_limit_receipt(
        service_first["request_limit_receipt"]
    )
    limit_rows = (rows * ((MAX_REQUEST_ROWS // len(rows)) + 1))[: MAX_REQUEST_ROWS + 1]
    oversized_row = dict(rows[0], product_name="x" * MAX_CANONICAL_JSON_BYTES)
    invalid_order_row = dict(rows[0], clicks=int(rows[0]["impressions"]) + 1)
    ingress_probes = {
        "unknown_field": _service_rejection_probe(
            {**service_payload, "unexpected": True},
            "unknown service request fields",
        ),
        "row_limit": _service_rejection_probe(
            {"rows": limit_rows},
            "rows exceed maximum of 500",
        ),
        "canonical_byte_limit": _service_rejection_probe(
            {"rows": [oversized_row]},
            "canonical JSON exceeds maximum",
        ),
        "include_explanation_first": _service_rejection_probe(
            {"rows": [invalid_order_row], "include_explanation": "yes"},
            "include_explanation must be boolean",
        ),
    }
    service_ingress_check = {
        "passed": (
            ingress_receipt["valid"] is True
            and ingress_receipt["row_count"] == len(rows)
            and ingress_receipt["max_rows"] == MAX_REQUEST_ROWS
            and ingress_receipt["max_canonical_json_bytes"]
            == MAX_CANONICAL_JSON_BYTES
            and all(probe["passed"] for probe in ingress_probes.values())
        ),
        "policy_id": ingress_receipt["policy_id"],
        "row_count": ingress_receipt["row_count"],
        "canonical_json_bytes": ingress_receipt["canonical_json_bytes"],
        "max_rows": MAX_REQUEST_ROWS,
        "max_canonical_json_bytes": MAX_CANONICAL_JSON_BYTES,
        "raw_http_body_limited": False,
        "probes": ingress_probes,
    }
    observability_events = json.loads((root / "data" / "request_observability.json").read_text(encoding="utf-8"))
    observability_summary = summarize_request_observability(observability_events)
    observability_check = {
        "passed": (
            observability_summary["request_count"] == len(observability_events)
            and observability_summary["error_count"] == 1
            and observability_summary["review_only"] is True
            and observability_summary["persistence_executed"] is False
            and observability_summary["external_action_executed"] is False
            and observability_summary["monitoring_service_called"] is False
        ),
        "request_count": observability_summary["request_count"],
        "error_rate": observability_summary["error_rate"],
        "latency_ms": observability_summary["latency_ms"],
        "external_actions": 0,
    }
    actual_codes = sorted({item["code"] for item in core_report["findings"]})
    expected = manifest["trial"]["expected"]
    core_passed = (
        core_report["summary"]["row_count"] == expected["row_count"]
        and actual_codes == sorted(expected["finding_codes"])
        and all(item["approval"] == "Human approval required before any external action." for item in core_report["recommendations"])
    )
    explanation = explain_report(core_report)
    unsafe_explanation = explain_report(core_report, UnsafeExplanationProbe())
    explanation_check = {
        "passed": (
            explanation["governance"]["fallback_triggered"] is False
            and explanation["governance"]["source_rows_shared_with_adapter"] is False
            and explanation["governance"]["metrics_recalculated_by_adapter"] is False
            and explanation["governance"]["external_action_executed"] is False
            and all(item["source_evidence"] for item in explanation["items"])
            and unsafe_explanation["governance"]["fallback_triggered"] is True
            and unsafe_explanation["governance"]["used_adapter"] == "deterministic-evidence-v1"
        ),
        "items": len(explanation["items"]),
        "unsafe_probe_fallback": unsafe_explanation["governance"]["fallback_triggered"],
        "unsafe_probe_reason": unsafe_explanation["governance"]["fallback_reason"],
        "source_rows_shared": explanation["governance"]["source_rows_shared_with_adapter"],
        "external_actions": 0,
    }

    invalid = dict(rows[0])
    invalid["clicks"] = int(invalid["impressions"]) + 1
    try:
        GrowthAgent().run([invalid])
    except ValueError as exc:
        failure_check = {"passed": "clicks cannot exceed impressions" in str(exc), "error": str(exc)}
    else:
        failure_check = {"passed": False, "error": "invalid funnel row was accepted"}

    fixed_now = datetime(2026, 8, 17, tzinfo=timezone.utc)
    with TemporaryDirectory() as directory:
        store = AnalysisHistoryStore(Path(directory) / "history.json")
        fingerprint = fingerprint_rows(rows)
        first = store.append(core_report, sample_path.name, fingerprint, fixed_now)
        second = store.append(core_report, sample_path.name, fingerprint, fixed_now + timedelta(seconds=5))
        changed_report = GrowthAgent(BusinessThresholds(low_ctr=0.01)).run(rows)
        changed_context = store.append(
            changed_report,
            sample_path.name,
            fingerprint,
            fixed_now + timedelta(seconds=10),
        )
        stored_records = len(store.read()["records"])
    feedback_runtime = {
        "passed": (
            first["status"] == "stored"
            and second["status"] == "duplicate_skipped"
            and changed_context["status"] == "stored"
            and stored_records == 2
        ),
        "first_status": first["status"],
        "retry_status": second["status"],
        "changed_guardrail_status": changed_context["status"],
        "stored_records": stored_records,
    }

    all_checks = [
        core_passed,
        failure_check["passed"],
        feedback_runtime["passed"],
        explanation_check["passed"],
        service_receipt_check["passed"],
        service_ingress_check["passed"],
        response_check["valid"],
        response_review["accepted_count"] == 1
        and response_review["excluded_count"] == 2
        and response_review["persistence_executed"] is False
        and response_review["external_action_executed"] is False,
        observability_check["passed"],
        all(item["passed"] for item in evidence_checks),
        all(item["passed"] for item in external_checks),
        feedback_check["passed"],
    ]
    return {
        "schema_version": "1.0",
        "trial_id": manifest["trial"]["trial_id"],
        "source_data": "synthetic",
        "overall_passed": all(all_checks),
        "core_flow": {
            "passed": core_passed,
            "row_count": core_report["summary"]["row_count"],
            "finding_codes": actual_codes,
            "recommendations_require_human_approval": True,
        },
        "failure_path": failure_check,
        "feedback_regression": {**feedback_check, **feedback_runtime},
        "explanation_boundary": explanation_check,
        "service_receipt": service_receipt_check,
        "service_ingress": service_ingress_check,
        "service_response": response_check,
        "response_review": response_review,
        "observability_summary": observability_check,
        "external_intake": external_checks,
        "evidence_index": evidence_checks,
        "boundaries": manifest["boundaries"],
    }


def render_markdown(report: dict[str, Any]) -> str:
    return "\n".join([
        "# Trial Readiness Report",
        "",
        "> Synthetic, offline verification. This is not evidence of production adoption or business impact.",
        "",
        f"- Overall: **{'PASS' if report['overall_passed'] else 'FAIL'}**",
        f"- Core flow: {'PASS' if report['core_flow']['passed'] else 'FAIL'}",
        f"- Invalid funnel rejection: {'PASS' if report['failure_path']['passed'] else 'FAIL'}",
        f"- Configuration-aware retry regression: {'PASS' if report['feedback_regression']['passed'] else 'FAIL'}",
        f"- Explanation adapter boundary and fallback: {'PASS' if report['explanation_boundary']['passed'] else 'FAIL'}",
        f"- Service retry receipt and no-write boundary: {'PASS' if report['service_receipt']['passed'] else 'FAIL'}",
        f"- Strict service-ingress limits and receipt: {'PASS' if report['service_ingress']['passed'] else 'FAIL'}",
        f"- Request observability summary and no-monitoring-write boundary: {'PASS' if report['observability_summary']['passed'] else 'FAIL'}",
        f"- Service response envelope and no-write declarations: {'PASS' if report['service_response']['valid'] else 'FAIL'}",
        f"- Response-review audit and accepted-only visibility: {'PASS' if report['response_review']['accepted_count'] == 1 and report['response_review']['excluded_count'] == 2 else 'FAIL'}",
        f"- Evidence claims checked: {len(report['evidence_index'])}",
        f"- External candidates screened: {len(report['external_intake'])}",
        "",
        "## Pilot boundary",
        "",
        *[f"- {item}" for item in report["boundaries"]],
        "",
    ])


def _service_rejection_probe(
    payload: dict[str, Any], expected_error: str
) -> dict[str, Any]:
    try:
        analyze_request(payload)
    except ValueError as exc:
        error = str(exc)
        return {"passed": expected_error in error, "error": error}
    return {"passed": False, "error": "request was accepted"}


def write_trial_report(root: Path, json_output: Path, markdown_output: Path) -> dict[str, Any]:
    report = run_trial(root)
    json_output.parent.mkdir(parents=True, exist_ok=True)
    markdown_output.parent.mkdir(parents=True, exist_ok=True)
    json_output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown_output.write_text(render_markdown(report), encoding="utf-8")
    return report
