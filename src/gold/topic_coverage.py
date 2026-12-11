"""C0 inventory, deterministic sampling, discovery guard and RE evaluation for coverage v5.

No inference, annotation proposals, release switch or historical writes occur here.
Only the B operator publishes the final sample after joint exposure attestation.
"""
import argparse
from collections import Counter
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess

from .topic_coverage_eval import evaluate, validate_annotations, validate_span, RELATIONS

ROOT = Path(__file__).resolve().parents[2]
CONFIG = "config/a_topic_coverage_v5.json"
EDITIONS = ("CVPR2024", "CVPR2025", "CVPR2026", "ICCV2023", "ICCV2025")
INVENTORY_FIELDS = ("paper_id", "venue_edition", "v4_has_topic", "title_text_version_id", "title_sha256",
                    "abstract_text_version_id", "abstract_sha256")
SAMPLE_FIELDS = (*INVENTORY_FIELDS, "split", "selection_rank")
EXCLUSION_FIELDS = ("paper_id", "reason", "source_path", "source_sha256", "source_row", "id_column")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def text_bytes(path):
    """Protocol text hashes use UTF-8 bytes with CRLF converted to LF for Git replay."""
    return Path(path).read_bytes().replace(b"\r\n", b"\n")


def json_bytes(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode("utf8")


def csv_bytes(rows, fields):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode("utf8")


def local(root, path):
    candidate = (Path(root) / path).resolve()
    if not candidate.is_relative_to(Path(root).resolve()):
        raise ValueError("Path outside repository")
    return candidate


def read_rows(path):
    raw = Path(path).read_bytes()
    if str(path).endswith(".csv"):
        return list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline="")))
    return [json.loads(line) for line in raw.decode("utf-8-sig").splitlines() if line.strip()]


def publish_new(folder, contents):
    """Preflight every path before writing; differing existing artifacts are never replaced."""
    folder = Path(folder).resolve()
    paths = {local(folder, name): body for name, body in contents.items()}
    for path, body in paths.items():
        if path.exists() and text_bytes(path) != body:
            raise ValueError("Existing output differs; use a new output directory: " + str(path))
    for path, body in paths.items():
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(body)


def validate_inventory(rows):
    if len(rows) != 1750 or Counter(r["venue_edition"] for r in rows) != Counter({e: 350 for e in EDITIONS}):
        raise ValueError("Inventory must have 1,750 papers, 350 in each of five editions")
    seen = set()
    for row in rows:
        pid, edition = row["paper_id"], row["venue_edition"]
        if (not re.fullmatch(r"cvf:" + edition + r":[^\s]+", pid) or pid in seen
                or type(row["v4_has_topic"]) is not bool):
            raise ValueError("Invalid/duplicate canonical ID or non-boolean baseline status")
        seen.add(pid)
        for field in ("title", "abstract"):
            if (not row[field + "_text_version_id"].startswith("text:v2:")
                    or not re.fullmatch("[0-9a-f]{64}", row[field + "_sha256"])):
                raise ValueError("Missing text version/hash")


def select_sample(inventory, exclusions, seed=20261210):
    validate_inventory(inventory)
    by_id = {r["paper_id"]: r for r in inventory}
    if set(exclusions) - set(by_id):
        raise ValueError("Exclusion ID outside inventory; resolve mapping before sampling")
    selected = []
    for edition in EDITIONS:
        for state in (False, True):
            group = [r for r in inventory if r["venue_edition"] == edition
                     and r["v4_has_topic"] == state and r["paper_id"] not in exclusions]
            group.sort(key=lambda r: (digest((str(seed) + "\n" + r["paper_id"]).encode()), r["paper_id"]))
            if len(group) < 15:
                raise ValueError(f"Insufficient stratum {edition}/{state}: need 15, have {len(group)}")
            for rank, row in enumerate(group[:15], 1):
                selected.append(dict(**{k: row[k] for k in INVENTORY_FIELDS},
                                     split="dev" if rank <= 10 else "holdout", selection_rank=rank))
    return selected


def review_sample(inventory, exclusions, selected, seed=20261210):
    expected = select_sample(inventory, exclusions, seed)
    if sorted(selected, key=lambda r: r["paper_id"]) != sorted(expected, key=lambda r: r["paper_id"]):
        raise ValueError("Sample differs from deterministic replay")
    return dict(papers=150, dev=100, holdout=50, unique_ids=150, replay_matches=True)


