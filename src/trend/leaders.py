"""H10b M8/M9: byte-bound H9 + real H8, distinct papers, no inference/network."""
import argparse
import csv
import io
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from src.clean.text import canonical_json, sha256
from src.collect.common import REPO_ROOT, json_bytes, publish, record_bytes, within
from . import query_check
from .query_reference import TOPIC_TYPES

CONFIG = "config/a_topic_leaders_v1.json"
VERSION = "h10b-1.0.0"
CODE = ("src/trend/leaders.py", "src/trend/query_check.py", "src/trend/query_reference.py")
TYPES = ("Group", "Institution", "Author")
FIELDS = ("venue_edition", "topic_id", "topic_name", "topic_type", "leader_type", "leader_id", "leader_name",
          "community_id", "institution_id", "author_id", "n_papers", "n_leader_papers", "n_group_papers",
          "share", "rank", "first_observed_year", "first_observed_editions", "observation_note")
H9_FILES = {"communities.csv", "group_ranking.csv", "kcore.csv", "pagerank_author.csv",
            "pagerank_institution.csv", "summary.json"}


def checked(root, path, expected, sources):
    body = within(root, path).read_bytes()
    if sha256(body) != expected:
        raise ValueError("H10b input hash mismatch: " + str(path))
    sources[str(path)] = expected
    return body


def table(body):
    reader = csv.DictReader(io.StringIO(body.decode("utf-8-sig"), newline=""))
    if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise ValueError("Invalid H9 CSV header")
    result = list(reader)
    if any(set(r) != set(reader.fieldnames) or any(v is None for v in r.values()) for r in result):
        raise ValueError("Malformed H9 CSV")
    return result


def edition(node):
    return str(node["conference"]) + str(node["conference_year"])


def memberships(graph, h9):
    """Validate complete H9 coverage and recount every group/edition from H8."""
    authors = {a for a, p in graph.nodes.items() if p["label"] == "Author"}
    institutions = {a for a, p in graph.nodes.items() if p["label"] == "Institution"}
    rows = h9["communities.csv"]
    member = {r["author_id"]: r["community_id"] for r in rows}
    if len(rows) != len(member) or set(member) != authors or any(not c.strip() for c in member.values()):
        raise ValueError("H9 must contain every H8 author exactly once with a group")
    groups = defaultdict(set)
    for a, c in member.items():
        groups[c].add(a)
    core_rows = h9["kcore.csv"]
    if len(core_rows) != len(authors) or {r["author_id"] for r in core_rows} != authors:
        raise ValueError("H9 kcore author coverage differs from H8")
    cores = {}
    for row in core_rows:
        a = row["author_id"]
        if row["community_id"] != member[a] or row["is_community_core"] not in ("0", "1"):
            raise ValueError("H9 kcore membership is inconsistent")
        if row["is_community_core"] == "1":
            if member[a] in cores:
                raise ValueError("H9 group has multiple core authors")
            cores[member[a]] = a
    if set(cores) != set(groups):
        raise ValueError("H9 group is missing a core author")
    for name, key, wanted in (("pagerank_author.csv", "author_id", authors),
                              ("pagerank_institution.csv", "institution_id", institutions)):
        rs = h9[name]
        if len(rs) != len(wanted) or {r[key] for r in rs} != wanted:
            raise ValueError("H9 PageRank coverage differs from H8: " + name)
        if {int(r["rank"]) for r in rs} != set(range(1, len(rs) + 1)):
            raise ValueError("H9 PageRank rank is not a permutation")
        if any(not math.isfinite(float(r["pagerank"])) or float(r["pagerank"]) < 0 for r in rs):
            raise ValueError("Invalid H9 PageRank value")
    expected = defaultdict(lambda: (set(), set()))
    for pid, p in graph.nodes.items():
        if p["label"] != "Paper" or p.get("scope") != "core":
            continue
        for edge in graph.incoming[pid, "AUTHORED"]:
            a = edge["src"]
            if a not in authors or pid not in edge.get("paper_ids", []):
                raise ValueError("Invalid H8 authorship provenance")
            ps, active = expected[edition(p), member[a]]
            ps.add(pid)
            active.add(a)
    seen = set()
    for row in h9["group_ranking.csv"]:
        key = row["venue_edition"], row["community_id"]
        if key in seen or key not in expected:
            raise ValueError("H9 group ranking has duplicate or foreign rows")
        seen.add(key)
        ps, active = expected[key]
        if (int(row["n_papers"]), int(row["n_active_authors"]), row["core_author_id"]) != (len(ps), len(active), cores[key[1]]):
            raise ValueError("H9 group ranking does not match H8 distinct papers")
    if seen != set(expected):
        raise ValueError("H9 group ranking is incomplete")
    return member, groups, cores


