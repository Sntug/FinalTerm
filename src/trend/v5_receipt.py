"""Receipt validation for v5 offline preview vs real Neo4j-locked receipts."""
from __future__ import annotations

from src.trend.inputs import COUNT_KEYS, validate_receipt


def validate_preview_or_lock_receipt(report: dict, manifest: dict, digest: str, project: str) -> None:
    """Delegate real lock receipts to strict validate_receipt; validate honest offline preview receipts separately."""
    if report.get("mode") == "lock" or not report.get("neo4j_skipped_offline_preview"):
        validate_receipt(report, manifest, digest, project)
        return

    if (
        report.get("mode") != "offline_preview"
        or report.get("locked") is not False
        or report.get("neo4j_skipped_offline_preview") is not True
        or report.get("missing_editions")
        or report.get("project_id") != project
        or report.get("snapshot_id") != manifest["snapshot_id"]
        or report.get("content_sha256") != digest
        or report.get("h7", {}).get("fixture") is not False
        or report["h7"]["snapshot_id"] != manifest["h7"]["snapshot_id"]
    ):
        raise ValueError("Invalid v5 offline preview receipt")

    conditions = report.get("conditions", {})
    if conditions.get("contract", {}).get("passed") is not True:
        raise ValueError("Offline preview contract condition did not pass")

    double = conditions.get("double_load", {})
    if double != {"passed": None, "status": "not_run", "csv_hash": digest, "load_hashes": []}:
        raise ValueError("Offline preview must mark double_load as not_run with empty load_hashes")

    expected = {key: manifest[key] for key in COUNT_KEYS}
    recount = conditions.get("recount", {})
    if recount != {"passed": None, "status": "not_run", "manifest": expected, "neo4j": None}:
        raise ValueError("Offline preview must mark recount as not_run with neo4j=None")