def discovery_ids(inventory, selected, exclusions, seed=20261210):
    review_sample(inventory, exclusions, selected, seed)
    forbidden = set(exclusions) | {r["paper_id"] for r in selected if r["split"] == "holdout"}
    return sorted(r["paper_id"] for r in inventory if r["paper_id"] not in forbidden)


def verify_exposure_receipt(receipt, inventory_hash, exclusions_hash, protocol_hash):
    if (receipt.get("status") != "complete" or set(receipt.get("confirmed_by", [])) != {"A", "B"}
            or receipt.get("inventory_sha256") != inventory_hash
            or receipt.get("exclusions_sha256") != exclusions_hash
            or receipt.get("protocol_sha256") != protocol_hash):
        raise ValueError("Sampling blocked: complete A/B exposure receipt with matching hashes required")


def manifest_rows(root, manifest, name):
    entries = [entry for entry in manifest["files"] if Path(entry["path"]).name == name]
    if len(entries) != 1:
        raise ValueError("Missing/duplicate manifest table: " + name)
    entry = entries[0]
    path = local(root, entry["path"])
    if digest(path.read_bytes()) != entry["sha256"] and digest(text_bytes(path)) != entry["sha256"]:
        raise ValueError("Manifest hash mismatch: " + entry["path"])
    rows = read_rows(path)
    if len(rows) != entry["record_count"]:
        raise ValueError("Manifest row count mismatch: " + name)
    return rows


def load_inventory(root, cfg):
    """Machine-only metadata scan: return IDs/hashes, never paper content or predictions."""
    root = Path(root)
    baseline = cfg["baseline"]
    for name, expected in baseline.get("file_hashes", {}).items():
        if digest(text_bytes(local(root, name))) != expected:
            raise ValueError("Baseline file hash changed; reconcile first: " + name)
    active = json.loads(local(root, "config/active_release.json").read_bytes())
    manifest_path = local(root, baseline["graph_manifest"])
    h8 = json.loads(manifest_path.read_bytes())
    metrics = json.loads(local(root, baseline["metrics_summary"]).read_bytes())
    nlp = json.loads(local(root, baseline["nlp_summary"]).read_bytes())
    if (active["default"] != "v4" or h8["snapshot_id"] != baseline["snapshot_id"]
            or metrics["snapshot_id"] != baseline["snapshot_id"]
            or (nlp["papers"], nlp["matched_papers"], nlp["edges"], nlp["nodes"]) != (1750, 1106, 1693, 144)):
        raise ValueError("Active release/baseline changed; reconcile before proceeding")
    h7 = json.loads(local(root, baseline["nlp_manifest"]).read_bytes())
    if (h8.get("graph_ready") is not True or h7.get("graph_ready") is not True
            or h7.get("fixture") is not False or h8["h7"]["snapshot_id"] != h7["snapshot_id"]):
        raise ValueError("Baseline H8/H7 binding is not a real graph-ready release")
    edges = manifest_rows(root, h7, "edges.csv")
    matched = {r["src"] for r in edges if r["type"] in RELATIONS}
    if len(edges) != 1693 or len(matched) != 1106:
        raise ValueError("Baseline accepted edge counts differ")
    graph_cfg = json.loads(local(root, "config/trend_graph.json").read_bytes())
    inventory, bindings = [], []
    for edition in graph_cfg["editions"]:
        path = edition["h5_dir"] + "/snapshot_manifest.json"
        raw = text_bytes(local(root, path))
        manifest = json.loads(raw)
        papers = manifest_rows(root, manifest, "papers.jsonl")
        text_rows = manifest_rows(root, manifest, "text_versions.jsonl")
        texts = {r["text_version_id"]: r for r in text_rows}
        if len(texts) != len(text_rows):
            raise ValueError("Duplicate text versions")
        bindings.append(dict(path=path, sha256=digest(raw), snapshot_id=manifest["snapshot_id"]))
        for paper in papers:
            row = dict(paper_id=paper["paper_id"], venue_edition=edition["name"],
                       v4_has_topic=paper["paper_id"] in matched)
            if paper["scope"] != "core" or paper["track"] != "main":
                raise ValueError("Non-core/main paper in inventory")
            for field in ("title", "abstract"):
                tid = paper[field + "_text_version_id"]
                text = texts[tid]
                if (text["paper_id"] != paper["paper_id"] or not paper[field]
                        or text["normalized_text"] != paper[field]
                        or digest(paper[field].encode("utf8")) != text["normalized_text_sha256"]):
                    raise ValueError("Selected text binding/hash mismatch")
                row[field + "_text_version_id"] = tid
                row[field + "_sha256"] = text["normalized_text_sha256"]
            inventory.append(row)
    validate_inventory(inventory)
    if set(h7["input_manifests"]) != {b["path"] for b in bindings}:
        raise ValueError("Baseline H7 input manifests differ from inventory")
    verify_input_bindings(bindings, nlp["input_manifests"])
    ids = {r["paper_id"] for r in inventory}
    if matched - ids:
        raise ValueError("Baseline edge has unknown paper")
    for edition in EDITIONS:
        count = sum(r["venue_edition"] == edition and r["v4_has_topic"] for r in inventory)
        if count != baseline["matched_by_edition"][edition]:
            raise ValueError("Baseline stratum counts changed")
    for path in ("config/active_release.json", "config/trend_graph.json", baseline["graph_manifest"],
                 baseline["nlp_manifest"], baseline["nlp_summary"], baseline["metrics_summary"]):
        bindings.append(dict(path=path, sha256=digest(text_bytes(local(root, path)))))
    return sorted(inventory, key=lambda r: (r["venue_edition"], r["paper_id"])), bindings