def load(root, config_path=CONFIG):
    raw = within(root, config_path).read_bytes()
    cfg = json.loads(raw)
    if (cfg["version"] != VERSION or cfg["leader_types"] != list(TYPES)
            or cfg["ranking"] != ["n_papers descending", "leader_id ascending"]):
        raise ValueError("Unsupported H10b policy")
    sources = {config_path: sha256(raw)}
    query_cfg = json.loads(checked(root, cfg["query_config"], cfg["query_config_sha256"], sources))
    if cfg["query_config"] != query_check.CONFIG:
        raise ValueError("H10b expects the released H11 query contract")
    _, metrics_cfg, verified, graph = query_check.load(root)
    sources.update(verified["sources"])
    checked(root, query_cfg["metrics_manifest"], query_cfg["metrics_manifest_sha256"], sources)
    meta = json.loads(checked(root, cfg["h9_manifest"], cfg["h9_manifest_sha256"], sources))
    binding = graph.project_id, graph.snapshot_id, verified["content_sha256"]
    if (meta["project_id"], meta["snapshot_id"], meta["content_sha256"]) != binding:
        raise ValueError("H9 is not bound to the locked H8")
    folder = Path(cfg["h9_manifest"]).parent
    entries = meta["files"]
    if len(entries) != len(H9_FILES) or {e["path"] for e in entries} != H9_FILES:
        raise ValueError("H9 file inventory is incomplete or duplicated")
    h9 = {}
    for entry in entries:
        name = entry["path"]
        body = checked(root, (folder / name).as_posix(), entry["sha256"], sources)
        if len(body) != entry["bytes"]:
            raise ValueError("H9 byte count differs")
        h9[name] = table(body) if name.endswith(".csv") else json.loads(body)
        if "record_count" in entry and len(h9[name]) != entry["record_count"]:
            raise ValueError("H9 record count differs")
    snap = h9["summary.json"]["snapshot"]
    if ((snap["project_id"], snap["snapshot_id"], snap["content_hash"]) != binding
            or snap["path"] != str(Path(metrics_cfg["snapshot_manifest"]).parent).replace("\\", "/")):
        raise ValueError("H9 summary snapshot differs from H8")
    runtime = json.loads(checked(root, meta["runtime"]["path"], meta["runtime"]["sha256"], sources))
    env = runtime["environment"]
    if (env["project_id"], env["snapshot_id"], env["content_hash"]) != binding:
        raise ValueError("H9 runtime snapshot differs")
    if runtime["sna"]["files"] != {e["path"]: e["sha256"] for e in entries}:
        raise ValueError("H9 runtime output hashes differ")
    member, groups, cores = memberships(graph, h9)
    return cfg, verified, graph, member, groups, cores, sources, meta


