"""Isolated experimental NLP v4 pipeline (dictionary v4, title rules, clause-local vetoes).

Never touches frozen H7/H8 configs, official snapshots, or R5 bindings.
"""
import argparse
from collections import Counter
import csv
import io
import json
from pathlib import Path
import random
import re
import shutil
import tempfile

import spacy

from contract_v2.text import canonical_json, evidence_id, identifier, sha256
from src.collect.common import REPO_ROOT, json_bytes, publish, record_bytes, within
from src.collect.contract import contract
from src.collect.pilot import snapshot_payload
from . import dev_slm, h7_export, slm_shards as shards
from .dev_precision import precision_mentions
from .evaluate_dev import LABELS, RELATIONS, combine, load_dev, ner_key, predict, re_key, score
from .postprocess_v1 import normalize as base_normalize
from .rules import Candidate, Extractor, RULE_VERSION
from .v3_terms import imagenet_resolution, term_reason
from .validation import TABLES, TREND_PROJECT, field_binding, load_inputs, validate_nlp

CONFIG_PATH = "config/a_h7_v4_experimental.json"
RELEASE_CONFIG_PATH = "config/a_h7_v4_release.json"
REPAIRED_LOOPS_DIR = "outputs/trend/slm_runs/v4_repaired_loops"
VERSION = "h7-v4-release-1.0.0"

_CLAUSE_STARTERS = (
    r"while|whereas|although|though|however|but|we|our|(?:the\s+)?proposed|"
    r"this\s+(?:paper|work|study)|in\s+this|here|instead\s+of|rather\s+than|"
    r"unlike|compared\s+(?:to|with)|similar\s+to|in\s+contrast\s+to|as\s+opposed\s+to"
)
_CONTRAST_MARKERS = (
    r"unlike|whereas|while|although|though|however|but|instead\s+of|rather\s+than|"
    r"compared\s+(?:to|with)|similar\s+to|in\s+contrast\s+to|as\s+opposed\s+to"
)
_CLAUSE_SPLIT_RE = re.compile(
    rf"[;:]|--|—|,(?=\s*\b(?:{_CLAUSE_STARTERS})\b)|\b(?:{_CONTRAST_MARKERS})\b",
    re.I,
)
_PRE_NEG_RE = re.compile(
    r"\b(?:not|never|neither|nor|without|cannot|unable|no|avoid(?:s|ed|ing)?|"
    r"eliminat(?:e|es|ed|ing)|free\s+of|instead\s+of|rather\s+than)\b|n't\b",
    re.I,
)
_POST_NEG_RE = re.compile(
    r"^\s*(?:[-–]\s*(?:free|less)\b|"
    r"(?:\([^)]{0,30}\)\s*)?(?:is|are|was|were|be|been|being|can|could|does|do|did|will|would|should|may|might)?\s*"
    r"(?:not|never|no\s+longer|n't|cannot|unable|avoided|omitted|eliminated|removed|excluded|discarded|replaced)\b)",
    re.I,
)
_BASELINE_RE = re.compile(
    r"\b(?:previous|prior|earlier|existing|related\s+work|baselines?|surveys?|reviews?|"
    r"et\s+al|their|they|others|unlike|instead\s+of|rather\s+than|compared\s+(?:to|with)|"
    r"similar\s+to|in\s+contrast\s+to|as\s+opposed\s+to|conventional|traditional|vanilla)\b",
    re.I,
)
_DATASET_DIRECT_BASELINE_RE = re.compile(
    r"\b(?:unlike|instead\s+of|rather\s+than|similar\s+to|in\s+contrast\s+to|as\s+opposed\s+to|"
    r"related\s+work|surveys?|reviews?|et\s+al|their|they|others)\b|"
    r"\b(?:previous|prior|earlier|existing|traditional|vanilla)\s+(?:datasets?|benchmarks?)\b",
    re.I,
)
_TITLE_INSTRUMENT_RE = re.compile(
    r"\b(?:via|with|using|by|through|based\s+on|powered\s+by|built\s+on|guided\s+by|driven\s+by|leveraging|employing)\b",
    re.I,
)
_TITLE_BOUNDARY_PREP_RE = re.compile(
    r"\b(?:for|against|to|into|toward|towards|on|in|about|over|under)\b",
    re.I,
)
_TITLE_PREFIX_TARGET_RE = re.compile(
    r"\b(?:defend\w*|attack\w*|backdoor\w*|poison\w*|jailbreak\w*|unlearn\w*|watermark\w*|"
    r"copyright|privacy|trojan\w*|fingerprinting|membership\s+inference|extraction\s+attack\w*|"
    r"red[- ]?team\w*|disrupt\w*|vulnerab\w*|adversarial\s+(?:attack\w*|robustness)|"
    r"robustness\s+of|safety\s+of|protect\w*|guard\w*|"
    r"benchmark(?:ing)?(?:\s+[\w-]+){0,5}\s+(?:for|of|in|on)|"
    r"evaluat(?:e|ing|ion\s+of)|probing|measuring|empirical\s+study\s+of|"
    r"analy(?:z|s)(?:e|ing|is\s+of)|dissecting|demystifying|rethinking|revisiting|"
    r"towards\s+understanding|understanding\s+(?:[\w-]+\s+){0,3}(?:behavior|dynamics|limitations?|failures?|properties|mechanisms?|internals?|role|effects?)\s+(?:in|of)|understanding\s+of|"
    r"intriguing\s+properties\s+of|debiasing(?:\s+in)?|"
    r"hallucinations?\s+(?:mitigation\s+)?(?:in|of)|mitigating\s+(?:[\w-]+\s+){0,4}(?:in|of)|"
    r"assessment\s+of|diagnosing|inspecting|alternative\s+to)\b|"
    r"^\s*from\s+.*\bto\s+(?:the\s+)?$",
    re.I,
)
_TITLE_SUFFIX_TARGET_RE = re.compile(
    r"^\s*(?:extraction\s+attack\w*|attack\w*|vulnerabilit\w*|hallucinations?|biases?|"
    r"memorization|watermarking|unlearning|backdoors?|poisoning|benchmarks?|evaluation\s+benchmarks?)\b",
    re.I,
)
_NON_AUTHOR_CAPABILITY_CLAUSE_RE = re.compile(
    r"^\s*(?:which|that)\s+(?:reveals?|shows?|exhibits?|demonstrates?|has|offers?|provides?|achieves?)\b.*\b(?:capacity|capabilit\w*|abilit\w*|performance)\b",
    re.I,
)


def _is_locally_introduced_by_instrument(clause_prefix: str) -> bool:
    """Return True only when an instrumental preposition directly governs the mention without a later boundary preposition."""
    matches = list(_TITLE_INSTRUMENT_RE.finditer(clause_prefix))
    if not matches:
        return False
    tail = clause_prefix[matches[-1].end():]
    if _TITLE_BOUNDARY_PREP_RE.search(tail):
        return False
    return len(tail.split()) <= 8
_SLM_AUTHOR_CUE_RE = re.compile(
    r"\b(?:we|our|proposed)\b|\bthis\s+(?:paper|work|study)\b",
    re.I,
)
_MISSING_CUE_REASONS = frozenset({
    "no_current_method_claim",
    "no_current_task_claim",
    "no_current_evaluation_claim",
    "dataset_requires_evaluation_sentence",
})


