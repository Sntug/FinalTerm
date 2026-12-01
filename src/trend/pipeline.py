"""M1/M2/M4/M5 aggregation, publication and byte-for-byte offline replay."""
import json
import math
from collections import Counter, defaultdict

from src.clean.text import sha256
from src.collect.common import json_bytes, publish, record_bytes, within
from .inputs import load_inputs
from .stats import benjamini_hochberg, comparison_gate, fisher_two_sided, ratio, wilson

VERSION = "h10a-1.0.0"
TABLES = ("topic_share.csv", "topic_change.csv", "emerging.csv", "venue_gap_2025.csv", "comparability.csv")
CODE_PATHS = (
    "src/trend/__init__.py", "src/trend/__main__.py", "src/trend/inputs.py", "src/trend/pipeline.py", "src/trend/stats.py",
    "src/clean/text.py", "src/collect/common.py", "src/collect/contract.py", "src/collect/cvf.py", "src/collect/pilot.py",
    "src/graph/load_neo4j.py", "handoff/mxh_contract_v2/contract_v2/model.py", "handoff/mxh_contract_v2/contract_v2/text.py",
    "handoff/mxh_contract_v2/contract_v2/migrate.py",
)


def validate_config(cfg):
    if cfg["version"] != VERSION or cfg["project_id"] != "mxh_cv_trend":
        raise ValueError("Unsupported H10a config")
    for p in (cfg["alpha"], cfg["gate"]["min_text_coverage"], cfg["gate"]["min_nlp_success"],
              cfg["emerging"]["before_share_lt"], cfg["emerging"]["after_share_ge"]):
        if type(p) not in (int, float) or not math.isfinite(p) or not 0 <= p <= 1:
            raise ValueError("Threshold outside [0,1]")
    emerging = cfg["emerging"]
    gap = cfg["gate"]["max_text_coverage_gap_pp"]
    if not 0 <= gap <= 100 or type(emerging["after_count_ge"]) is not int or emerging["after_count_ge"] < 1:
        raise ValueError("Invalid count or coverage-gap threshold")
    ids = set()
    for pair in cfg["comparisons"]:
        before, after = pair["before"], pair["after"]
        if (before not in cfg["selection_locks"] or after not in cfg["selection_locks"]
                or before[:-4] != after[:-4] or int(before[-4:]) >= int(after[-4:]) or pair["pair_id"] in ids):
            raise ValueError("Expected distinct forward comparisons within a venue")
        ids.add(pair["pair_id"])
    gap_pair = cfg["venue_gap"]
    if (gap_pair["left"] not in cfg["selection_locks"] or gap_pair["right"] not in cfg["selection_locks"]
            or gap_pair["left"][-4:] != "2025" or gap_pair["right"][-4:] != "2025"):
        raise ValueError("M5 requires the two 2025 editions")