def calculate(graph, eligible, member, groups, cores):
    """Attribute each eligible paper once per leader; affiliations remain paper-bound."""
    membership = {}
    for ed, ids in eligible.items():
        for pid in ids:
            if pid in membership or pid not in graph.nodes or edition(graph.nodes[pid]) != ed:
                raise ValueError("Overlapping or foreign eligible papers")
            membership[pid] = ed
    totals, attributed = defaultdict(set), defaultdict(lambda: defaultdict(list))
    topics = {tid: p for tid, p in graph.nodes.items() if p["label"] in TOPIC_TYPES}
    topic_papers = defaultdict(set)
    topic_edges = defaultdict(list)
    for tid, t in topics.items():
        for edge in graph.incoming[tid, TOPIC_TYPES[t["label"]]]:
            if edge["src"] in membership:
                topic_papers[tid].add(edge["src"])
                topic_edges[edge["src"], tid].append(edge)
    for pid in sorted(membership):
        ed = membership[pid]
        for au in graph.incoming[pid, "AUTHORED"]:
            a = au["src"]
            if a not in member or pid not in au.get("paper_ids", []):
                raise ValueError("Missing H9 author or invalid authorship")
            witness = dict(author_id=a, authored_edge_id=au["edge_id"])
            for kind, leader in (("Author", a), ("Group", member[a])):
                totals[ed, kind, leader].add(pid)
                attributed[ed, kind, leader][pid].append(witness)
            for af in graph.outgoing[a, "AFFILIATED_WITH"]:
                i = af["dst"]
                if pid not in af.get("paper_ids", []):
                    continue
                if graph.nodes[i]["label"] != "Institution":
                    raise ValueError("Invalid institution endpoint")
                totals[ed, "Institution", i].add(pid)
                attributed[ed, "Institution", i][pid].append(dict(witness, institution_id=i, affiliation_edge_id=af["edge_id"],
                                                               affiliation_source_origin=af.get("source_origin")))
    author_papers = defaultdict(set)
    affiliated_papers = defaultdict(set)
    for (period, kind, leader), ids in totals.items():
        if kind == "Author":
            author_papers[leader].update(ids)
        elif kind == "Institution":
            affiliated_papers[period].update(ids)
    rows, evidence, coverage = [], [], []
    for ed in sorted(eligible):
        for tid, topic in sorted(topics.items()):
            ids = topic_papers[tid] & set(eligible[ed])
            with_affiliation = ids & affiliated_papers[ed]
            coverage.append(dict(venue_edition=ed, topic_id=tid, n_topic_papers=len(ids),
                                 n_topic_papers_with_affiliation=len(with_affiliation),
                                 n_topic_papers_without_affiliation=len(ids - with_affiliation)))
            for kind in TYPES:
                candidates = []
                for (period, owner_kind, leader), all_papers in totals.items():
                    if period != ed or owner_kind != kind:
                        continue
                    found = ids & all_papers
                    if found:
                        candidates.append((leader, all_papers, found))
                candidates.sort(key=lambda r: (-len(r[2]), r[0]))
                for rank, (leader, all_papers, found) in enumerate(candidates, 1):
                    first = None
                    if kind == "Author":
                        seen = topic_papers[tid] & author_papers[leader]
                        year = min(graph.nodes[p]["conference_year"] for p in seen)
                        early = sorted(p for p in seen if graph.nodes[p]["conference_year"] == year)
                        editions = sorted({edition(graph.nodes[p]) for p in early})
                        first = dict(year=year, editions=editions, paper_ids=early,
                                     note="đã xuất hiện ở kỳ " + ", ".join(editions) + " trong mẫu")
                    name = leader if kind == "Group" else graph.nodes[leader]["name"]
                    rows.append(dict(venue_edition=ed, topic_id=tid, topic_name=topic["name"], topic_type=topic["label"],
                                     leader_type=kind, leader_id=leader, leader_name=name,
                                     community_id=leader if kind == "Group" else None,
                                     institution_id=leader if kind == "Institution" else None,
                                     author_id=leader if kind == "Author" else None,
                                     n_papers=len(found), n_leader_papers=len(all_papers),
                                     n_group_papers=len(all_papers) if kind == "Group" else None,
                                     share=len(found) / len(all_papers), rank=rank,
                                     first_observed_year=first["year"] if first else None,
                                     first_observed_editions=first["editions"] if first else None,
                                     observation_note=first["note"] if first else None))
                    sources = []
                    for pid in sorted(found):
                        edges = sorted(topic_edges[pid, tid], key=lambda e: e["edge_id"])
                        paths = {json.dumps(p, sort_keys=True): p for p in attributed[ed, kind, leader][pid]}
                        sources.append(dict(paper_id=pid, title=graph.nodes[pid]["name"], cvf_url=graph.nodes[pid].get("cvf_url"),
                                            topic_edge_ids=[e["edge_id"] for e in edges],
                                            evidence_ids=sorted({v for e in edges for v in e.get("evidence_ids", [])}),
                                            paths=[paths[k] for k in sorted(paths)]))
                    evidence.append(dict(venue_edition=ed, topic_id=tid, leader_type=kind, leader_id=leader,
                                         core_author_id=cores[leader] if kind == "Group" else None,
                                         paper_ids=sorted(found), denominator_paper_ids=sorted(all_papers),
                                         source_papers=sources, first_observed=first))
    return rows, evidence, coverage