class V4Extractor(Extractor):
    """Experimental v4 extractor with clause-local negation and comparison vetoes."""

    def unsupported_dataset_suffix(self, entity, suffix):
        if self.dictionary.get("version") in ("v3", "v4") and entity["id"] == "dataset:imagenet" and imagenet_resolution(suffix):
            return False
        return super().unsupported_dataset_suffix(entity, suffix)

    def meaning_error(self, mention, entity, paper_context=None):
        reason = super().meaning_error(mention, entity, paper_context)
        if reason is not None:
            return reason
        if self.dictionary.get("version") == "v4":
            if entity["label"] == "Dataset" and self.unsupported_dataset_suffix(
                entity, mention.doc.text[mention.end_char:mention.sent.end_char]
            ):
                return "unmapped_dataset_version_or_subset"
            return term_reason(mention, entity["id"], paper_context)
        return None

    def _local_clause(self, sent, mention):
        """Return (clause, clause_prefix, clause_suffix) keeping contrastive markers inside the following clause."""
        text = sent.text
        rel_start = max(0, mention.start_char - sent.start_char)
        rel_end = max(rel_start, mention.end_char - sent.start_char)
        splits = [0, len(text)]
        for match in _CLAUSE_SPLIT_RE.finditer(text):
            if match.end() <= rel_start or match.start() >= rel_end:
                splits.append(match.start())
                if match.group(0) in (";", ":", "--", "—") or match.group(0).startswith(","):
                    splits.append(match.end())
        left = max(s for s in splits if s <= rel_start)
        right = min(s for s in splits if s >= rel_end)
        return text[left:right], text[left:rel_start], text[rel_end:right]

    def decide(self, sent, mention, entity, field, paper_context=None):
        if field not in ("title", "abstract"):
            return None, "unsupported_section"
        low = sent.text.lower()
        tokens = {t.lower_ for t in sent}
        reason = self.meaning_error(mention, entity, paper_context)
        if reason:
            return None, reason

        clause, clause_prefix, clause_suffix = self._local_clause(sent, mention)
        clause_low = clause.lower()

        if _PRE_NEG_RE.search(clause_prefix) or _POST_NEG_RE.search(clause_suffix):
            return None, "negated_or_mixed_claim"
        if tokens & {"may", "might", "could", "would", "will", "plan", "future", "potential", "whether"} or "?" in low:
            return None, "hypothetical_or_question"
        if entity["label"] == "Dataset":
            compared_dataset = re.search(
                r"\bcompared\s+(?:to|with)\s+(?:the\s+)?$",
                clause_prefix,
                re.I,
            )
            if _DATASET_DIRECT_BASELINE_RE.search(clause_low) or compared_dataset:
                return None, "prior_work_or_baseline"
        elif _BASELINE_RE.search(clause_low) or (field == "title" and re.search(r"\bbeyond\b", clause_prefix, re.I)):
            return None, "prior_work_or_baseline"
        if entity["label"] != "Method" and re.search(r"\b(?:pre[- ]?train\w*|training|train|trained|fine[- ]?tun\w*)\b", clause_low):
            return None, "training_or_mixed_roles"
        if re.search(r"\b(?:for example|such as|e\.g\.|applications? (?:include|including|in|like)|can be (?:used|applied))\b", clause_low):
            return None, "application_example"

        if entity["label"] == "Task" and _NON_AUTHOR_CAPABILITY_CLAUSE_RE.search(clause_low) and not _SLM_AUTHOR_CUE_RE.search(clause_low):
            return None, "non_author_capability_clause"

        if field == "title":
            if entity["label"] == "Method":
                if not _is_locally_introduced_by_instrument(clause_prefix) and (
                    _TITLE_PREFIX_TARGET_RE.search(clause_prefix) or _TITLE_SUFFIX_TARGET_RE.search(clause_suffix)
                ):
                    return None, "title_method_as_target_or_subject"
                return "b5-method-title", None
            if entity["label"] == "Task":
                return "a4-task-title", None
            return None, "dataset_requires_evaluation_sentence"

        if self.dictionary.get("version") in ("v3", "v4"):
            prefix = sent.doc.text[sent.start_char:mention.start_char].lower()
            if entity["id"] == "method:adapter" and re.search(r"\bwe (?:insert|attach|integrate|incorporate) (?:[\w-]+ ){0,4}$", prefix):
                return "v3-method-adapter-insertion", None
            if entity["id"] == "task:optical-flow-estimation" and re.search(r"\bwe (?:estimate|predict|calculate) (?:[\w-]+ ){0,3}$", prefix):
                return "v3-task-flow-estimation", None

        local = sent.as_doc()
        cues = [(self.nlp.vocab.strings[mid], s + sent.start, e + sent.start) for mid, s, e in self.context(local)]
        if entity["label"] == "Method":
            if any(kind == "use" and 0 <= mention.start - end <= 12 for kind, _, end in cues):
                return "b5-method-use", None
            after = [t.lower_ for t in sent.doc[mention.end:mention.end + 2]]
            if after[:1] == ["based"] or (after[:1] == ["-"] and after[1:2] in (["based"], ["driven"], ["guided"])):
                if tokens & {"we", "our"}:
                    return "b5-method-based", None
            return None, "no_current_method_claim"

        if entity["label"] == "Task":
            if any(kind == "task" and 0 <= mention.start - end <= 18 for kind, _, end in cues):
                return "a4-task-current", None
            return None, "no_current_task_claim"

        if ";" in low or re.search(r"\b(?:but|whereas)\b", low):
            return None, "mixed_clause_roles"
        suffix = sent.doc.text[mention.end_char:sent.end_char]
        if self.unsupported_dataset_suffix(entity, suffix):
            return None, "unmapped_dataset_version_or_subset"
        prepositions = {"on", "using", "over", "across"}
        result_words = {"show", "shows", "demonstrate", "demonstrates", "reveal", "reveals", "confirm", "confirms", "validate", "validates"}
        for kind, start, end in cues:
            gap = sent.doc[end:mention.start]
            if kind == "eval" and 0 <= mention.start - end <= 18 and ({t.lower_ for t in gap} & prepositions):
                if any(t.lower_ in {"collect", "download", "describe", "introduce", "release", "mention", "discuss", "use"} for t in gap):
                    continue
                prep = next(i for i, t in enumerate(gap) if t.lower_ in prepositions)
                obj = gap[:prep]
                if sent.doc[start].lower_ == "we" and len(obj) and not any(t.lower_ in {"our", "proposed", "this"} for t in obj):
                    continue
                return "a4-dataset-evaluate", None
            if kind == "experiments" and 0 <= mention.start - start <= 18 and tokens & result_words:
                if {t.lower_ for t in sent.doc[start:mention.start]} & prepositions:
                    return "a4-dataset-experiments", None
            if kind == "result" and abs(mention.start - end) <= 22:
                before = sent.doc[max(sent.start, mention.start - 3):mention.start]
                if any(t.lower_ == "on" for t in before):
                    return "a4-dataset-evaluate", None
        return None, "no_current_evaluation_claim"


def load_v4_config(root, cfg_path=CONFIG_PATH):
    cfg = json.loads((Path(root) / cfg_path).read_text("utf-8"))
    if cfg_path == CONFIG_PATH and (cfg.get("status") != "experimental" or cfg.get("replaces_official_snapshot") is not False):
        raise ValueError("Invalid experimental v4 config")
    if cfg_path == RELEASE_CONFIG_PATH and (cfg.get("status") != "release" or cfg.get("replaces_official_snapshot") is not False):
        raise ValueError("Invalid release v4 config")
    return cfg


def build_alias_lookup(extractor):
    lookup = {}
    for entity in extractor.entities.values():
        for term in [entity["name"], *entity["aliases"]]:
            lookup.setdefault((entity["label"], term.casefold()), []).append(entity)
    return lookup


def v4_normalize(rows, papers, extractor):
    """Run postprocess_v1 normalization plus exact-alias ID repair for unmapped v4 entities."""
    normalized = base_normalize(rows, papers, extractor, technical=False)
    texts = {p["paper_id"]: p["normalized_text"] for p in papers}
    lookup = build_alias_lookup(extractor)
    for row in normalized.values():
        if row["entity_id"]:
            continue
        candidates = lookup.get((row["entity_type"], row["evidence_text"].casefold()), [])
        if len(candidates) != 1:
            continue
        entity = candidates[0]
        text = texts[row["paper_id"]]
        doc = extractor.nlp(text)
        span = doc.char_span(int(row["start_char"]), int(row["end_char"]))
        if span is not None and not extractor.meaning_error(span, entity, text):
            row["entity_id"] = entity["id"]
    return normalized


def v4_veto_relations(extractor, papers, t1_relations, t1_mentions, t2_mentions):
    """Apply strict author cues and V4Extractor clause vetoes to SLM-proposed relations."""
    strong = {
        "negated_or_mixed_claim",
        "hypothetical_or_question",
        "prior_work_or_baseline",
        "application_example",
        "training_or_mixed_roles",
        "mixed_clause_roles",
        "non_author_capability_clause",
    }
    candidates = {
        p["paper_id"]: list(extractor.candidates(p["normalized_text"], "abstract", p["normalized_text"]))
        for p in papers
    }
    texts = {p["paper_id"]: p["normalized_text"] for p in papers}
    kept, removed = dict(t1_relations), []
    for row in t2_mentions.values():
        if not row.get("entity_id") or not row.get("relation_type"):
            continue
        key = re_key(row)
        anchored = any(
            m["paper_id"] == row["paper_id"]
            and m["text_version_id"] == row["text_version_id"]
            and m["entity_id"] == row["entity_id"]
            and m["entity_type"] == row["entity_type"]
            and max(int(m["start_char"]), int(row["start_char"])) < min(int(m["end_char"]), int(row["end_char"]))
            for m in t1_mentions.values()
        )
        if not anchored or key in t1_relations:
            continue
        reasons = {
            c.reason
            for c in candidates[row["paper_id"]]
            if c.entity_id == row["entity_id"]
            and c.start <= int(row["start_char"]) < c.end
            and c.reason in strong
        }
        if row["entity_type"] == "Method":
            sentences = [
                texts[row["paper_id"]][c.start:c.end]
                for c in candidates[row["paper_id"]]
                if c.entity_id == row["entity_id"] and c.start <= int(row["start_char"]) < c.end
            ]
            if not any(_SLM_AUTHOR_CUE_RE.search(s) for s in sentences):
                reasons.add("no_author_cue_for_slm_method")
            start = int(row["start_char"])
            pre_ctx_long = texts[row["paper_id"]][max(0, start - 80):start]
            if re.search(
                r"\b(?:outperform\w*|surpass\w*)(?:\s+(?:the|all|existing|prior|previous|recent|current|state-of-the-art|sota|visual|encoders?|methods?|models?|baselines?)){0,6}\s*$",
                pre_ctx_long,
                re.I,
            ):
                reasons.add("comparison_only_mention")
            if row["entity_id"] == "method:3d-gaussian-splatting" and row["evidence_text"].casefold() in ("3d gaussians", "3d gaussian"):
                pre_ctx = texts[row["paper_id"]][max(0, start - 35):start]
                if re.search(r"\b(?:for\s+generating|generat(?:e|ing)|representation\s+of|fittings?\s+of|predict(?:ing)?|reconstruct(?:ing)?)\s+$", pre_ctx, re.I):
                    reasons.add("output_representation_not_method")
        if reasons:
            removed.append(dict(**row, filter_reason="|".join(sorted(reasons))))
        else:
            kept[key] = row
    return kept, removed


