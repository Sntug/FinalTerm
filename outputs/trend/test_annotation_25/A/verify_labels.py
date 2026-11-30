"""Standalone structural checks for an independent, prediction-free test annotation kit."""
import argparse
import csv
from datetime import datetime
import hashlib
import json
from pathlib import Path

FIELDS = "annotator annotation_origin split venue_edition paper_id text_version_id normalized_text_sha256 start_char end_char evidence_text entity_type entity_name entity_id relation_type".split()
TRACK_FIELDS = "annotator split venue_edition paper_id text_version_id normalized_text_sha256 status annotation_count reviewed_at notes".split()
RELATIONS = {"Task": "STUDIES_TASK", "Method": "USES_METHOD", "Dataset": "EVALUATED_ON"}
STATES = {"not_started", "in_progress", "completed_empty", "completed_with_labels"}


def digest(body):
    return hashlib.sha256(body).hexdigest()


def read_csv(path, fields):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != fields:
            raise ValueError("Wrong CSV header: " + path.name)
        rows = list(reader)
    if any(set(r) != set(fields) or any(v is None for v in r.values()) for r in rows):
        raise ValueError("Malformed CSV: " + path.name)
    return rows


def check(folder, annotations, tracking, allow_incomplete=False):
    folder = Path(folder).resolve()
    manifest = json.loads((folder / "package_manifest.json").read_text("utf8"))
    for name, expected in manifest["readonly_files"].items():
        path = (folder / name).resolve()
        if not path.is_relative_to(folder) or digest(path.read_bytes()) != expected:
            raise ValueError("Read-only kit file changed: " + name)
    papers = [json.loads(line) for line in (folder / "abstracts.jsonl").read_text("utf8").splitlines()]
    by_id = {p["paper_id"]: p for p in papers}
    if len(papers) != 25 or len(by_id) != 25:
        raise ValueError("Need exactly 25 distinct test papers")
    for paper in papers:
        if paper["split"] != "test" or digest(paper["normalized_text"].encode()) != paper["normalized_text_sha256"]:
            raise ValueError("Invalid source abstract hash/split")
    dictionary = json.loads((folder / "dictionary_v3.json").read_text("utf8"))
    entities = {e["id"]: dict(e, label=label) for group, label in (
        ("tasks", "Task"), ("methods", "Method"), ("datasets", "Dataset")) for e in dictionary[group]}
    actor = manifest["annotator"]
    rows = read_csv(Path(annotations), FIELDS)
    progress = read_csv(Path(tracking), TRACK_FIELDS)
    if len(progress) != 25 or {r["paper_id"] for r in progress} != set(by_id):
        raise ValueError("Tracking must contain each of the 25 papers exactly once")
    seen, counts = set(), {p: 0 for p in by_id}

    def binding(row):
        paper = by_id.get(row["paper_id"])
        if not paper or row["annotator"] != actor or row["split"] != "test":
            raise ValueError("Wrong annotator/paper/split")
        if any(row[k] != paper[k] for k in ("venue_edition", "text_version_id", "normalized_text_sha256")):
            raise ValueError("Stale annotation text binding")
        return paper

    for row in rows:
        paper = binding(row)
        if row["annotation_origin"] != "manual_independent":
            raise ValueError("Annotation origin must state the actual independent manual protocol")
        a, b = int(row["start_char"]), int(row["end_char"])
        if not 0 <= a < b <= len(paper["normalized_text"]) or paper["normalized_text"][a:b] != row["evidence_text"]:
            raise ValueError("Invalid exact Unicode span")
        label = row["entity_type"]
        if label not in RELATIONS or not row["entity_name"].strip():
            raise ValueError("Missing entity type/name")
        if row["relation_type"] not in ("", RELATIONS[label]):
            raise ValueError("Wrong relation for entity type")
        if row["entity_id"]:
            entity = entities.get(row["entity_id"])
            if not entity or entity["label"] != label or row["entity_name"] != entity["name"]:
                raise ValueError("Unknown ID or noncanonical type/name")
        key = (row["paper_id"], a, b, label)
        if key in seen:
            raise ValueError("Duplicate annotation span/type")
        seen.add(key)
        counts[row["paper_id"]] += 1
    completed = 0
    for row in progress:
        binding(row)
        state, count = row["status"], counts[row["paper_id"]]
        if state not in STATES:
            raise ValueError("Unknown tracking state")
        if state == "not_started" and (count or row["annotation_count"] or row["reviewed_at"]):
            raise ValueError("Unstarted paper has annotation/completion data")
        if state != "not_started" and row["annotation_count"] != str(count):
            raise ValueError("Tracking annotation count mismatch")
        if state.startswith("completed_"):
            completed += 1
            if state != ("completed_with_labels" if count else "completed_empty"):
                raise ValueError("Completed state differs from annotations")
            stamp = datetime.fromisoformat(row["reviewed_at"].replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                raise ValueError("Completion time must have timezone")
        elif row["reviewed_at"]:
            raise ValueError("Incomplete paper has completion time")
    if not allow_incomplete and completed != 25:
        raise ValueError(f"Independent pass incomplete: {completed}/25 papers confirmed")
    return dict(structural_checks_passed=True, annotator=actor, papers=25, completed=completed,
                annotation_rows=len(rows), final_ready=completed == 25, semantic_correctness_checked=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--annotations", type=Path, required=True)
    parser.add_argument("--tracking", type=Path, required=True)
    parser.add_argument("--allow-incomplete", action="store_true")
    args = parser.parse_args()
    try:
        result = check(Path(__file__).resolve().parent, args.annotations, args.tracking, args.allow_incomplete)
    except (ValueError, KeyError, OSError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
