"""Explain scored FP/FN without modifying adjudicated labels or production rules."""
import csv
import json
from collections import Counter, defaultdict

from .evaluate_dev import load_dev, ner_key, re_key, score, write_csv, write_json
from .rules import Extractor


def overlaps(a, b):
    return max(int(a["start_char"]), int(b["start_char"])) < min(int(a["end_char"]), int(b["end_char"]))


def analyze(root, output):
    gold, papers = load_dev(root)
    paper_by_id = {p["paper_id"]: p for p in papers}
    predictions = [json.loads(line) for line in (output / "predictions.jsonl").read_text("utf8").splitlines()]
    errors = list(csv.DictReader((output / "errors.csv").open(encoding="utf-8-sig")))
    gold_by_paper, predicted = defaultdict(list), defaultdict(list)
    for row in gold:
        gold_by_paper[row["paper_id"]].append(row)
    for row in predictions:
        predicted[row["configuration"], row["task"], row["paper_id"]].append(row)
    reasons, detailed = Counter(), []
    dictionaries = {
        "T1_A4_B5": {**json.loads((root / "config/a4_dictionary.json").read_text("utf8")),
                    "methods": json.loads((root / "config/b5_method_dictionary.json").read_text("utf8"))["methods"]},
        "T1_v3": json.loads((root / "outputs/trend/pre_h7_review/v3/a_trend_dictionary_v3.draft.json").read_text("utf8"))}
    extractors = {name: Extractor(d, "blank") for name, d in dictionaries.items()}
    gates = {}
    for name, ex in extractors.items():
        for p in papers:
            gates[name, p["paper_id"]] = list(ex.candidates(p["normalized_text"], "abstract", p["normalized_text"]))
    for row in errors:
        name, task, pid = row["configuration"], row["task"], row["paper_id"]
        other = gold_by_paper[pid] if row["error"] == "FP" else predicted[name, task, pid]
        related = []
        detail = ""
        if task == "NER":
            related = [r for r in other if overlaps(row, r)]
            exact_other_type = any(int(r["start_char"]) == int(row["start_char"]) and
                                   int(r["end_char"]) == int(row["end_char"]) and
                                   r["entity_type"] != row["entity_type"] for r in related)
            if exact_other_type:
                cause = "type_conflict"
            elif related:
                cause = "boundary_or_nested_overlap"
            elif row["error"] == "FN":
                cause = "missed_unmapped_concept" if not row["entity_id"] else "missed_mapped_concept"
            else:
                cause = "extra_unmatched_mention"
        else:
            related = [r for r in other if r.get("entity_id") == row["entity_id"]]
            if row["error"] == "FN" and name in extractors:
                candidates = [c for c in gates[name, pid] if c.entity_id == row["entity_id"]]
                cause = "relation_gate_rejection" if candidates else "no_dictionary_surface"
                detail = "|".join(sorted({c.reason or "accepted" for c in candidates}))
            elif row["error"] == "FP":
                if related:
                    cause = "relation_role_or_type_conflict"
                else:
                    # This is a diagnostic, not a waiver: all predicted IDs remain in the RE denominator.
                    cause = "predicted_id_absent_from_gold_paper"
            else:
                same_id = [r for r in predicted[name, "NER", pid] if r.get("entity_id") == row["entity_id"]]
                cause = "relation_role_missing" if same_id else "entity_or_id_missing"
        reasons[name, task, row["error"], cause] += 1
        text = paper_by_id[pid]["normalized_text"]
        start, end = int(row["start_char"]), int(row["end_char"])
        detailed.append(dict(**row, diagnostic=cause, gate_reasons=detail,
            related_spans=json.dumps([dict(start_char=r["start_char"], end_char=r["end_char"],
                evidence_text=r["evidence_text"], entity_type=r["entity_type"], entity_id=r.get("entity_id", ""),
                relation_type=r.get("relation_type", "")) for r in related], ensure_ascii=False),
            context=text[max(0,start-100):min(len(text),end+130)]))
    write_csv(output / "error_review.csv", detailed, list(detailed[0]))
    totals = [dict(configuration=k[0], task=k[1], error=k[2], diagnostic=k[3], count=v)
              for k,v in sorted(reasons.items())]
    write_csv(output / "error_categories.csv", totals, list(totals[0]))
    per_paper = []
    for name in sorted({r["configuration"] for r in predictions}):
        for paper in papers:
            pid = paper["paper_id"]
            for task, key in [("NER", ner_key), ("RE", re_key)]:
                expected = {key(r) for r in gold_by_paper[pid] if task == "NER" or
                            (r["entity_id"] and r["relation_type"])}
                actual = {key(r) for r in predicted[name, task, pid]}
                per_paper.append(dict(configuration=name, task=task, paper_id=pid,
                                      venue_edition=paper["venue_edition"], **score(expected, actual)))
    write_csv(output / "per_paper.csv", per_paper, list(per_paper[0]))
    # Point estimates by edition make variation visible; five papers/edition is not a held-out test.
    by_edition = []
    for name in sorted({r["configuration"] for r in predictions}):
        for edition in sorted({p["venue_edition"] for p in papers}):
            for task in ("NER", "RE"):
                subset = [r for r in per_paper if r["configuration"] == name and r["venue_edition"] == edition and r["task"] == task]
                counts = {k: sum(r[k] for r in subset) for k in ("tp","fp","fn","gold","predicted")}
                tp,fp,fn=counts["tp"],counts["fp"],counts["fn"]
                by_edition.append(dict(configuration=name,task=task,venue_edition=edition,papers=len(subset),
                    **counts,precision=tp/(tp+fp) if tp+fp else 0, recall=tp/(tp+fn) if tp+fn else 0,
                    f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0))
    write_csv(output / "by_edition.csv", by_edition, list(by_edition[0]))
    return totals