def verify_input_bindings(actual, expected):
    keys = ("path", "snapshot_id", "sha256")
    if (len(actual) != len(expected) or
            sorted(tuple(r[k] for k in keys) for r in actual) != sorted(tuple(r[k] for k in keys) for r in expected)):
        raise ValueError("H5 input snapshot/hash differs from pinned v4 H7 inputs")


def collect_exclusions(root, cfg, inventory):
    ids = {r["paper_id"] for r in inventory}
    exclusions, bindings = [], []
    for source in cfg["exclusion_sources"]:
        path = local(root, source["path"])
        raw = text_bytes(path)
        source_hash = digest(raw)
        rows = read_rows(path)
        bindings.append(dict(path=source["path"], sha256=source_hash, rows=len(rows)))
        for index, row in enumerate(rows, 2):
            for column in source["id_columns"]:
                if column not in row:
                    raise ValueError("Missing exclusion ID column: " + column)
                value = row[column]
                values = json.loads(value) if column == "paper_ids" and value else [value]
                for pid in sorted(set(values)):
                    if not pid or not pid.startswith("cvf:"):
                        continue
                    if pid not in ids:
                        raise ValueError("Historical exposure has unmapped paper ID: " + source["path"])
                    exclusions.append(dict(paper_id=pid, reason=source["reason"], source_path=source["path"],
                                           source_sha256=source_hash, source_row=index, id_column=column))
    ledger_spec = cfg.get("exposure_history_ledger")
    if ledger_spec:
        ledger_path = local(root, ledger_spec["path"])
        if digest(text_bytes(ledger_path)) != ledger_spec["sha256"]:
            raise ValueError("Historical ID ledger hash mismatch")
        ledger = read_rows(ledger_path)
        for row in ledger:
            if (row["paper_id"] not in ids or not row["reason"] or not row["source_path"]
                    or not re.fullmatch("[0-9a-f]{64}", row["source_sha256"])
                    or int(row["source_row"]) < 2 or not row["id_column"]):
                raise ValueError("Invalid historical exposure provenance")
            row["source_row"] = int(row["source_row"])
        exclusions.extend(ledger)
        bindings.append(dict(path=ledger_spec["path"], sha256=ledger_spec["sha256"], rows=len(ledger),
                             kind="ID-only extract; original hashes/rows retained; A/B must attest completeness"))
    gold = {r["paper_id"] for r in read_rows(local(root, "data/gold/gold_set.csv"))}
    if len(gold) != 100 or not gold <= {r["paper_id"] for r in exclusions}:
        raise ValueError("All 100 historical gold IDs must be excluded")
    return sorted(exclusions, key=lambda r: (r["paper_id"], r["source_path"], r["source_row"], r["id_column"])), bindings


