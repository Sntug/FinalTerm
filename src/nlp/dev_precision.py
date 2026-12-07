"""General precision filters for SLM mentions; no paper IDs or dev annotations."""
import re

from .evaluate_dev import ner_key, re_key


def precision_mentions(t1_mentions, t2_mentions, extractor):
    """Keep dictionary-supported spans, task names and visibly named new entities.

    This is a dev configuration, not a change to the frozen dictionary or gold.
    Lower-case new methods without an approved alias are deliberately left out.
    """
    task_endings = {re.findall(r"[a-z]+", e["name"].lower())[-1]
                    for e in extractor.entities.values() if e["label"] == "Task"}
    task_endings |= {"recovery", "rendering", "localization", "prediction", "alignment"}
    allowed, removed = [], []
    for row in t2_mentions.values():
        anchors = [m for m in t1_mentions.values()
                   if m["paper_id"] == row["paper_id"] and m["text_version_id"] == row["text_version_id"]
                   and m["entity_type"] == row["entity_type"]
                   and max(int(m["start_char"]), int(row["start_char"])) <
                       min(int(m["end_char"]), int(row["end_char"]))]
        surface = row["evidence_text"]
        words = re.findall(r"[a-z]+", surface.lower())
        named = bool(re.search(r"[a-z][A-Z]|[A-Z]{2,}|[A-Za-z]\d|\d[A-Za-z]", surface))
        named |= len(re.findall(r"\b[A-Z][a-z]+", surface)) >= 2
        task_name = row["entity_type"] == "Task" and words and words[-1] in task_endings
        if anchors or task_name or (row["entity_type"] in ("Method", "Dataset") and named):
            allowed.append(row)
        else:
            removed.append(dict(**row, filter_reason="no_dictionary_anchor_or_named_form"))
    # Apply the same longest-span principle as T1, separately for each entity type.
    selected = {}
    for row in sorted(allowed, key=lambda r: (-(int(r["end_char"])-int(r["start_char"])),
                                             r["paper_id"], int(r["start_char"]), r["entity_type"])):
        key = ner_key(row)
        if any(k[:2] == key[:2] and k[4] == key[4] and max(k[2],key[2]) < min(k[3],key[3])
               for k in selected):
            removed.append(dict(**row, filter_reason="nested_or_overlapping_shorter_span"))
        else:
            selected[key] = row
    return selected, removed


def veto_relations(extractor, papers, t1_relations, t1_mentions, t2_mentions):
    """SLM may resolve missing current-claim cues, but cannot override explicit rule vetoes."""
    strong = {"negated_or_mixed_claim", "hypothetical_or_question", "prior_work_or_baseline",
              "application_example", "training_or_mixed_roles", "mixed_clause_roles"}
    candidates = {p["paper_id"]: list(extractor.candidates(p["normalized_text"], "abstract",
                                                          p["normalized_text"])) for p in papers}
    texts = {p["paper_id"]: p["normalized_text"] for p in papers}
    kept, removed = dict(t1_relations), []
    for row in t2_mentions.values():
        if not row.get("entity_id") or not row.get("relation_type"):
            continue
        key = re_key(row)
        anchored = any(m["paper_id"] == row["paper_id"] and m["text_version_id"] == row["text_version_id"]
            and m["entity_id"] == row["entity_id"] and m["entity_type"] == row["entity_type"]
            and max(int(m["start_char"]), int(row["start_char"])) < min(int(m["end_char"]), int(row["end_char"]))
            for m in t1_mentions.values())
        if not anchored or key in t1_relations:
            continue
        reasons = {c.reason for c in candidates[row["paper_id"]] if c.entity_id == row["entity_id"]
                   and c.start <= int(row["start_char"]) < c.end and c.reason in strong}
        if row["entity_type"] == "Method":
            sentences = [texts[row["paper_id"]][c.start:c.end] for c in candidates[row["paper_id"]]
                         if c.entity_id == row["entity_id"] and c.start <= int(row["start_char"]) < c.end]
            cue = (r"\b(?:we|our|proposed)\b|\bthis (?:paper|work|study)\b|"
                   r"\b(?:employ\w*|adopt\w*|leverag\w*|utiliz\w*|apply|applies|applied|"
                   r"propos\w*|introduc\w*|present\w*|integrat\w*|incorporat\w*|build\w*|"
                   r"design\w*|formulat\w*|based on)\b")
            if not any(re.search(cue, s, re.I) for s in sentences):
                reasons.add("no_author_cue_for_slm_method")
        if reasons:
            removed.append(dict(**row, filter_reason="|".join(sorted(reasons))))
        else:
            kept[key] = row
    return kept, removed