def calculate(data, cfg):
    """All topic types participate in BH before filtering; input order is immaterial."""
    topics, editions = data["topics"], data["editions"]
    membership = {}
    for edition, info in editions.items():
        for pid in info["eligible_ids"]:
            if pid in membership:
                raise ValueError("Paper counted in more than one edition")
            membership[pid] = edition
    counts = defaultdict(set)
    for pid, tid in data["links"]:
        if tid not in topics:
            raise ValueError("Unknown topic")
        if pid in membership:
            counts[membership[pid], tid].add(pid)
    tables = {name: [] for name in TABLES}
    shares = {}
    for edition in sorted(editions):
        info = editions[edition]
        n, selected = len(info["eligible_ids"]), info["selected_count"]
        for tid in sorted(topics):
            x = len(counts[edition, tid])
            lower, upper = wilson(x, n)
            row = dict(edition=edition, **topics[tid], x=x, n=n, selected_count=selected,
                       share=ratio(x, n), wilson95_low=lower, wilson95_high=upper,
                       analyzable_fraction=ratio(n, selected), text_count=info["text_count"], nlp_success_count=info["nlp_count"])
            tables["topic_share.csv"].append(row)
            shares[edition, tid] = row
    for pair in cfg["comparisons"]:
        before, after = pair["before"], pair["after"]
        passed, reasons, gap = comparison_gate(editions[before], editions[after], cfg["gate"])
        common = dict(pair_id=pair["pair_id"], priority=pair["priority"], before=before, after=after)
        gate = dict(**common, gate_passed=passed, reasons=reasons, text_coverage_gap_pp=gap,
                    bh_family_size=len(topics) if passed else 0)
        for side, edition in (("before", before), ("after", after)):
            info = editions[edition]
            gate.update({side + "_selected": info["selected_count"], side + "_n": len(info["eligible_ids"]),
                         side + "_text_count": info["text_count"], side + "_nlp_success_count": info["nlp_count"],
                         side + "_text_coverage": ratio(info["text_count"], info["selected_count"]),
                         side + "_nlp_success": ratio(info["nlp_count"], info["selected_count"]),
                         side + "_selection_verified": info["selection_verified"]})
        tables["comparability.csv"].append(gate)
        changes = []
        for tid in sorted(topics):
            a, b = shares[before, tid], shares[after, tid]
            delta = None if a["share"] is None or b["share"] is None else 100 * (b["share"] - a["share"])
            row = dict(**common, **topics[tid], x_before=a["x"], n_before=a["n"], share_before=a["share"],
                       x_after=b["x"], n_after=b["n"], share_after=b["share"], delta_pp=delta,
                       gate_passed=passed, reasons=reasons,
                       p_value=fisher_two_sided(a["x"], a["n"], b["x"], b["n"]) if passed else None,
                       q_value=None, bh_family_size=len(topics) if passed else 0, label="chỉ mô tả")
            changes.append(row)
            thresholds = cfg["emerging"]
            met = (a["share"] is not None and b["share"] is not None
                   and a["share"] < thresholds["before_share_lt"] and b["share"] >= thresholds["after_share_ge"]
                   and b["x"] >= thresholds["after_count_ge"])
            tables["emerging.csv"].append(dict(
                **{k: v for k, v in row.items() if k not in ("p_value", "q_value", "bh_family_size", "label")},
                thresholds_met=met, is_candidate=bool(passed and met),
                label="chỉ mô tả" if not passed else ("ứng viên mới nổi" if met else "không đạt ngưỡng mới nổi"),
                zero_before_note="chưa thấy trong mẫu kỳ trước" if a["x"] == 0 else ""))
        if passed:
            for row, q in zip(changes, benjamini_hochberg([r["p_value"] for r in changes])):
                row["q_value"] = q
                row["label"] = "chưa đủ bằng chứng"
                if q < cfg["alpha"] and row["delta_pp"] != 0:
                    row["label"] = "tăng có bằng chứng" if row["delta_pp"] > 0 else "giảm có bằng chứng"
        tables["topic_change.csv"].extend(changes)
    left, right = cfg["venue_gap"]["left"], cfg["venue_gap"]["right"]
    _, reasons, _ = comparison_gate(editions[left], editions[right], cfg["gate"])
    for tid in sorted(topics):
        a, b = shares[left, tid], shares[right, tid]
        tables["venue_gap_2025.csv"].append(dict(
            **topics[tid], left=left, right=right, x_left=a["x"], n_left=a["n"], share_left=a["share"],
            x_right=b["x"], n_right=b["n"], share_right=b["share"],
            delta_pp=None if a["share"] is None or b["share"] is None else 100 * (a["share"] - b["share"]),
            label="khác biệt mô tả giữa hội nghị", coverage_reasons=reasons))
    for rows in tables.values():
        for row in rows:
            row["snapshot_id"] = data["snapshot_id"]
    return tables