def preflight(root, config_path=CONFIG):
    raw = text_bytes(local(root, config_path))
    cfg = json.loads(raw)
    if cfg["seed"] != 20261210 or cfg["version"] != "topic-coverage-v5-c0-v1":
        raise ValueError("Unsupported sampling protocol")
    inventory, input_bindings = load_inventory(root, cfg)
    exclusions, exposure_bindings = collect_exclusions(root, cfg, inventory)
    excluded_ids = {r["paper_id"] for r in exclusions}
    frame = Counter((r["venue_edition"], r["v4_has_topic"]) for r in inventory if r["paper_id"] not in excluded_ids)
    # Check feasibility WITHOUT choosing or opening a real sample.
    if any(frame[e, state] < 15 for e in EDITIONS for state in (False, True)):
        raise ValueError("Fewer than 15 eligible papers in a stratum; redesign before sampling")
    inv_body, exc_body = csv_bytes(inventory, INVENTORY_FIELDS), csv_bytes(exclusions, EXCLUSION_FIELDS)
    protocol = dict(version=cfg["version"], status="pending_A_B_exposure_attestation", seed=cfg["seed"],
                    snapshot_id=cfg["baseline"]["snapshot_id"], config_path=config_path, config_sha256=digest(raw),
                    inventory_sha256=digest(inv_body), exclusions_sha256=digest(exc_body),
                    input_bindings=input_bindings, exposure_bindings=exposure_bindings,
                    inventory_papers=len(inventory), excluded_papers=len(excluded_ids),
                    exclusion_rows=len(exclusions), eligible_papers=len(inventory) - len(excluded_ids),
                    strata=[dict(venue_edition=e, v4_has_topic=s, N_h=frame[e, s])
                            for e in EDITIONS for s in (False, True)],
                    sampler_sha256_lf=digest(Path(__file__).read_bytes().replace(b"\r\n", b"\n")),
                    text_file_hashing="SHA256 of UTF-8 file bytes after CRLF to LF; historical original source hashes retained in ID ledger",
                    sample_selected=False, holdout_content_opened=False, model_calls=0,
                    pending=["A/B add any manually viewed/rule-tuning papers absent from source inventory.",
                             "B supplies joint exposure receipt, runs sample and returns locked CSVs/manifest."])
    return {"inventory_a.csv": inv_body, "exposure_exclusions.csv": exc_body, "protocol.json": json_bytes(protocol)}


def load_preflight(folder):
    folder = Path(folder)
    protocol_raw = text_bytes(folder / "protocol.json")
    protocol = json.loads(protocol_raw)
    for name, key in (("inventory_a.csv", "inventory_sha256"), ("exposure_exclusions.csv", "exclusions_sha256")):
        if digest(text_bytes(folder / name)) != protocol[key]:
            raise ValueError("Preflight output hash mismatch: " + name)
    rows = read_rows(folder / "inventory_a.csv")
    for row in rows:
        if row["v4_has_topic"] not in ("True", "False"):
            raise ValueError("Invalid boolean in inventory CSV")
        row["v4_has_topic"] = row["v4_has_topic"] == "True"
    validate_inventory(rows)
    excluded = {r["paper_id"] for r in read_rows(folder / "exposure_exclusions.csv")}
    if excluded - {r["paper_id"] for r in rows}:
        raise ValueError("Exposure ledger contains unknown IDs")
    frame = Counter((r["venue_edition"], r["v4_has_topic"]) for r in rows if r["paper_id"] not in excluded)
    expected = [dict(venue_edition=e, v4_has_topic=s, N_h=frame[e, s]) for e in EDITIONS for s in (False, True)]
    if (protocol["strata"] != expected or protocol["seed"] != 20261210
            or protocol["version"] != "topic-coverage-v5-c0-v1"
            or protocol["sampler_sha256_lf"] != digest(Path(__file__).read_bytes().replace(b"\r\n", b"\n"))):
        raise ValueError("Eligible frame/protocol/sampler changed; regenerate preflight and reconfirm")
    return protocol, digest(protocol_raw), rows, excluded