def build(root, config_path=CONFIG):
    cfg, verified, graph, member, groups, cores, sources, h9 = load(root, config_path)
    eligible = {ed: info["eligible_ids"] for ed, info in verified["editions"].items()}
    rows, evidence, coverage = calculate(graph, eligible, member, groups, cores)
    summary = dict(version=VERSION, project_id=graph.project_id, snapshot_id=graph.snapshot_id,
                   content_sha256=verified["content_sha256"], authors=len(member), groups=len(groups),
                   row_count=len(rows), rows_by_type=dict(Counter(r["leader_type"] for r in rows)),
                   editions={ed: len(ids) for ed, ids in sorted(eligible.items())}, topic_coverage=coverage,
                   network_requests=0, model_calls=0,
                   limitations=["Fixed sample, accepted H8 topic edges and frozen NLP only; not a claim of correctness or research priority.",
                                "Groups are H9 coauthor communities, including singleton S groups, not verified laboratories.",
                                "Institution attribution requires paper-specific affiliation. Missing affiliation stays unknown.",
                                "Leader shares overlap across authors/groups/institutions and must not be summed to 100%.",
                                "Zero topic/leader counts are omitted; no evidence-ranked or statistically significant leader labels."])
    output = {"topic_leaders.csv": record_bytes("topic_leaders.csv", FIELDS, rows),
              "topic_leader_evidence.jsonl": b"".join((canonical_json(row) + "\n").encode("utf8") for row in evidence),
              "h10b_summary.json": json_bytes(summary)}
    sources.update({p: sha256(within(root, p).read_bytes().replace(b"\r\n", b"\n")) for p in CODE})
    manifest = dict(version=VERSION, project_id=graph.project_id, snapshot_id=graph.snapshot_id,
                    content_sha256=verified["content_sha256"], config_path=config_path,
                    config_sha256=sources[config_path], h9_code_commit=h9["code_commit"],
                    h9_manifest_sha256=cfg["h9_manifest_sha256"], lf_normalized_sources=sorted(set(CODE) | set(
                        json.loads(within(root, "outputs/trend/metrics/metrics_manifest.json").read_text("utf8"))["lf_normalized_sources"])),
                    sources=dict(sorted(sources.items())),
                    files=[dict(path=n, sha256=sha256(b), **({"record_count": len(rows)} if n != "h10b_summary.json" else {}))
                           for n, b in output.items()])
    output["topic_leaders_manifest.json"] = json_bytes(manifest)
    return cfg, output, summary


def run(root, mode, config_path=CONFIG, output_dir=None):
    if mode not in ("export", "verify"):
        raise ValueError("Expected export or verify")
    cfg, output, summary = build(root, config_path)
    folder = within(root, output_dir or cfg["output_dir"])
    if not folder.is_relative_to(within(root, "outputs/trend")) or folder == within(root, "outputs/trend"):
        raise ValueError("H10b output must be a subdirectory of outputs/trend")
    if mode == "export":
        publish({folder / name: body for name, body in output.items()})
    else:
        for name, body in output.items():
            if not (folder / name).is_file() or (folder / name).read_bytes() != body:
                raise ValueError("H10b replay mismatch: " + name)
    return dict(passed=True, mode=mode, snapshot_id=summary["snapshot_id"], rows=summary["row_count"],
                rows_by_type=summary["rows_by_type"], network_requests=0, model_calls=0,
                manifest_sha256=sha256(output["topic_leaders_manifest.json"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("export", "verify"))
    parser.add_argument("--config", default=CONFIG)
    parser.add_argument("--output-dir")
    args = parser.parse_args()
    try:
        result = run(REPO_ROOT, args.mode, args.config, args.output_dir)
    except (ValueError, KeyError, OSError) as error:
        parser.exit(1, str(error) + "\n")
    print(json.dumps(result, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