def build(root, config_path="config/trend_metrics.json"):
    cfg_bytes = within(root, config_path).read_bytes()
    cfg = json.loads(cfg_bytes)
    validate_config(cfg)
    data = load_inputs(root, cfg)
    tables = calculate(data, cfg)
    output = {name: record_bytes(name, list(rows[0]), rows) for name, rows in tables.items()}
    edition_summary = {}
    for edition, info in sorted(data["editions"].items()):
        with_topics = {pid for pid, _ in data["links"] if pid in info["eligible_ids"]}
        edition_summary[edition] = dict(
            **{k: v for k, v in info.items() if k != "eligible_ids"}, n=len(info["eligible_ids"]),
            papers_with_topic=len(with_topics), papers_without_topic=len(info["eligible_ids"]) - len(with_topics))
    summary = dict(version=VERSION, snapshot_id=data["snapshot_id"], content_sha256=data["content_sha256"],
                   config_sha256=sha256(cfg_bytes), network_requests=0, model_calls=0,
                   topic_count=len(data["topics"]), topic_counts=dict(sorted(Counter(t["topic_type"] for t in data["topics"].values()).items())),
                   nlp_edges=len(data["links"]), machines=data["machines"], editions=edition_summary,
                   row_counts={name: len(rows) for name, rows in tables.items()},
                   comparisons=[dict(pair_id=r["pair_id"], gate_passed=r["gate_passed"], reasons=r["reasons"], bh_family_size=r["bh_family_size"])
                                for r in tables["comparability.csv"]],
                   evidence_labels=dict(sorted(Counter(r["label"] for r in tables["topic_change.csv"]).items())),
                   emerging_candidates=sum(r["is_candidate"] for r in tables["emerging.csv"]),
                   limitations=["Fixed sample and abstract-only frozen NLP; not exhaustive conference/literature counts.",
                                "Wilson/Fisher/BH quantify sampling variation, not NLP error; official audit/test evaluation remains separate.",
                                "Topic universe is 121 accepted H8 nodes, not all 137 dictionary entries. No UI filtering before BH.",
                                cfg["materialization_note"]])
    output["summary.json"] = json_bytes(summary)
    sources = {**data["sources"], config_path: sha256(cfg_bytes)}
    for path in CODE_PATHS:
        sources[path] = sha256(within(root, path).read_bytes().replace(b"\r\n", b"\n"))
    for file in sorted((root / "config/contracts/v2").glob("*.json")):
        sources[file.relative_to(root).as_posix()] = sha256(file.read_bytes())
    manifest = dict(version=VERSION, project_id=cfg["project_id"], snapshot_id=data["snapshot_id"],
                    content_sha256=data["content_sha256"], config_path=config_path, config_sha256=sha256(cfg_bytes),
                    source_hashing="Byte-exact except listed Python source files and H3 policy/locks/registry_input files, hashed after CRLF-to-LF normalization; source files are never rewritten.",
                    lf_normalized_sources=sorted(set(CODE_PATHS) | {cfg["selection_policy"]} | set(cfg["selection_locks"].values())
                                                 | {json.loads(within(root, p).read_text('utf-8'))["registry_input"]
                                                    for p in cfg["selection_locks"].values()}),
                    sources=dict(sorted(sources.items())),
                    files=[dict(path=name, sha256=sha256(body), **({"record_count": len(tables[name])} if name in tables else {}))
                           for name, body in output.items()])
    output["metrics_manifest.json"] = json_bytes(manifest)
    return cfg, output, summary


def run(root, mode, config_path="config/trend_metrics.json", output_dir=None):
    if mode not in ("export", "verify"):
        raise ValueError("Expected export or verify")
    cfg, output, summary = build(root, config_path)
    folder = within(root, output_dir or cfg["output_dir"])
    if not folder.is_relative_to(within(root, "outputs/trend")) or folder == within(root, "outputs/trend"):
        raise ValueError("H10a output must be a subdirectory of outputs/trend")
    if mode == "export":
        publish({folder / name: body for name, body in output.items()})
    else:
        for name, body in output.items():
            if not (folder / name).is_file() or (folder / name).read_bytes() != body:
                raise ValueError("Deterministic replay mismatch: " + name)
    return dict(passed=True, mode=mode, deterministic_replay=mode == "verify", snapshot_id=summary["snapshot_id"],
                row_counts=summary["row_counts"], model_calls=0, network_requests=0,
                manifest_sha256=sha256(output["metrics_manifest.json"]))