def sample_files(folder, receipt_path):
    protocol, protocol_hash, inventory, excluded = load_preflight(folder)
    receipt_raw = text_bytes(receipt_path)
    verify_exposure_receipt(json.loads(receipt_raw), protocol["inventory_sha256"],
                            protocol["exclusions_sha256"], protocol_hash)
    selected = select_sample(inventory, excluded, protocol["seed"])
    outputs = {split + "_ids.csv": csv_bytes([r for r in selected if r["split"] == split], SAMPLE_FIELDS)
               for split in ("dev", "holdout")}
    manifest = dict(version="topic-coverage-sample-v1", snapshot_id=protocol["snapshot_id"],
                    seed=protocol["seed"], protocol_sha256=protocol_hash,
                    inventory_sha256=protocol["inventory_sha256"], exclusions_sha256=protocol["exclusions_sha256"],
                    exposure_receipt_sha256=digest(receipt_raw), strata=protocol["strata"],
                    counts=review_sample(inventory, excluded, selected, protocol["seed"]),
                    files={name: digest(body) for name, body in outputs.items()})
    outputs["sampling_manifest.json"] = json_bytes(manifest)
    return outputs


def verify_sample_files(preflight_dir, sampling_dir, receipt_path):
    expected = sample_files(preflight_dir, receipt_path)
    for name, body in expected.items():
        if text_bytes(Path(sampling_dir) / name) != body:
            raise ValueError("Sample file differs from replay: " + name)
    selected = []
    for split in ("dev", "holdout"):
        for row in read_rows(Path(sampling_dir) / (split + "_ids.csv")):
            row["v4_has_topic"] = row["v4_has_topic"] == "True"
            row["selection_rank"] = int(row["selection_rank"])
            selected.append(row)
    return selected


def verify_candidate_lock(root, candidate_lock, protocol_hash=None):
    """Check the C2 receipt before reading hold-out text, annotations or predictions."""
    if candidate_lock is None:
        raise ValueError("C2 locked candidate required before opening holdout")
    lock = json.loads(local(root, candidate_lock).read_bytes())
    required = {"src/nlp/v5_coverage.py", "src/nlp/v4_experimental.py", "config/a_h7_v5_release.json",
                "config/a_trend_dictionary_v5.json", "src/gold/topic_coverage.py", "src/gold/topic_coverage_eval.py"}
    hashes = lock.get("files_sha256_lf", {})
    if (lock.get("checkpoint") != "C2" or lock.get("status") != "locked"
            or set(lock.get("confirmed_by", [])) != {"A", "B"}
            or not re.fullmatch("[0-9a-f]{64}", lock.get("c0_protocol_sha256", ""))
            or (protocol_hash is not None and lock["c0_protocol_sha256"] != protocol_hash)
            or not re.fullmatch("[0-9a-f]{40}", lock.get("code_commit", ""))
            or not required <= set(hashes)
            or not lock.get("model", {}).get("id") or not lock.get("model", {}).get("revision")
            or not re.fullmatch("[0-9a-f]{64}", lock.get("model", {}).get("weights_sha256", ""))
            or not re.fullmatch("[0-9a-f]{64}", lock.get("prompt_sha256", ""))):
        raise ValueError("C2 receipt missing locked code/dictionary/model/prompt hashes")
    inference_path = lock.get("inference_config")
    if not inference_path or inference_path not in hashes:
        raise ValueError("C2 requires a committed inference config")
    committed_nlp = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", lock["code_commit"],
                                             "src/nlp"], cwd=root, text=True).splitlines()
    required.update(p for p in committed_nlp if p.endswith(".py") and not Path(p).name.startswith("test_"))
    if not required <= set(hashes):
        raise ValueError("C2 must pin every committed NLP code module")
    for name, expected in hashes.items():
        path = local(root, name)
        current = path.read_bytes().replace(b"\r\n", b"\n")
        committed = subprocess.check_output(["git", "show", lock["code_commit"] + ":" + name], cwd=root)
        if digest(current) != expected or digest(committed.replace(b"\r\n", b"\n")) != expected:
            raise ValueError("C2 current/committed artifact hash mismatch: " + name)
    candidate_cfg = json.loads(local(root, "config/a_h7_v5_release.json").read_bytes())
    spec = json.loads(local(root, inference_path).read_bytes())
    model = lock["model"]
    if (candidate_cfg.get("dictionary_path") != "config/a_trend_dictionary_v5.json"
            or candidate_cfg.get("inference_config_path") != inference_path
            or spec.get("status") != "frozen" or spec.get("model") != model["id"]
            or spec.get("model_digest") != model["weights_sha256"]
            or spec.get("model_revision", spec.get("model_digest")) != model["revision"]
            or spec.get("prompt_sha256") != lock["prompt_sha256"]
            or digest((spec["system"] + "\n" + spec["prefix"]).encode()) != lock["prompt_sha256"]):
        raise ValueError("C2 model/prompt/dictionary does not match committed inference configuration")
    return lock


