"""Title+abstract annotation checks and stratified, paper-level RE scoring."""
from collections import Counter
import hashlib

RELATIONS = {"STUDIES_TASK": "Task", "USES_METHOD": "Method", "EVALUATED_ON": "Dataset"}


def validate_span(row, sample, texts):
    pid, field = row["paper_id"], row["field_name"]
    if field not in ("title", "abstract") or pid not in sample or (field, pid) not in texts:
        raise ValueError("Unknown paper/field or missing locked text")
    text = texts[field, pid]
    value = text["normalized_text"]
    expected = sample[pid]
    if (row["text_version_id"] != text["text_version_id"]
            or row["text_version_id"] != expected[field + "_text_version_id"]
            or row["normalized_text_sha256"] != text["normalized_text_sha256"]
            or row["normalized_text_sha256"] != expected[field + "_sha256"]
            or hashlib.sha256(value.encode("utf8")).hexdigest() != row["normalized_text_sha256"]):
        raise ValueError("Stale text version/hash")
    start, end = row["start_char"], row["end_char"]
    if (type(start) is not int or type(end) is not int or not 0 <= start < end <= len(value)
            or value[start:end] != row["evidence_text"]):
        raise ValueError("Invalid half-open Unicode evidence offsets")


def validate_annotations(rows, sample, texts, target_entities, annotator):
    """Model proposals remain proposals; this validator accepts declared human labels only."""
    by_id = {r["paper_id"]: r for r in sample}
    for row in rows:
        if (row.get("annotator") != annotator or row.get("source") != "human"
                or row.get("decision") not in ("accept", "reject", "uncertain")
                or not row.get("reason", "").strip()):
            raise ValueError("Invalid annotation identity/source/decision/reason")
        relation = row.get("relation_type")
        label = RELATIONS.get(relation)
        entity = row.get("entity_id")
        if label is None:
            raise ValueError("Unsupported relation")
        if entity in (None, ""):
            if not row.get("canonical_name", "").strip() or row.get("entity_type") != label:
                raise ValueError("Null entity needs canonical name and matching type")
        elif target_entities.get(entity) != label:
            raise ValueError("Unknown entity or relation/entity type mismatch")
        validate_span(row, by_id, texts)


def _ratios(tp, fp, fn):
    return dict(tp=tp, fp=fp, fn=fn,
                precision=tp / (tp + fp) if tp + fp else None,
                recall=tp / (tp + fn) if tp + fn else None,
                f1=2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None)


def evaluate(sample, gold, predictions, populations, *, target_entities, review_status):
    """Score unique (paper, relation, entity), including explicitly reviewed empty papers.

    Inputs must already pass span validation. Population counts describe only the
    eligible frame AFTER exposure exclusions, never the whole 1,750-paper corpus.
    """
    by_id = {r["paper_id"]: r for r in sample}
    if not by_id or len(by_id) != len(sample) or len({r["split"] for r in sample}) != 1:
        raise ValueError("Empty, duplicate or mixed-split evaluation sample")
    status = {r["paper_id"]: r for r in review_status}
    if set(status) != set(by_id) or len(status) != len(review_status):
        raise ValueError("Missing/duplicate review status, including zero-relation papers")
    for row in status.values():
        if (row.get("complete") is not True or set(row.get("fields", [])) != {"title", "abstract"}
                or set(row.get("confirmed_by", [])) != {"A", "B"} or row.get("source") != "human"):
            raise ValueError("Gold requires complete title+abstract human A/B confirmations")
    sizes = Counter((r["venue_edition"], r["v4_has_topic"]) for r in sample)
    for h, n in sizes.items():
        if type(populations.get(h)) is not int or populations[h] < n:
            raise ValueError("Missing/invalid eligible stratum population")
    # Omitting an eligible stratum would silently change the inferential population.
    if set(sizes) != set(populations):
        raise ValueError("Evaluation must include every eligible stratum")
    actual, predicted, unmapped = set(), set(), set()
    for rows, output, is_gold in ((gold, actual, True), (predictions, predicted, False)):
        for row in rows:
            pid, relation, entity = row["paper_id"], row["relation_type"], row.get("entity_id")
            if pid not in by_id or relation not in RELATIONS:
                raise ValueError("Unknown prediction/gold paper or relation")
            if is_gold:
                if row.get("decision") == "uncertain":
                    raise ValueError("Unresolved gold: score withheld until adjudication")
                if row.get("decision") not in ("accept", "reject"):
                    raise ValueError("Gold needs an explicit adjudicated decision")
                if row["decision"] == "reject":
                    continue
            if entity in (None, "") and is_gold:
                if not row.get("canonical_name") or row.get("entity_type") != RELATIONS[relation]:
                    raise ValueError("Unmapped gold needs a canonical name and type")
                unmapped.add((pid, relation, row["canonical_name"], row["entity_type"]))
            elif target_entities.get(entity) != RELATIONS[relation]:
                raise ValueError("Entity outside locked target dictionary or wrong type")
            else:
                output.add((pid, relation, entity))
    tp, fp, fn = actual & predicted, predicted - actual, actual - predicted

    def summary(ids, relation=None):
        def subset(keys):
            return {k for k in keys if k[0] in ids and (relation is None or k[1] == relation)}
        parts = [subset(keys) for keys in (tp, fp, fn)]
        weighted = [sum(populations[by_id[k[0]]["venue_edition"], by_id[k[0]]["v4_has_topic"]]
                        / sizes[by_id[k[0]]["venue_edition"], by_id[k[0]]["v4_has_topic"]]
                        for k in sorted(keys)) for keys in parts]
        return dict(papers=len(ids), raw=_ratios(*(len(keys) for keys in parts)),
                    weighted=_ratios(*weighted))

    report = summary(set(by_id))
    report.update(scope="eligible_frame_after_exclusions_only", split=sample[0]["split"],
                  unit="unique (paper_id, relation_type, entity_id); title+abstract",
                  by_relation={rel: summary(set(by_id), rel) for rel in RELATIONS},
                  by_edition={e: summary({pid for pid, r in by_id.items() if r["venue_edition"] == e})
                              for e in sorted({r["venue_edition"] for r in sample})},
                  strata=[dict(venue_edition=e, v4_has_topic=state, N_h=populations[e, state],
                               n_h=sizes[e, state], weight=populations[e, state] / sizes[e, state],
                               **summary({pid for pid, r in by_id.items()
                                          if (r["venue_edition"], r["v4_has_topic"]) == (e, state)}))
                          for e, state in sorted(sizes)],
                  out_of_dictionary=dict(relations=len(unmapped), papers=len({r[0] for r in unmapped})),
                  unresolved_relations=0,
                  limitations=["Balanced status strata: raw scores describe this sample only.",
                               "Weighted scores exclude exposed/history papers; not whole-corpus quality.",
                               "Per-edition samples are small. Confirmations are supplied attestations, not identity verification."])
    return report