def v4_predict_round1(t1, t2, papers, extractor):
    """Apply experimental v4 normalization, precision filter, and clause-local relation vetoes."""
    t1_ner, t1_re = t1
    normalized = v4_normalize(t2, papers, extractor)
    base = v4_normalize(t1_ner, papers, extractor)
    filtered, removed = precision_mentions(base, normalized, extractor)
    mentions, _ = combine((base, t1_re), (filtered, {}))
    relations, vetoed = v4_veto_relations(extractor, papers, t1_re, t1_ner, normalized)
    texts = {p["paper_id"]: p["normalized_text"] for p in papers}
    for key, row in list(relations.items()):
        text = texts[row["paper_id"]]
        start = int(row["start_char"])
        if re.search(r"(?:similar to|compared (?:with|to)|unlike|in contrast to)\s*$", text[max(0, start - 60):start], re.I):
            vetoed.append(dict(**row, filter_reason="comparison_only_mention"))
            del relations[key]
    return mentions, relations, dict(removed=removed, vetoed=vetoed)


def is_degeneration_loop(proposals, max_items=60):
    """Return True when Qwen3 output hit the schema item cap (truncated/repeating loop)."""
    return len(proposals.get("entities", [])) >= max_items


def dedupe_proposals(proposals):
    """Collapse exact duplicate entity dicts while preserving order."""
    seen, unique = set(), []
    for item in proposals.get("entities", []):
        key = (
            item.get("text", ""),
            item.get("type", ""),
            item.get("entity_id", ""),
            tuple(sorted(set(item.get("active", [])))),
        )
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return {"entities": unique}


def flexible_occurrences(text, surface):
    """Exact match first; fallback to case-insensitive and dash-normalized word-boundary match."""
    hits = dev_slm.occurrences(text, surface)
    if hits:
        return hits
    s = surface.strip()
    if not s or len(s) > 240:
        return []
    pat = re.escape(re.sub(r"[‐‑–—-]", "-", s)).replace(r"\-", r"[‐‑–—-]")
    return list(re.finditer(r"(?<!\w)" + pat + r"(?!\w)", text, re.I))


def v4_parse_predictions(paper, proposals, extractor):
    """Validate SLM predictions with dash/case fallback, author-guarded +/-1 sentence recovery, and smart duplicate merge."""
    proposals = dedupe_proposals(proposals)
    mentions, relations, rejected = {}, {}, []
    text = paper["normalized_text"]
    doc = extractor.nlp(text)
    url_spans = [m.span() for m in re.finditer(r"https?://\S+", text)]
    sentences = list(doc.sents)
    rel_map = dict(zip(LABELS, RELATIONS))
    for item in proposals["entities"]:
        hits = flexible_occurrences(text, item["text"])
        if not hits:
            rejected.append(dict(text=item["text"], reason="unsupported_surface"))
            continue
        sent_has_hit = set()
        for hit in hits:
            st = hit.start()
            for idx, sent in enumerate(sentences, 1):
                if sent.start_char <= st < sent.end_char:
                    sent_has_hit.add(idx)
                    break
        valid_active = set()
        for n in item["active"]:
            if n in sent_has_hit:
                valid_active.add(n)
            elif 1 <= n <= len(sentences):
                neighbors = [k for k in (n - 1, n + 1) if k in sent_has_hit]
                if len(neighbors) == 1 and _SLM_AUTHOR_CUE_RE.search(sentences[neighbors[0] - 1].text):
                    valid_active.add(neighbors[0])
                else:
                    rejected.append(dict(text=item["text"], reason="unsupported_active_sentence", sentence=n))
            else:
                rejected.append(dict(text=item["text"], reason="unsupported_active_sentence", sentence=n))
        entity_id = item["entity_id"]
        entity = extractor.entities.get(entity_id)
        id_reason = ""
        if entity_id and (entity is None or entity["label"] != item["type"]):
            id_reason, entity_id = "unknown_id_or_type_mismatch", ""
        elif entity_id and item["type"] == "Method" and not dev_slm.method_alias(item["text"], entity):
            id_reason, entity_id = "method_surface_not_approved_alias", ""
        for hit in hits:
            start, end = hit.span()
            if any(start < b and a < end for a, b in url_spans):
                rejected.append(dict(text=item["text"], reason="url"))
                continue
            mapped_id = entity_id
            span = doc.char_span(start, end, alignment_mode="strict")
            reason = id_reason
            if mapped_id:
                reason = "unaligned_token_span" if span is None else extractor.meaning_error(span, entity, text)
                if reason:
                    mapped_id = ""
            row = dict(
                paper_id=paper["paper_id"],
                text_version_id=paper["text_version_id"],
                normalized_text_sha256=paper["normalized_text_sha256"],
                start_char=start,
                end_char=end,
                evidence_text=text[start:end],
                entity_type=item["type"],
                entity_id=mapped_id,
                relation_type=rel_map[item["type"]]
                if any(n in valid_active and sent.start_char <= start < sent.end_char
                       for n, sent in enumerate(sentences, 1)) else "",
                proposed_entity_id=item["entity_id"],
                id_rejection=reason or "",
                rule_id="slm-dev-entity-role",
            )
            if reason:
                rejected.append(dict(text=item["text"], start_char=start, reason=reason))
            key = ner_key(row)
            if key in mentions:
                previous = mentions[key]
                if previous["entity_id"] and row["entity_id"] and previous["entity_id"] != row["entity_id"]:
                    rejected.append(dict(text=item["text"], start_char=start, reason="conflicting_duplicate_abstained"))
                    previous["entity_id"] = ""
                    previous["relation_type"] = ""
                    previous["duplicate_conflict"] = True
                elif not previous.get("duplicate_conflict"):
                    if not previous["entity_id"] and row["entity_id"]:
                        previous["entity_id"] = row["entity_id"]
                        previous["proposed_entity_id"] = row["proposed_entity_id"]
                        previous["id_rejection"] = ""
                    if not previous["relation_type"] and row["relation_type"]:
                        previous["relation_type"] = row["relation_type"]
                continue
            mentions[key] = row
    for row in mentions.values():
        if row["entity_id"] and row["relation_type"]:
            relations.setdefault(re_key(row), row)
    return mentions, relations, rejected