def h7_predictions(root, folder, selected, texts, inference_path, candidate_config=None, dictionary_path=None):
    manifest = json.loads(local(root, folder + "/snapshot_manifest.json").read_bytes())
    if manifest.get("graph_ready") is not True or manifest.get("fixture") is not False:
        raise ValueError("Evaluation requires real graph-ready H7")
    edges = manifest_rows(root, manifest, "edges.csv")
    evidence_rows = manifest_rows(root, manifest, "evidence.jsonl")
    evidence = {r["evidence_id"]: r for r in evidence_rows}
    if len(evidence) != len(evidence_rows):
        raise ValueError("Duplicate H7 evidence ID")
    by_id = {r["paper_id"]: r for r in selected}
    spec = json.loads(local(root, inference_path).read_bytes())
    if spec.get("status") != "frozen" or spec.get("scope") != "abstract":
        raise ValueError("Unsupported inference protocol: require frozen abstract protocol plus title rules")
    identity = spec["model"] + ":" + spec["model_digest"]
    if not manifest.get("model", "").startswith(identity):
        raise ValueError("H7 model identity differs from inference configuration")
    receipts = [r for r in manifest_rows(root, manifest, "inference_provenance.jsonl") if r["paper_id"] in by_id]
    if Counter(r["paper_id"] for r in receipts) != Counter({pid: 1 for pid in by_id}):
        raise ValueError("Missing/duplicate inference receipt for selected paper; cannot score a missing shard as empty")
    for row in receipts:
        paper = by_id[row["paper_id"]]
        if (row["text_version_id"] != paper["abstract_text_version_id"]
                or row["normalized_text_sha256"] != paper["abstract_sha256"]
                or row["protocol_sha256"] != digest(text_bytes(local(root, inference_path)))
                or row["venue_edition"] != paper["venue_edition"]
                or not row.get("attempts") or row["attempts"][-1].get("valid") is not True):
            raise ValueError("Inference coverage has stale input/protocol or failed/truncated output")
    if candidate_config is not None:
        cfg = json.loads(local(root, candidate_config).read_bytes())
        dictionary_hash = digest(text_bytes(local(root, dictionary_path)))
        summary_entries = [f for f in manifest["files"] if Path(f["path"]).name == "summary.json"]
        if len(summary_entries) != 1:
            raise ValueError("Candidate H7 needs a hash-bound summary")
        summary_entry = summary_entries[0]
        summary_raw = text_bytes(local(root, summary_entry["path"]))
        summary = json.loads(summary_raw)
        if (digest(summary_raw) != summary_entry["sha256"]
                or summary.get("config_sha256") != digest(text_bytes(local(root, candidate_config)))
                or summary.get("dictionary_sha256") != dictionary_hash
                or cfg.get("dictionary_path") != dictionary_path
                or cfg.get("inference_config_path") != inference_path
                or manifest.get("configuration") != cfg.get("configuration")
                or not any(v.rsplit(":", 1)[-1] == dictionary_hash for v in manifest.get("dictionary_versions", {}).values())):
            raise ValueError("Candidate H7 does not match selected config/dictionary")
    predictions = []
    for edge in edges:
        # Filter by ID BEFORE returning or validating text-bearing records.
        if edge["src"] not in by_id:
            continue
        if edge["type"] not in RELATIONS:
            raise ValueError("Unexpected non-topic H7 edge")
        eids = json.loads(edge["evidence_ids"])
        if not eids:
            raise ValueError("Accepted edge without evidence")
        for eid in eids:
            ev = evidence[eid]
            pid = edge["src"]
            fields = [f for f in ("title", "abstract")
                      if by_id[pid][f + "_text_version_id"] == ev["text_version_id"]]
            if ev["paper_id"] != pid or len(fields) != 1:
                raise ValueError("H7 edge evidence does not match selected text")
            validate_span(dict(ev, field_name=fields[0]), by_id, texts)
        predictions.append(dict(paper_id=edge["src"], relation_type=edge["type"], entity_id=edge["dst"]))
    return predictions, manifest


