from __future__ import annotations

import json
from typing import Any


REQUEST_LIMIT_SCHEMA_VERSION = "1.0"
REQUEST_LIMIT_POLICY_ID = "service-ingress-v1"
MAX_REQUEST_ROWS = 500
MAX_CANONICAL_JSON_BYTES = 262_144

ALLOWED_REQUEST_FIELDS = frozenset(
    {"rows", "generated_at", "thresholds", "include_explanation"}
)
ALLOWED_SALES_ROW_FIELDS = frozenset(
    {
        "date",
        "sku",
        "product_name",
        "category",
        "impressions",
        "clicks",
        "orders",
        "units",
        "revenue",
        "ad_spend",
        "cost",
        "stock",
    }
)


def validate_request_limits(payload: Any) -> dict[str, Any]:
    """Validate the bounded JSON service ingress before business analysis starts."""
    if not isinstance(payload, dict):
        raise ValueError("service request must be an object")

    if any(not isinstance(key, str) for key in payload):
        raise ValueError("service request object keys must be strings")
    unknown_fields = sorted(set(payload).difference(ALLOWED_REQUEST_FIELDS))
    if unknown_fields:
        raise ValueError(f"unknown service request fields: {', '.join(unknown_fields)}")

    if "include_explanation" in payload and not isinstance(
        payload["include_explanation"], bool
    ):
        raise ValueError("include_explanation must be boolean")

    rows = payload.get("rows")
    if not isinstance(rows, list) or not rows:
        raise ValueError("service request rows must be a non-empty list")
    if len(rows) > MAX_REQUEST_ROWS:
        raise ValueError(
            f"service request rows exceed maximum of {MAX_REQUEST_ROWS}"
        )
    for child in payload.values():
        _require_string_object_keys(child)
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"service request row {index} must be an object")
        unknown_row_fields = sorted(set(row).difference(ALLOWED_SALES_ROW_FIELDS))
        if unknown_row_fields:
            raise ValueError(
                f"service request row {index} has unknown fields: "
                f"{', '.join(unknown_row_fields)}"
            )

    try:
        encoded = json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, RecursionError) as exc:
        raise ValueError(
            "service request must be finite, acyclic JSON-compatible data"
        ) from exc
    canonical_json_bytes = len(encoded)
    if canonical_json_bytes > MAX_CANONICAL_JSON_BYTES:
        raise ValueError(
            "service request canonical JSON exceeds maximum of "
            f"{MAX_CANONICAL_JSON_BYTES} bytes"
        )

    return {
        "schema_version": REQUEST_LIMIT_SCHEMA_VERSION,
        "policy_id": REQUEST_LIMIT_POLICY_ID,
        "accepted": True,
        "request_fields": sorted(payload),
        "row_count": len(rows),
        "canonical_json_bytes": canonical_json_bytes,
        "limits": {
            "max_rows": MAX_REQUEST_ROWS,
            "max_canonical_json_bytes": MAX_CANONICAL_JSON_BYTES,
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
    }


def validate_request_limit_receipt(receipt: Any) -> dict[str, Any]:
    """Validate the non-writing receipt exposed to reviewers and UI adapters."""
    if not isinstance(receipt, dict):
        raise ValueError("request-limit receipt is missing")
    if (
        receipt.get("schema_version") != REQUEST_LIMIT_SCHEMA_VERSION
        or receipt.get("policy_id") != REQUEST_LIMIT_POLICY_ID
        or receipt.get("accepted") is not True
    ):
        raise ValueError("request-limit receipt identity is invalid")

    row_count = receipt.get("row_count")
    byte_count = receipt.get("canonical_json_bytes")
    if (
        isinstance(row_count, bool)
        or not isinstance(row_count, int)
        or not 1 <= row_count <= MAX_REQUEST_ROWS
    ):
        raise ValueError("request-limit receipt row count is invalid")
    if (
        isinstance(byte_count, bool)
        or not isinstance(byte_count, int)
        or not 1 <= byte_count <= MAX_CANONICAL_JSON_BYTES
    ):
        raise ValueError("request-limit receipt byte count is invalid")

    if receipt.get("limits") != {
        "max_rows": MAX_REQUEST_ROWS,
        "max_canonical_json_bytes": MAX_CANONICAL_JSON_BYTES,
    }:
        raise ValueError("request-limit receipt policy limits are invalid")
    request_fields = receipt.get("request_fields")
    if (
        not isinstance(request_fields, list)
        or "rows" not in request_fields
        or any(not isinstance(field, str) for field in request_fields)
        or not set(request_fields).issubset(ALLOWED_REQUEST_FIELDS)
    ):
        raise ValueError("request-limit receipt fields are invalid")
    expected_checks = {
        "known_request_fields": True,
        "string_object_keys": True,
        "include_explanation_boolean": True,
        "canonical_json_within_limit": True,
        "validated_before_analysis": True,
    }
    if receipt.get("checks") != expected_checks:
        raise ValueError("request-limit receipt checks are invalid")
    if (
        receipt.get("canonicalization") != "utf-8_sorted_keys_compact_json"
        or receipt.get("raw_http_body_limited") is not False
        or receipt.get("persistence_executed") is not False
        or receipt.get("external_action_executed") is not False
    ):
        raise ValueError("request-limit receipt boundary is invalid")
    return {
        "valid": True,
        "policy_id": REQUEST_LIMIT_POLICY_ID,
        "row_count": row_count,
        "canonical_json_bytes": byte_count,
        "max_rows": MAX_REQUEST_ROWS,
        "max_canonical_json_bytes": MAX_CANONICAL_JSON_BYTES,
    }


def _require_string_object_keys(value: Any) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if not isinstance(key, str):
                raise ValueError("service request object keys must be strings")
            _require_string_object_keys(child)
    elif isinstance(value, list):
        for child in value:
            _require_string_object_keys(child)


__all__ = [
    "ALLOWED_REQUEST_FIELDS",
    "ALLOWED_SALES_ROW_FIELDS",
    "MAX_CANONICAL_JSON_BYTES",
    "MAX_REQUEST_ROWS",
    "REQUEST_LIMIT_POLICY_ID",
    "validate_request_limit_receipt",
    "validate_request_limits",
]