def _load_repaired_sidecar(repaired_dir, paper, spec):
    """Load and validate an isolated repaired-loop sidecar response if present."""
    if not repaired_dir:
        return None
    path = Path(repaired_dir) / shards.entry_name(paper["paper_id"])
    if not path.is_file():
        return None
    try:
        sidecar = json.loads(path.read_text("utf-8"))
        if (sidecar.get("paper_id") != paper["paper_id"]
                or sidecar.get("text_version_id") != paper["text_version_id"]
                or sidecar.get("normalized_text_sha256") != paper["normalized_text_sha256"]
                or sidecar.get("model_digest") != spec["model_digest"]
                or sidecar.get("done_reason") == "length"):
            return None
        props = shards.client.parse_json(sidecar, spec["schema"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if is_degeneration_loop(props):
        return None
    return sidecar


def _complete_v4_bundle(root, folder):
    """Validate SLM inference protocol and complete 1,750-paper bundle without blocking on rules.py."""
    spec = shards.read(root / shards.SPEC)
    if spec["status"] != "frozen" or spec["think"] is not False:
        raise ValueError("Inference protocol is not frozen")
    if dev_slm.hash_bytes((spec["system"] + "\n" + spec["prefix"]).encode()) != spec["prompt_sha256"]:
        raise ValueError("Frozen prompt mismatch")
    if spacy.__version__ != spec["runtime"]["spacy"]:
        raise ValueError("Install the pinned spaCy version before inference")
    protocol_hash = dev_slm.hash_bytes((root / shards.SPEC).read_bytes())

    papers = shards.inventory(root, "all")
    header = shards.read(folder / "bundle.json")
    if (header.get("version") != "slm-bundle-v1" or header.get("scope") != "all"
            or header.get("protocol_sha256") != protocol_hash
            or header.get("inputs") != shards.bindings(papers)):
        raise ValueError("v4 requires a complete merged all-paper bundle")
    parts = header.get("merged_shards", [])
    if (not parts or any(not isinstance(p, list) or len(p) != 2
                         or any(type(v) is not int for v in p) for p in parts)):
        raise ValueError("Missing merged shard inventory")
    count = parts[0][1]
    if count < 1 or sorted(parts) != [[i, count] for i in range(count)]:
        raise ValueError("Incomplete or duplicate merged shards")
    expected = {shards.entry_name(p["paper_id"]) for p in papers}
    if {p.name for p in (folder / "papers").glob("*.json")} != expected:
        raise ValueError("Missing or extra paper receipts")
    rows, keys = {}, set()
    for paper in papers:
        row = shards.read(folder / "papers" / shards.entry_name(paper["paper_id"]))
        shards.validate_entry(folder, row, spec, protocol_hash, paper)
        if row["status"] != "ok":
            raise ValueError("Unresolved failed paper: " + paper["paper_id"])
        rows[paper["paper_id"]] = row
        keys.update(a["cache_key"] + ".json" for a in row["attempts"])
    if {p.name for p in (folder / "cache").glob("*.json")} != keys:
        raise ValueError("Missing or extra response cache files")
    return spec, protocol_hash, papers, rows


def repair_loops_v4(root, bundle_dir, out_dir=None, repeat_penalty=1.15):
    """Re-run only maxItems=60 looping papers via local Ollama with repeat_penalty into an isolated sidecar."""
    root = Path(root).resolve()
    bundle_dir = Path(bundle_dir).resolve()
    out_path = (root / REPAIRED_LOOPS_DIR) if out_dir is None else Path(out_dir).resolve()
    spec, protocol_hash, papers, receipts = _complete_v4_bundle(root, bundle_dir)
    config = dict(shards.client.load_config(root / "config/trend_slm.json"))
    if config["host"] not in ("http://localhost:11434", "http://127.0.0.1:11434"):
        raise ValueError("Local Ollama required")
    config.update(model=spec["model"], model_digests={spec["model"]: spec["model_digest"]})

    flagged, repaired, cached, still_looping, details = 0, 0, 0, [], []
    digest_checked = False
    penalties = list(dict.fromkeys((float(repeat_penalty), 1.25)))

    for paper in papers:
        row = receipts[paper["paper_id"]]
        rec = shards.validate_entry(bundle_dir, row, spec, protocol_hash, paper)
        props = shards.client.parse_json(rec, spec["schema"])
        if not is_degeneration_loop(props):
            continue
        flagged += 1
        existing = _load_repaired_sidecar(out_path, paper, spec)
        if existing is not None:
            cached += 1
            details.append(dict(paper_id=paper["paper_id"], status="cached",
                                entities=len(json.loads(existing["response"])["entities"])))
            continue
        if not digest_checked:
            found = shards.client.live_digest(config, spec["model"])
            if found != spec["model_digest"]:
                raise RuntimeError(f"{spec['model']} digest {found[:12]} differs from {spec['model_digest'][:12]}")
            digest_checked = True
        saved_sidecar = None
        for rp in penalties:
            options = {
                "temperature": 0,
                "seed": spec["options"]["seed"],
                "num_ctx": spec["retry_policy"]["num_ctx"],
                "num_predict": spec["retry_policy"]["num_predict"],
                "repeat_penalty": rp,
            }
            body = {
                "model": spec["model"],
                "prompt": row["prompt"],
                "system": spec["system"],
                "format": spec["schema"],
                "stream": False,
                "think": False,
                "truncate": False,
                "shift": False,
                "options": options,
            }
            reply = shards.client.post_generate(config, body)
            cand = {
                "paper_id": paper["paper_id"],
                "text_version_id": paper["text_version_id"],
                "normalized_text_sha256": paper["normalized_text_sha256"],
                "model": spec["model"],
                "model_digest": spec["model_digest"],
                "repeat_penalty": rp,
                "original_entity_count": len(props.get("entities", [])),
                "response": reply["response"],
                "done_reason": reply.get("done_reason"),
                "metrics": {name: reply.get(name, 0) for name in shards.client.METRICS},
            }
            if cand["done_reason"] == "length":
                continue
            try:
                parsed = shards.client.parse_json(cand, spec["schema"])
            except ValueError:
                continue
            if is_degeneration_loop(parsed):
                continue
            cand["repaired_entity_count"] = len(parsed.get("entities", []))
            shards.client.write_json(out_path / shards.entry_name(paper["paper_id"]), cand)
            saved_sidecar = cand
            break
        if saved_sidecar is not None:
            repaired += 1
            details.append(dict(paper_id=paper["paper_id"], status="repaired",
                                repeat_penalty=saved_sidecar["repeat_penalty"],
                                entities=saved_sidecar["repaired_entity_count"]))
        else:
            still_looping.append(paper["paper_id"])
            details.append(dict(paper_id=paper["paper_id"], status="still_looping"))
    return dict(flagged=flagged, repaired=repaired, cached=cached,
                still_looping=len(still_looping), still_looping_ids=still_looping,
                out_dir=str(out_path), papers=details)


def replay_v4(papers, extractor, responses, schema, title_by_id):
    """Replay abstract rules + cached SLM + title rules for all papers without SLM calls."""
    mentions, relations, audit = {}, {}, []
    rel_map = dict(zip(LABELS, RELATIONS))
    for paper in papers:
        record = responses(paper)
        proposals = shards.client.parse_json(record, schema)
        t2, _, rejected = v4_parse_predictions(paper, proposals, extractor)
        nn, rr, log = v4_predict_round1(predict(extractor, [paper]), t2, [paper], extractor)
        mentions.update(nn)
        relations.update(rr)
        title = title_by_id.get(paper["paper_id"])
        if title is not None:
            context = title["normalized_text"] + "\n" + paper["normalized_text"]
            for cand in extractor.candidates(title["normalized_text"], "title", context):
                if cand.reason:
                    continue
                entity = extractor.entities[cand.entity_id]
                row = dict(
                    paper_id=paper["paper_id"],
                    text_version_id=title["text_version_id"],
                    normalized_text_sha256=title["normalized_text_sha256"],
                    entity_type=entity["label"],
                    entity_id=entity["id"],
                    relation_type=rel_map[entity["label"]],
                    start_char=cand.start,
                    end_char=cand.end,
                    evidence_text=title["normalized_text"][cand.start:cand.end],
                    rule_id=cand.rule_id,
                )
                relations.setdefault(re_key(row), row)
        for stage, items in (("slm_validation", rejected), ("ner_precision", log["removed"]), ("re_veto", log["vetoed"])):
            audit.extend(dict(paper_id=paper["paper_id"], stage=stage, detail=item) for item in items)
    return mentions, relations, audit


def title_bindings_for(original, papers):
    by_id = {p["paper_id"]: p for p in original["papers.jsonl"]}
    texts = {t["text_version_id"]: t for t in original["text_versions.jsonl"]}
    sources = {s["source_record_id"]: s for s in original["source_records.jsonl"]}
    provenance = {(r["paper_id"], r["field_name"]): r for r in original["field_provenance.csv"]}
    return {
        p["paper_id"]: field_binding(by_id[p["paper_id"]], "title", texts, sources, provenance)
        for p in papers
        if by_id[p["paper_id"]].get("title_text_version_id")
    }


def _build_v4_artifacts(root, bundle_dir, output_rel, cfg_path):
    """Replay bundle + v4 rules and build validated NLP tables + metadata."""
    root = Path(root).resolve()
    bundle_dir = Path(bundle_dir).resolve()
    cfg = load_v4_config(root, cfg_path)
    out = within(root, output_rel)
    spec, protocol_hash, papers, receipts = _complete_v4_bundle(root, bundle_dir)
    graph = shards.read(root / "config/trend_graph.json")
    paths = [e["h5_dir"] + "/snapshot_manifest.json" for e in graph["editions"]]
    inputs, original = load_inputs(root, paths)
    dict_path = cfg["dictionary_path"]
    extractor = V4Extractor(shards.read(root / dict_path), "blank")
    title_by_id = title_bindings_for(original, papers)

    repaired_dir = root / REPAIRED_LOOPS_DIR
    repaired_loop_papers = set()

    def response(paper):
        sidecar = _load_repaired_sidecar(repaired_dir, paper, spec)
        if sidecar is not None:
            repaired_loop_papers.add(paper["paper_id"])
            return sidecar
        return shards.validate_entry(bundle_dir, receipts[paper["paper_id"]], spec, protocol_hash, paper)

    mentions, relations, audit = replay_v4(papers, extractor, response, spec["schema"], title_by_id)

    by_id = {p["paper_id"]: p for p in original["papers.jsonl"]}
    texts = {t["text_version_id"]: t for t in original["text_versions.jsonl"]}
    sources = {s["source_record_id"]: s for s in original["source_records.jsonl"]}
    provenance = {(r["paper_id"], r["field_name"]): r for r in original["field_provenance.csv"]}
    selected = {}
    for paper in papers:
        pid = paper["paper_id"]
        abs_text = field_binding(by_id[pid], "abstract", texts, sources, provenance)
        selected[abs_text["text_version_id"]] = abs_text
        if pid in title_by_id:
            t_text = title_by_id[pid]
            selected[t_text["text_version_id"]] = t_text

    nodes, edges, evidence, reviews = {}, {}, {}, {}
    rel_map = dict(zip(LABELS, RELATIONS))
    is_release = cfg.get("status") == "release"
    slm_rule_suffix = "-release-v4" if is_release else "-experimental-v4"

    def make_ev(row, rule_id):
        paper = by_id[row["paper_id"]]
        text = selected[row["text_version_id"]]
        a, b = int(row["start_char"]), int(row["end_char"])
        if text["normalized_text"][a:b] != row["evidence_text"]:
            raise ValueError("Span mismatch for " + row["paper_id"])
        source = sources[text["source_record_id"]]
        ev = dict(
            evidence_kind="nlp",
            paper_id=paper["paper_id"],
            source_record_id=source["source_record_id"],
            source_url=source["url"],
            field_path=text["field_path"],
            evidence_text=row["evidence_text"],
            start_char=a,
            end_char=b,
            rule_id=rule_id,
            rule_version=RULE_VERSION,
            captured_at=text["captured_at"],
            supporting_evidence_ids=[],
            owner=paper["owner"],
            text_version_id=text["text_version_id"],
            normalized_text_sha256=text["normalized_text_sha256"],
            normalization_version=text["normalization_version"],
        )
        ev["evidence_id"] = evidence_id(ev)
        evidence[ev["evidence_id"]] = ev
        return paper, source, ev

    for key, row in sorted(relations.items()):
        entity = extractor.entities.get(row["entity_id"])
        if key != re_key(row) or not entity or rel_map[entity["label"]] != row["relation_type"]:
            raise ValueError("Invalid accepted relation")
        rule = row.get("rule_id") or ""
        if rule.startswith("slm-"):
            rule = "slm-" + entity["label"].lower() + slm_rule_suffix
        paper, source, ev = make_ev(row, rule)
        eid = identifier("edge", *key)
        edges[eid] = dict(
            edge_id=eid,
            src=key[0],
            dst=key[2],
            type=key[1],
            weight=1,
            derivation="nlp",
            validation_status="accepted",
            evidence_ids=[ev["evidence_id"]],
            paper_ids=[key[0]],
            owner=paper["owner"],
            source_origin=[source["source"]],
            project_id=TREND_PROJECT,
        )
        node = nodes.setdefault(
            entity["id"],
            dict(
                id=entity["id"],
                label=entity["label"],
                name=entity["name"],
                owner=paper["owner"],
                source_origin=[],
                source_record_ids=[],
                validation_status="accepted",
                project_id=TREND_PROJECT,
                properties_json={k: entity[k] for k in contract()["node_properties"][entity["label"]] if k in entity},
            ),
        )
        node["source_origin"] = sorted(set(node["source_origin"] + [source["source"]]))
        node["source_record_ids"] = sorted(set(node["source_record_ids"] + [source["source_record_id"]]))
        node["owner"] = "|".join(sorted(set(node["owner"].split("|") + [paper["owner"]])))

    for key, row in sorted(mentions.items()):
        if key != ner_key(row) or row.get("entity_id"):
            continue
        paper, _, ev = make_ev(row, "slm-" + row["entity_type"].lower() + "-unmapped-ner")
        rid = identifier("review", "h7-unmapped", *map(str, key))
        reviews[rid] = dict(
            review_id=rid,
            paper_id=paper["paper_id"],
            entity_type=row["entity_type"],
            entity_id=None,
            field_name="abstract",
            reason="unmapped_entity: " + row["evidence_text"],
            candidate_ids=[],
            evidence_ids=[ev["evidence_id"]],
            review_status="open",
            assigned_to=paper["owner"],
            resolution_decision_id=None,
        )

    data = dict(zip(TABLES, [sorted(v.values(), key=canonical_json) for v in (nodes, edges, evidence, reviews)]))
    validate_nlp(data, original, TREND_PROJECT)
    editions = {p["paper_id"]: p["venue_edition"] for p in papers}
    papers_with_edges = {e["src"] for e in data["edges.csv"]}
    matched_by_edition = dict(Counter(editions[pid] for pid in papers_with_edges))
    summary = dict(
        status=cfg["status"],
        replaces_official_snapshot=False,
        configuration=cfg["configuration"],
        abstract_only=False,
        papers=len(papers),
        matched_papers=len(papers_with_edges),
        unmatched_papers=len(papers) - len(papers_with_edges),
        matched_by_edition=matched_by_edition,
        nodes=len(data["nodes.csv"]),
        edges=len(data["edges.csv"]),
        ner_mentions=len(mentions),
        unresolved_mentions=len(data["needs_review.csv"]),
        counts_by_label=dict(Counter(n["label"] for n in data["nodes.csv"])),
        counts_by_type=dict(Counter(e["type"] for e in data["edges.csv"])),
        counts_by_rule=dict(Counter(ev["rule_id"] for ev in data["evidence.jsonl"] if any(ev["evidence_id"] in e["evidence_ids"] for e in data["edges.csv"]))),
        papers_by_edition=dict(Counter(p["venue_edition"] for p in papers)),
        edges_by_edition=dict(Counter(editions[e["src"]] for e in data["edges.csv"])),
        dictionary_sha256=sha256((root / dict_path).read_bytes().replace(b"\r\n", b"\n")),
        config_sha256=sha256((root / cfg_path).read_bytes().replace(b"\r\n", b"\n")),
        repaired_loop_papers=len(repaired_loop_papers),
    )
    return dict(
        cfg=cfg, out=out, spec=spec, protocol_hash=protocol_hash, papers=papers, receipts=receipts,
        paths=paths, inputs=inputs, original=original, extractor=extractor, mentions=mentions,
        relations=relations, audit=audit, data=data, summary=summary,
    )


def export_v4(root, bundle_dir, output_rel):
    """Export experimental v4 NLP artifacts strictly into output_rel without touching official H7/H8."""
    if Path(output_rel).is_absolute() or str(output_rel).startswith("data/processed/"):
        raise ValueError("Experimental export must not overwrite official data/processed paths")
    res = _build_v4_artifacts(root, bundle_dir, output_rel, CONFIG_PATH)
    out, data, summary = res["out"], res["data"], res["summary"]
    contents = {}
    for name in TABLES:
        contents[out / name] = record_bytes(name, contract()["files"][name]["fields"], data[name])
    contents[out / "postprocess_audit.jsonl"] = record_bytes("postprocess_audit.jsonl", [], sorted(res["audit"], key=canonical_json))
    contents[out / "summary.json"] = json_bytes(summary)
    publish(contents)
    return summary


def export_h7_v4(root, bundle_dir, output_rel="data/processed/mxh_cv_trend_v4/nlp", cfg_path=RELEASE_CONFIG_PATH):
    """Export contract-valid v4 H7 snapshot + manifest without touching v3 data/processed/mxh_cv_trend."""
    root = Path(root).resolve()
    bundle_dir = Path(bundle_dir).resolve()
    rel = Path(output_rel).as_posix().rstrip("/")
    if Path(output_rel).is_absolute() or rel == "data/processed/mxh_cv_trend/nlp" or rel.startswith("data/processed/mxh_cv_trend/"):
        raise ValueError("Refusing to overwrite locked v3 snapshot directory")
    res = _build_v4_artifacts(root, bundle_dir, rel, cfg_path)
    out, data, summary = res["out"], res["data"], res["summary"]
    papers, receipts, inputs = res["papers"], res["receipts"], res["inputs"]
    extractor, spec, protocol_hash, cfg = res["extractor"], res["spec"], res["protocol_hash"], res["cfg"]

    provenance = []
    for paper in papers:
        row = receipts[paper["paper_id"]]
        provenance.append({
            **shards.bindings([paper])[0],
            **{k: row[k] for k in ("machine", "attempts", "request_sha256", "protocol_sha256", "source_commit", "recorded_at")},
            "receipt_sha256": sha256((bundle_dir / "papers" / shards.entry_name(paper["paper_id"])).read_bytes()),
        })
    extra = {
        "ner_predictions.jsonl": sorted(res["mentions"].values(), key=canonical_json),
        "relation_predictions.jsonl": sorted(res["relations"].values(), key=canonical_json),
        "inference_provenance.jsonl": provenance,
        "postprocess_audit.jsonl": sorted(res["audit"], key=canonical_json),
    }
    summary = dict(
        **summary,
        network_requests=0,
        machines=dict(Counter(r["machine"]["machine_id"] for r in receipts.values())),
        inference_sha256=protocol_hash,
        freeze_sha256=sha256((root / shards.FREEZE).read_bytes()),
        runtime_patch_sha256=sha256((root / shards.RUNTIME_PATCH).read_bytes()),
        bundle_sha256=sha256((bundle_dir / "bundle.json").read_bytes()),
        exporter_sha256=sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")),
        input_manifests=[dict(path=p, snapshot_id=m["snapshot_id"], sha256=sha256((root / p).read_bytes())) for p, m in zip(res["paths"], inputs)],
    )
    files, contents = [], {}
    for name in TABLES:
        body = record_bytes(name, contract()["files"][name]["fields"], data[name])
        contents[out / name] = body
        files.append(dict(path=rel + "/" + name, sha256=sha256(body), record_count=len(data[name]), role=contract()["files"][name]["stage"]))
    for name, rows in extra.items():
        body = record_bytes(name, [], rows)
        contents[out / name] = body
        files.append(dict(path=rel + "/" + name, sha256=sha256(body), record_count=len(rows), role="provenance"))
    body = json_bytes(summary)
    contents[out / "summary.json"] = body
    files.append(dict(path=rel + "/summary.json", sha256=sha256(body), record_count=1, role="provenance"))

    manifest = dict(
        project_id=TREND_PROJECT,
        schema_version=contract()["schema_version"],
        code_version=VERSION,
        normalization_version="nfc-ws-1",
        parser_versions=sorted({v for m in inputs for v in m["parser_versions"]} | {extractor.runtime}),
        rule_versions={e["rule_id"]: e["rule_version"] for e in data["evidence.jsonl"]},
        dictionary_versions={"v4": "v4:" + summary["dictionary_sha256"]},
        applied_decision_ids=[],
        graph_ready=True,
        node_count=summary["nodes"],
        edge_count=summary["edges"],
        files=files,
        source_snapshot_id=identifier("snapshot:v2", *[m["snapshot_id"] for m in inputs]),
        created_at=max(r["recorded_at"] for r in receipts.values()),
        input_manifests=res["paths"],
        model=spec["model"] + ":" + spec["model_digest"] + "+" + extractor.runtime,
        configuration=cfg["configuration"],
        fixture=False,
    )
    manifest["snapshot_id"] = "snapshot:v2:" + sha256(canonical_json(snapshot_payload(manifest)).encode())
    contents[out / "snapshot_manifest.json"] = json_bytes(manifest)
    publish(contents)

    from src.graph.snapshot import read_h7
    read_h7(root, rel + "/snapshot_manifest.json", res["original"], TREND_PROJECT)
    return dict(passed=True, snapshot_id=manifest["snapshot_id"], **summary)


def _load_exported_edges(nlp_dir):
    ev_by_id = {}
    with (nlp_dir / "evidence.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            if line.strip():
                rec = json.loads(line)
                ev_by_id[rec["evidence_id"]] = rec
    all_edges = {}
    with (nlp_dir / "edges.csv").open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            key = (row["src"], row["type"], row["dst"])
            all_edges[key] = [ev_by_id[eid] for eid in json.loads(row["evidence_ids"])]
    return all_edges, ev_by_id


def compare_v3_v4(root, v3_nlp_dir, v4_nlp_dir, output_path):
    """Compare exported v3 and v4 NLP snapshots on the exact same 25 dev papers and 1,750-paper corpus."""
    root = Path(root).resolve()
    v3_dir, v4_dir = within(root, v3_nlp_dir), within(root, v4_nlp_dir)
    out = within(root, output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    gold, papers = load_dev(root)
    dev_ids = {p["paper_id"] for p in papers}
    gold_re = {re_key(r) for r in gold if r["entity_id"] and r["relation_type"]}

    v3_all, _ = _load_exported_edges(v3_dir)
    v4_all, _ = _load_exported_edges(v4_dir)

    def dev_split(edge_map):
        dev_all = {k: v for k, v in edge_map.items() if k[0] in dev_ids}
        dev_abs = {k: v for k, v in dev_all.items() if any(ev["field_path"] == "html:div#abstract.text" for ev in v)}
        return dev_abs, dev_all

    v3_abs, v3_dev_all = dev_split(v3_all)
    v4_abs, v4_dev_all = dev_split(v4_all)

    graph = shards.read(root / "config/trend_graph.json")
    _, original = load_inputs(root, [e["h5_dir"] + "/snapshot_manifest.json" for e in graph["editions"]])
    reg_edition = {r["paper_id"]: r["venue_id"].split(":")[1] + r["venue_id"].split(":")[2] for r in original["paper_registry.csv"] if r["status"] == "cvf_verified"}

    def corpus_stats(edge_map):
        by_ed = Counter()
        papers_by_ed = {ed: set() for ed in set(reg_edition.values())}
        for pid, _, _ in edge_map:
            ed = reg_edition[pid]
            by_ed[ed] += 1
            papers_by_ed[ed].add(pid)
        return dict(
            edges=len(edge_map),
            matched_papers=len({k[0] for k in edge_map}),
            unmatched_papers=len(reg_edition) - len({k[0] for k in edge_map}),
            edges_by_edition=dict(sorted(by_ed.items())),
            matched_by_edition={ed: len(pids) for ed, pids in sorted(papers_by_ed.items())},
        )

    v3_keys, v4_keys = set(v3_all), set(v4_all)
    report = dict(
        scope="same_scope_25_dev_abstracts_and_1750_corpus",
        note="data/gold/adjudicated.csv annotates abstracts only; title/new edges are evaluated separately in the 60-edge stratified audit.",
        dev_25_papers={
            "v3_abstract_vs_abstract_gold": score(gold_re, set(v3_abs)),
            "v4_abstract_vs_abstract_gold": score(gold_re, set(v4_abs)),
            "v3_all_vs_abstract_gold": score(gold_re, set(v3_dev_all)),
            "v4_all_vs_abstract_gold": score(gold_re, set(v4_dev_all)),
            "v4_abstract_false_positives": [
                dict(key=list(k), rule_ids=[ev["rule_id"] for ev in v4_abs[k]], evidence_texts=[ev["evidence_text"] for ev in v4_abs[k]])
                for k in sorted(set(v4_abs) - gold_re)
            ],
            "v3_abstract_false_positives": [
                dict(key=list(k), rule_ids=[ev["rule_id"] for ev in v3_abs[k]], evidence_texts=[ev["evidence_text"] for ev in v3_abs[k]])
                for k in sorted(set(v3_abs) - gold_re)
            ],
        },
        corpus_1750={
            "v3": corpus_stats(v3_all),
            "v4": corpus_stats(v4_all),
            "shared_edges": len(v3_keys & v4_keys),
            "new_in_v4": len(v4_keys - v3_keys),
            "dropped_from_v3": len(v3_keys - v4_keys),
            "dropped_from_v3_list": [
                dict(key=list(k), rule_ids=[ev["rule_id"] for ev in v3_all[k]], evidence_text=v3_all[k][0]["evidence_text"])
                for k in sorted(v3_keys - v4_keys)
            ],
        },
    )
    out.write_bytes(json_bytes(report))
    return report


def sample_audit_v4(root, v3_nlp_dir, v4_nlp_dir, output_csv, seed=42):
    """Deterministically sample 60 new v4 edges (30 b5-method-title, 15 a4-task-title, 15 abstract/SLM)."""
    root = Path(root).resolve()
    v3_all, _ = _load_exported_edges(within(root, v3_nlp_dir))
    v4_all, _ = _load_exported_edges(within(root, v4_nlp_dir))
    graph = shards.read(root / "config/trend_graph.json")
    _, original = load_inputs(root, [e["h5_dir"] + "/snapshot_manifest.json" for e in graph["editions"]])
    papers = {p["paper_id"]: p for p in original["papers.jsonl"]}
    texts = {t["text_version_id"]: t["normalized_text"] for t in original["text_versions.jsonl"]}
    editions = {r["paper_id"]: r["venue_id"].split(":")[1] + r["venue_id"].split(":")[2] for r in original["paper_registry.csv"] if r["status"] == "cvf_verified"}

    buckets = {"b5-method-title": [], "a4-task-title": [], "abstract_or_slm": []}
    for k in sorted(set(v4_all) - set(v3_all)):
        ev = v4_all[k][0]
        rule = ev["rule_id"]
        bucket = rule if rule in ("b5-method-title", "a4-task-title") else "abstract_or_slm"
        p = papers[k[0]]
        buckets[bucket].append(
            dict(
                sample_bucket=bucket,
                paper_id=k[0],
                venue_edition=editions[k[0]],
                relation_type=k[1],
                entity_id=k[2],
                rule_id=rule,
                evidence_text=ev["evidence_text"],
                title=texts[p["title_text_version_id"]],
                abstract=texts[p["abstract_text_version_id"]],
            )
        )

    rng = random.Random(seed)
    targets = [("b5-method-title", 30), ("a4-task-title", 15), ("abstract_or_slm", 15)]
    sampled = []
    for bucket, n in targets:
        pool = buckets[bucket]
        by_ed = {}
        for row in pool:
            by_ed.setdefault(row["venue_edition"], []).append(row)
        chosen = []
        ed_names = sorted(by_ed)
        for ed in ed_names:
            rng.shuffle(by_ed[ed])
        while len(chosen) < n and any(by_ed.values()):
            for ed in ed_names:
                if by_ed[ed] and len(chosen) < n:
                    chosen.append(by_ed[ed].pop())
        sampled.extend(sorted(chosen, key=lambda r: (r["venue_edition"], r["paper_id"], r["entity_id"])))

    out = within(root, output_csv)
    out.parent.mkdir(parents=True, exist_ok=True)
    fields = ["sample_bucket", "paper_id", "venue_edition", "relation_type", "entity_id", "rule_id", "evidence_text", "title", "abstract"]
    out.write_bytes(record_bytes(out.name, fields, sampled))
    return dict(total_sampled=len(sampled), by_bucket=dict(Counter(r["sample_bucket"] for r in sampled)), by_edition=dict(Counter(r["venue_edition"] for r in sampled)))


def _file_sha256(path):
    path = Path(path)
    return sha256(path.read_bytes()) if path.is_file() else None


def evaluate_dev_v4(root, output_dir, nlp_dir=None):
    """Evaluate both exported v4 NLP edges (full bundle) and dev_round1 cache on the 25 locked dev papers."""
    root = Path(root).resolve()
    out = Path(output_dir).resolve()
    nlp_path = Path(nlp_dir).resolve() if nlp_dir is not None else (out / "nlp")
    if not nlp_path.is_absolute():
        nlp_path = (root / nlp_path).resolve()
    out.mkdir(parents=True, exist_ok=True)
    gold, papers = load_dev(root)
    dev_ids = {p["paper_id"] for p in papers}
    v3_dict = shards.read(root / "outputs/trend/pre_h7_review/v3/a_trend_dictionary_v3.draft.json")
    v4_dict = shards.read(root / "config/a_trend_dictionary_v4.json")
    ext3 = Extractor(v3_dict, "blank")
    ext4 = V4Extractor(v4_dict, "blank")

    with tempfile.TemporaryDirectory() as tmp:
        slm_copy = Path(tmp) / "slm"
        shutil.copytree(root / "outputs/trend/dev_round1/slm_v4_qwen3_4b", slm_copy)
        t2_ner, t2_re, _ = dev_slm.run(root, papers, ext3, slm_copy, replay_only=True, model="qwen3:4b")

    t1_ner, t1_re = predict(ext4, papers)
    v4_ner, v4_re, _ = v4_predict_round1((t1_ner, t1_re), t2_ner, papers, ext4)

    gold_ner = {ner_key(r) for r in gold}
    gold_re = {re_key(r) for r in gold if r["entity_id"] and r["relation_type"]}
    gold_re_known_v4 = {k for k in gold_re if k[2] in ext4.entities}

    # Inspect title-derived edges separately because locked dev gold only annotated abstracts.
    graph = shards.read(root / "config/trend_graph.json")
    _, original = load_inputs(root, [e["h5_dir"] + "/snapshot_manifest.json" for e in graph["editions"]])
    title_by_id = title_bindings_for(original, papers)
    rel_map = dict(zip(LABELS, RELATIONS))
    title_rows, seen_title_keys = [], set()
    combined_re = dict(v4_re)
    for paper in papers:
        pid = paper["paper_id"]
        title = title_by_id.get(pid)
        if title is None:
            continue
        context = title["normalized_text"] + "\n" + paper["normalized_text"]
        for cand in ext4.candidates(title["normalized_text"], "title", context):
            if cand.reason:
                continue
            entity = ext4.entities[cand.entity_id]
            key = (pid, rel_map[entity["label"]], entity["id"])
            if key in seen_title_keys:
                continue
            seen_title_keys.add(key)
            combined_re.setdefault(
                key,
                dict(
                    paper_id=pid,
                    text_version_id=title["text_version_id"],
                    entity_type=entity["label"],
                    entity_id=entity["id"],
                    relation_type=key[1],
                    start_char=cand.start,
                    end_char=cand.end,
                    evidence_text=title["normalized_text"][cand.start:cand.end],
                    rule_id=cand.rule_id,
                ),
            )
            title_rows.append(
                dict(
                    paper_id=pid,
                    venue_edition=paper["venue_edition"],
                    title=title["normalized_text"],
                    relation_type=key[1],
                    entity_id=key[2],
                    evidence_text=title["normalized_text"][cand.start:cand.end],
                    rule_id=cand.rule_id,
                    in_abstract_gold=key in gold_re,
                    in_abstract_pred=key in v4_re,
                    would_be_new_edge=key not in v4_re,
                )
            )

    fp_rows = [
        dict(key=list(k), rule_id=v4_re[k].get("rule_id", ""), evidence_text=v4_re[k].get("evidence_text", ""))
        for k in sorted(set(v4_re) - gold_re)
    ]
    fn_rows = [list(k) for k in sorted(gold_re - set(v4_re))]
    combined_extra_vs_abstract_gold = [
        dict(key=list(k), rule_id=combined_re[k].get("rule_id", ""), evidence_text=combined_re[k].get("evidence_text", ""))
        for k in sorted(set(combined_re) - gold_re)
    ]

    # Score the actual committed exported v4 NLP output (built from full merged bundle) on the 25 dev papers.
    ev_by_id = {}
    with (nlp_path / "evidence.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            rec = json.loads(line)
            ev_by_id[rec["evidence_id"]] = rec
    exp_all_edges, exp_abs_edges = {}, {}
    with (nlp_path / "edges.csv").open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["src"] not in dev_ids:
                continue
            key = (row["src"], row["type"], row["dst"])
            evs = [ev_by_id[eid] for eid in json.loads(row["evidence_ids"])]
            exp_all_edges[key] = evs
            if any(ev["field_path"] == "html:div#abstract.text" for ev in evs):
                exp_abs_edges[key] = evs

    exp_abs_fps = [
        dict(
            key=list(k),
            rule_ids=sorted({ev["rule_id"] for ev in exp_abs_edges[k]}),
            evidence_texts=[ev["evidence_text"] for ev in exp_abs_edges[k]],
        )
        for k in sorted(set(exp_abs_edges) - gold_re)
    ]
    exp_all_extra = [
        dict(
            key=list(k),
            field_paths=sorted({ev["field_path"] for ev in exp_all_edges[k]}),
            rule_ids=sorted({ev["rule_id"] for ev in exp_all_edges[k]}),
            evidence_texts=[ev["evidence_text"] for ev in exp_all_edges[k]],
        )
        for k in sorted(set(exp_all_edges) - gold_re)
    ]

    cache_dir = root / "outputs/trend/dev_round1/slm_v4_qwen3_4b"
    bundle_dir = root / "outputs/trend/slm_runs/merged"
    sources = {
        "exported_nlp": {
            "nlp_dir": str(nlp_path.relative_to(root)),
            "edges_csv": str((nlp_path / "edges.csv").relative_to(root)),
            "edges_csv_sha256": _file_sha256(nlp_path / "edges.csv"),
            "evidence_jsonl_sha256": _file_sha256(nlp_path / "evidence.jsonl"),
            "summary_json_sha256": _file_sha256(nlp_path / "summary.json"),
            "bundle_zip": "outputs/trend/h7_for_B_2026-12-01.zip",
            "bundle_zip_sha256": _file_sha256(root / "outputs/trend/h7_for_B_2026-12-01.zip"),
            "bundle_json": "outputs/trend/slm_runs/merged/bundle.json",
            "bundle_json_sha256": _file_sha256(bundle_dir / "bundle.json"),
        },
        "dev_round1_cache": {
            "cache_dir": "outputs/trend/dev_round1/slm_v4_qwen3_4b",
            "progress_json_sha256": _file_sha256(cache_dir / "progress.json"),
            "protocol_json_sha256": _file_sha256(cache_dir / "protocol.json"),
        },
    }

    report = dict(
        status="experimental",
        scope="25_locked_dev_abstracts_only_for_gold_scoring",
        caveat=(
            "dev_round1 cache (14 TP / 0 FP) and the full 1,750-paper merged bundle used for exported NLP "
            "(13 TP / 1 FP on abstract edges) use different SLM response caches. Do NOT use dev_round1 cache "
            "scores to represent the full exported v4 output; data/gold/adjudicated.csv also only annotates abstracts."
        ),
        sources=sources,
        exported_nlp_metrics=dict(
            exported_abstract_only_RE_all_gold=score(gold_re, set(exp_abs_edges)),
            exported_all_with_title_RE_vs_abstract_only_gold=score(gold_re, set(exp_all_edges)),
        ),
        exported_abstract_false_positives=exp_abs_fps,
        exported_all_extra_vs_abstract_only_gold=exp_all_extra,
        dev_round1_cache_metrics=dict(
            T1_v4_abstract_RE_all_gold=score(gold_re, set(t1_re)),
            T1_v4_abstract_RE_known_v4_gold=score(gold_re_known_v4, set(t1_re)),
            T1_v4_T2_prec_abstract_RE_all_gold=score(gold_re, set(v4_re)),
            T1_v4_T2_prec_abstract_RE_known_v4_gold=score(gold_re_known_v4, set(v4_re)),
            T1_v4_T2_prec_with_title_vs_abstract_only_gold=score(gold_re, set(combined_re)),
            T1_v4_T2_prec_abstract_NER=score(gold_ner, set(v4_ner)),
        ),
        abstract_re_false_positives=fp_rows,
        abstract_re_false_negatives=fn_rows,
        combined_extra_vs_abstract_only_gold=combined_extra_vs_abstract_gold,
        dev_title_edges_count=len(title_rows),
        dev_title_new_edges_count=sum(1 for r in title_rows if r["would_be_new_edge"]),
        dev_title_edges_in_abstract_gold=sum(1 for r in title_rows if r["in_abstract_gold"]),
    )
    (out / "dev_evaluation.json").write_bytes(json_bytes(report))
    fields = [
        "paper_id", "venue_edition", "title", "relation_type", "entity_id",
        "evidence_text", "rule_id", "in_abstract_gold", "in_abstract_pred", "would_be_new_edge",
    ]
    (out / "dev_title_edges.csv").write_bytes(record_bytes("dev_title_edges.csv", fields, title_rows))
    return report


def analyze_unmatched_v4(root, nlp_dir, bundle_dir, output_dir):
    """Deterministically group every unmatched paper and export paper_id CSV + summary JSON."""
    root = Path(root).resolve()
    nlp_dir = Path(nlp_dir).resolve()
    bundle_dir = Path(bundle_dir).resolve()
    out = Path(output_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)

    cfg = load_v4_config(root)
    extractor = V4Extractor(shards.read(root / cfg["dictionary_path"]), "blank")
    spec, protocol_hash, papers, receipts = h7_export.complete_bundle(root, bundle_dir)
    graph = shards.read(root / "config/trend_graph.json")
    _, original = load_inputs(root, [e["h5_dir"] + "/snapshot_manifest.json" for e in graph["editions"]])
    title_by_id = title_bindings_for(original, papers)

    with (nlp_dir / "edges.csv").open(encoding="utf-8-sig", newline="") as stream:
        matched_pids = {r["src"] for r in csv.DictReader(stream)}
    with (nlp_dir / "needs_review.csv").open(encoding="utf-8-sig", newline="") as stream:
        unmapped_counts = Counter(r["paper_id"] for r in csv.DictReader(stream))
    audit_vetoes = {}
    with (nlp_dir / "postprocess_audit.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            rec = json.loads(line)
            if rec["stage"] == "re_veto":
                audit_vetoes.setdefault(rec["paper_id"], []).append(rec["detail"].get("filter_reason", "re_veto"))

    rules_doc = {
        "G1_no_dictionary_mention": "0 dictionary candidates from V4Extractor.candidates in BOTH title and abstract (may have unmapped SLM entities in needs_review.csv).",
        "G2_explicit_veto_only": ">=1 dictionary candidate in title or abstract, and EVERY candidate was vetoed by explicit contextual/semantic vetoes (prior_work_or_baseline, negated_or_mixed_claim, hypothetical_or_question, training_or_mixed_roles, application_example, mixed_clause_roles, ambiguous_alias_case, unmapped_dataset_version_or_subset) with 0 missing-cue rejections.",
        "G3_missing_author_or_eval_cue": ">=1 dictionary candidate rejected only for missing explicit author/evaluation cue (no_current_method_claim, no_current_task_claim, no_current_evaluation_claim, dataset_requires_evaluation_sentence) and not recovered by strict SLM author-cue.",
    }

    unmatched_rows = []
    for paper in papers:
        pid = paper["paper_id"]
        if pid in matched_pids:
            continue
        title = title_by_id.get(pid)
        title_text = title["normalized_text"] if title else ""
        context = (title_text + "\n" + paper["normalized_text"]) if title_text else paper["normalized_text"]
        t_cands = list(extractor.candidates(title_text, "title", context)) if title_text else []
        a_cands = list(extractor.candidates(paper["normalized_text"], "abstract", context))
        all_cands = t_cands + a_cands
        reasons = [c.reason for c in all_cands if c.reason] + audit_vetoes.get(pid, [])

        if not all_cands:
            group = "G1_no_dictionary_mention"
            primary_reason = "no_dictionary_mention"
        elif any(c.reason in _MISSING_CUE_REASONS for c in all_cands):
            group = "G3_missing_author_or_eval_cue"
            primary_reason = Counter(r for r in reasons if r in _MISSING_CUE_REASONS).most_common(1)[0][0]
        else:
            group = "G2_explicit_veto_only"
            primary_reason = Counter(reasons).most_common(1)[0][0] if reasons else "explicit_veto"

        unmatched_rows.append(
            dict(
                paper_id=pid,
                venue_edition=paper["venue_edition"],
                group=group,
                primary_reason=primary_reason,
                all_reasons="|".join(sorted(set(reasons))),
                title_mention_ids="|".join(sorted({c.entity_id for c in t_cands})),
                abstract_mention_ids="|".join(sorted({c.entity_id for c in a_cands})),
                slm_unmapped_count=unmapped_counts.get(pid, 0),
                title=title_text,
            )
        )

    fields = [
        "paper_id", "venue_edition", "group", "primary_reason", "all_reasons",
        "title_mention_ids", "abstract_mention_ids", "slm_unmapped_count", "title",
    ]
    (out / "unmatched_papers.csv").write_bytes(record_bytes("unmatched_papers.csv", fields, unmatched_rows))

    group_counts = dict(Counter(r["group"] for r in unmatched_rows))
    assert sum(group_counts.values()) == len(unmatched_rows)
    by_edition = {
        ed: dict(Counter(r["group"] for r in unmatched_rows if r["venue_edition"] == ed))
        for ed in sorted({p["venue_edition"] for p in papers})
    }
    summary = dict(
        total_papers=len(papers),
        matched_papers=len(matched_pids),
        unmatched_papers=len(unmatched_rows),
        grouping_rules=rules_doc,
        counts_by_group=group_counts,
        counts_by_edition_and_group=by_edition,
        primary_reason_counts=dict(Counter(r["primary_reason"] for r in unmatched_rows).most_common()),
        unmatched_with_slm_unmapped=sum(1 for r in unmatched_rows if int(r["slm_unmapped_count"]) > 0),
    )
    (out / "unmatched_summary.json").write_bytes(json_bytes(summary))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_exp = sub.add_parser("export")
    p_exp.add_argument("--bundle", type=Path, default=Path("outputs/trend/slm_runs/merged"))
    p_exp.add_argument("--output", default="outputs/trend/v4_experimental/nlp")

    p_h7 = sub.add_parser("export-h7")
    p_h7.add_argument("--bundle", type=Path, default=Path("outputs/trend/slm_runs/merged"))
    p_h7.add_argument("--output", default="data/processed/mxh_cv_trend_v4/nlp")
    p_h7.add_argument("--config", default=RELEASE_CONFIG_PATH)

    p_dev = sub.add_parser("evaluate-dev")
    p_dev.add_argument("--output", type=Path, default=Path("outputs/trend/v4_experimental"))
    p_dev.add_argument("--nlp-dir", type=Path, default=Path("outputs/trend/v4_experimental/nlp"))

    p_cmp = sub.add_parser("compare-v3-v4")
    p_cmp.add_argument("--v3-nlp", default="data/processed/mxh_cv_trend/nlp")
    p_cmp.add_argument("--v4-nlp", default="data/processed/mxh_cv_trend_v4/nlp")
    p_cmp.add_argument("--output", default="outputs/trend/v4/audit/v3_vs_v4_comparison.json")

    p_aud = sub.add_parser("sample-audit")
    p_aud.add_argument("--v3-nlp", default="data/processed/mxh_cv_trend/nlp")
    p_aud.add_argument("--v4-nlp", default="data/processed/mxh_cv_trend_v4/nlp")
    p_aud.add_argument("--output", default="outputs/trend/v4/audit/new_edges_sample_60.csv")
    p_aud.add_argument("--seed", type=int, default=42)

    p_un = sub.add_parser("analyze-unmatched")
    p_un.add_argument("--nlp-dir", type=Path, default=Path("outputs/trend/v4_experimental/nlp"))
    p_un.add_argument("--bundle", type=Path, default=Path("outputs/trend/slm_runs/merged"))
    p_un.add_argument("--output", type=Path, default=Path("outputs/trend/v4_experimental"))

    p_rep = sub.add_parser("repair-loops")
    p_rep.add_argument("--bundle", type=Path, default=Path("outputs/trend/slm_runs/merged"))
    p_rep.add_argument("--out-dir", type=Path, default=None)
    p_rep.add_argument("--repeat-penalty", type=float, default=1.15)

    args = parser.parse_args()
    if args.command == "export":
        res = export_v4(REPO_ROOT, args.bundle, args.output)
    elif args.command == "export-h7":
        res = export_h7_v4(REPO_ROOT, args.bundle, args.output, args.config)
    elif args.command == "evaluate-dev":
        res = evaluate_dev_v4(REPO_ROOT, args.output, args.nlp_dir)
    elif args.command == "compare-v3-v4":
        res = compare_v3_v4(REPO_ROOT, args.v3_nlp, args.v4_nlp, args.output)
    elif args.command == "sample-audit":
        res = sample_audit_v4(REPO_ROOT, args.v3_nlp, args.v4_nlp, args.output, args.seed)
    elif args.command == "repair-loops":
        res = repair_loops_v4(REPO_ROOT, args.bundle, args.out_dir, args.repeat_penalty)
    else:
        res = analyze_unmatched_v4(REPO_ROOT, args.nlp_dir, args.bundle, args.output)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