def evaluate_files(root, *, split, candidate_lock=None, inputs=None):
    """Evaluate two H7 exports against the same human-adjudicated title+abstract gold.

    File arguments live in a metadata-only request JSON. This command produces no
    model proposals and never opens holdout until a verifiable C2 receipt exists.
    """
    if split not in ("dev", "holdout"):
        raise ValueError("Expected dev or holdout")
    if inputs is None:
        if split == "holdout":
            verify_candidate_lock(root, candidate_lock)
        raise ValueError("Evaluation input paths required")
    protocol, protocol_hash, _, _ = load_preflight(local(root, inputs["preflight_dir"]))
    if split == "holdout":
        lock = verify_candidate_lock(root, candidate_lock, protocol_hash)
        if (inputs["candidate_config"] != "config/a_h7_v5_release.json"
                or inputs["dictionary"] != "config/a_trend_dictionary_v5.json"):
            raise ValueError("Holdout must use the C2 locked config/dictionary")
    # Only ID/hash metadata has been read above the hold-out gate.
    for binding in protocol["input_bindings"]:
        if digest(text_bytes(local(root, binding["path"]))) != binding["sha256"]:
            raise ValueError("C0 input binding changed: " + binding["path"])
    baseline_path = "data/processed/mxh_cv_trend_v4/nlp/snapshot_manifest.json"
    baseline_bindings = [b for b in protocol["input_bindings"] if b["path"] == baseline_path]
    if len(baseline_bindings) != 1 or inputs["v4_nlp"] != "data/processed/mxh_cv_trend_v4/nlp":
        raise ValueError("v4 comparator must be the exact C0 pinned H7")
    if local(root, inputs["candidate_nlp"]) == local(root, inputs["v4_nlp"]):
        raise ValueError("Candidate cannot substitute the v4 comparator")
    candidate_cfg = json.loads(local(root, inputs["candidate_config"]).read_bytes())
    inference_path = candidate_cfg["inference_config_path"]
    if split == "holdout" and inference_path != lock["inference_config"]:
        raise ValueError("Candidate inference config differs from C2")
    selected = verify_sample_files(local(root, inputs["preflight_dir"]), local(root, inputs["sampling_dir"]),
                                   local(root, inputs["exposure_receipt"]))
    selected = [r for r in selected if r["split"] == split]
    target_path = inputs["dictionary"]
    if split == "holdout" and target_path != "config/a_trend_dictionary_v5.json":
        raise ValueError("Holdout must use the C2 locked target dictionary")
    dictionary = json.loads(local(root, target_path).read_bytes())
    targets = {r["id"]: label for group, label in (("tasks", "Task"), ("methods", "Method"), ("datasets", "Dataset"))
               for r in dictionary[group]}
    ids = {r["paper_id"] for r in selected}
    text_rows = [r for r in read_rows(local(root, inputs["texts"])) if r["paper_id"] in ids]
    texts = {(r["field_name"], r["paper_id"]): r for r in text_rows}
    if len(texts) != len(text_rows) or set(texts) != {(f, pid) for pid in ids for f in ("title", "abstract")}:
        raise ValueError("Missing/duplicate selected title+abstract text")
    by_id = {r["paper_id"]: r for r in selected}
    for row in text_rows:
        value = row["normalized_text"]
        validate_span(dict(row, start_char=0, end_char=len(value), evidence_text=value), by_id, texts)
    gold = read_rows(local(root, inputs["gold"]))
    for row in gold:
        for key in ("start_char", "end_char"):
            if isinstance(row[key], str):
                row[key] = int(row[key])
    validate_annotations(gold, selected, texts, targets, "AB")
    review = read_rows(local(root, inputs["review_status"]))
    populations = {(r["venue_edition"], r["v4_has_topic"]): r["N_h"] for r in protocol["strata"]}
    reports, manifests = {}, {}
    for version in ("v4", "candidate"):
        predictions, manifest = h7_predictions(root, inputs[version + "_nlp"], selected, texts,
            "config/a_slm_inference_v1.json" if version == "v4" else inference_path,
            inputs["candidate_config"] if version == "candidate" else None,
            target_path if version == "candidate" else None)
        reports[version] = evaluate(selected, gold, predictions, populations,
                                    target_entities=targets, review_status=review)
        manifests[version] = dict(snapshot_id=manifest["snapshot_id"], manifest_sha256=digest(local(
            root, inputs[version + "_nlp"] + "/snapshot_manifest.json").read_bytes()))
    baseline_manifest = json.loads(local(root, "data/processed/mxh_cv_trend_v4/nlp/snapshot_manifest.json").read_bytes())
    if manifests["v4"]["snapshot_id"] != baseline_manifest["snapshot_id"]:
        raise ValueError("v4 comparator does not match baseline H7 snapshot")
    bindings = {name: dict(path=inputs[name], sha256=digest(local(root, inputs[name]).read_bytes()))
                for name in ("dictionary", "texts", "gold", "review_status", "exposure_receipt")}
    return dict(version="topic-coverage-evaluation-v1", split=split, snapshot_id=protocol["snapshot_id"],
                reports=reports, manifests=manifests, input_bindings=bindings,
                holdout_opened=split == "holdout", candidate_lock=candidate_lock,
                official_quality_claim=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("preflight", help="A: inventory/hash/exclusions only; no real sample selection")
    p.add_argument("--config", default=CONFIG)
    p.add_argument("--output-dir", required=True)
    p = sub.add_parser("evaluate", help="compare two H7 exports on supplied adjudicated gold; C2 gate for holdout")
    p.add_argument("--request", required=True, help="metadata-only JSON; see docs/TOPIC_COVERAGE_A.md")
    p.add_argument("--output-dir", required=True)
    for command in ("sample", "verify-sample", "discovery-ids"):
        p = sub.add_parser(command)
        p.add_argument("--preflight-dir", required=True)
        p.add_argument("--exposure-receipt", required=True)
        p.add_argument("--sampling-dir", required=True)
        if command == "discovery-ids":
            p.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    if args.command == "preflight":
        outputs = preflight(ROOT, args.config)
        publish_new(local(ROOT, args.output_dir), outputs)
        protocol = json.loads(outputs["protocol.json"])
        print(json.dumps({k: protocol[k] for k in ("status", "inventory_papers", "excluded_papers",
                                                  "eligible_papers", "sample_selected", "holdout_content_opened")}, indent=2))
    elif args.command == "evaluate":
        request = json.loads(local(ROOT, args.request).read_bytes())
        result = evaluate_files(ROOT, split=request["split"], candidate_lock=request.get("candidate_lock"), inputs=request)
        publish_new(local(ROOT, args.output_dir), {"evaluation.json": json_bytes(result)})
        print(json.dumps(dict(split=result["split"], papers=result["reports"]["v4"]["papers"],
                              official_quality_claim=False)))
    elif args.command == "sample":
        outputs = sample_files(local(ROOT, args.preflight_dir), local(ROOT, args.exposure_receipt))
        publish_new(local(ROOT, args.sampling_dir), outputs)
        print(json.dumps(json.loads(outputs["sampling_manifest.json"])["counts"], indent=2))
    else:
        selected = verify_sample_files(local(ROOT, args.preflight_dir), local(ROOT, args.sampling_dir),
                                       local(ROOT, args.exposure_receipt))
        if args.command == "discovery-ids":
            protocol, _, inventory, excluded = load_preflight(local(ROOT, args.preflight_dir))
            allowed = discovery_ids(inventory, selected, excluded, protocol["seed"])
            publish_new(local(ROOT, args.output_dir), {"allowed_discovery_ids.csv": csv_bytes(
                [dict(paper_id=pid) for pid in allowed], ["paper_id"])})
            print(json.dumps(dict(allowed_papers=len(allowed), holdout_content_opened=False)))
        else:
            print(json.dumps(dict(replay_matches=True, papers=len(selected), holdout_content_opened=False)))


if __name__ == "__main__":
    main()
