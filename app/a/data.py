"""Verified inputs and pure projections for A's trend/topic pages."""
import csv
import hashlib
import json
import math
import os
from collections import defaultdict
from pathlib import Path

from app.lib.release import active_release
from src.clean.text import sha256
from src.collect.common import within
from src.graph.load_neo4j import content_hash, read_snapshot
from src.trend.inputs import validate_receipt
from src.trend.query_reference import QueryGraph, TOPIC_TYPES, normalized_rows

ROOT = Path(__file__).resolve().parents[2]
CONFIG = active_release(ROOT)["a_pages"]
INTS = {"x", "n", "selected_count", "text_count", "nlp_success_count", "x_before", "n_before", "x_after", "n_after",
        "bh_family_size", "x_left", "n_left", "x_right", "n_right"}
FLOATS = {"share", "wilson95_low", "wilson95_high", "analyzable_fraction", "share_before", "share_after", "delta_pp",
          "p_value", "q_value", "share_left", "share_right", "text_coverage_gap_pp"}
BOOLS = {"gate_passed", "thresholds_met", "is_candidate"}


class DataError(ValueError):
    pass


def checked(root, path, expected, lf=False):
    body = within(root, path).read_bytes()
    if sha256(body.replace(b"\r\n", b"\n") if lf else body) != expected:
        raise DataError("Dữ liệu khác hash đã khóa: " + path)
    return body


def config_path(root=ROOT):
    return active_release(root)["a_pages"]


def config(root=ROOT):
    return json.loads(within(root, config_path(root)).read_text("utf-8"))


def signature(root=ROOT, graph=False):
    """Invalidate UI caches when any bound source size/mtime or manifest changes."""
    cfg = config(root)
    paths = {config_path(root), "config/active_release.json", cfg["metrics_manifest"], cfg["query_manifest"], cfg["graph_manifest"]}
    for key in ("metrics_manifest", "query_manifest"):
        path = within(root, cfg[key])
        if path.is_file():
            manifest = json.loads(path.read_text("utf-8"))
            if graph or key == "metrics_manifest":
                paths.update(manifest.get("sources", {}))
            paths.update((path.parent / f["path"]).relative_to(root).as_posix() for f in manifest.get("files", []))
    if graph:
        paths.update(cfg[key] for key in ("h9_summary", "h9_members", "h12_manifest", "h12_similar"))
    result = []
    for name in sorted(paths):
        path = within(root, name)
        stat = path.stat() if path.is_file() else None
        result.append((name, stat.st_size if stat else None, stat.st_mtime_ns if stat else None))
    return sha256(json.dumps(result).encode())


def read_table(body):
    import io
    rows = list(csv.DictReader(io.StringIO(body.decode("utf-8-sig"), newline="")))
    for row in rows:
        for key, value in list(row.items()):
            if key in INTS | FLOATS:
                row[key] = None if value == "" else (int(value) if key in INTS else float(value))
                if isinstance(row[key], float) and not math.isfinite(row[key]):
                    raise DataError("Giá trị số không hữu hạn")
            elif key in BOOLS:
                if value not in ("True", "False"):
                    raise DataError("Boolean không đúng giao ước")
                row[key] = value == "True"
            elif key in ("reasons", "coverage_reasons"):
                row[key] = json.loads(value)
    return rows


def load_metrics(root=ROOT):
    cfg = config(root)
    manifest = json.loads(checked(root, cfg["metrics_manifest"], cfg["metrics_manifest_sha256"]))
    if (manifest["snapshot_id"], manifest["content_sha256"]) != (cfg["snapshot_id"], cfg["content_sha256"]):
        raise DataError("Bảng xu hướng thuộc snapshot khác")
    metric_cfg = json.loads(checked(root, manifest["config_path"], manifest["config_sha256"]))
    sources = manifest["sources"]
    h8 = json.loads(checked(root, cfg["graph_manifest"], sources[cfg["graph_manifest"]]))
    receipt = json.loads(checked(root, metric_cfg["lock_report"], metric_cfg["lock_report_sha256"]))
    checked(root, metric_cfg["h7_manifest"], metric_cfg["h7_manifest_sha256"])
    validate_receipt(receipt, h8, cfg["content_sha256"], cfg["project_id"])
    folder = within(root, cfg["metrics_manifest"]).parent
    tables, summary = {}, None
    for entry in manifest["files"]:
        path = within(folder, entry["path"])
        body = checked(root, path.relative_to(root).as_posix(), entry["sha256"])
        if path.suffix == ".csv":
            rows = read_table(body)
            if len(rows) != entry["record_count"] or any(r["snapshot_id"] != cfg["snapshot_id"] for r in rows):
                raise DataError("Bảng xu hướng không đúng số dòng/snapshot")
            tables[path.stem] = rows
        elif path.name == "summary.json":
            summary = json.loads(body)
    if summary is None or summary["snapshot_id"] != cfg["snapshot_id"]:
        raise DataError("Thiếu summary đúng snapshot")
    return dict(config=cfg, metrics_config=metric_cfg, tables=tables, summary=summary)


def load_graph(root=ROOT):
    cfg = config(root)
    manifest = json.loads(checked(root, cfg["query_manifest"], cfg["query_manifest_sha256"]))
    if (manifest["snapshot_id"], manifest["content_sha256"]) != (cfg["snapshot_id"], cfg["content_sha256"]):
        raise DataError("Giao ước truy vấn thuộc snapshot khác")
    normalized = set(manifest["lf_normalized_sources"])
    for path, digest in manifest["sources"].items():
        checked(root, path, digest, path in normalized)
    _, nodes, edges = read_snapshot(within(root, cfg["graph_manifest"]).parent, cfg["project_id"])
    if content_hash(nodes, edges) != cfg["content_sha256"]:
        raise DataError("Nội dung H8 không khớp bản đã khóa")
    return QueryGraph(nodes, edges, cfg["project_id"], cfg["snapshot_id"])


def filter_topics(rows, kind="all", search="", limit=None, sort_key=None):
    search = search.strip().casefold()
    result = [r for r in rows if (kind == "all" or r["topic_type"] == kind)
              and (not search or search in (r["topic_name"] + " " + r["topic_id"]).casefold())]
    if sort_key:
        result.sort(key=sort_key)
    return result[:limit] if limit is not None else result


def topic_share(bundle, tid, edition):
    rows = [r for r in bundle["tables"]["topic_share"] if r["topic_id"] == tid and (edition is None or r["edition"] == edition)]
    x, n, selected = (sum(r[key] for r in rows) for key in ("x", "n", "selected_count"))
    return dict(x=x, n=n, selected_count=selected, share=x / n if n else None)


def bound_queries(root, graph, topic_id, edition, limit, source="snapshot"):
    cfg = config(root)
    query_cfg = json.loads(within(root, cfg["query_config"]).read_text("utf-8"))
    metric_cfg = json.loads(within(root, query_cfg["metrics_config"]).read_text("utf-8"))
    params = graph.parameters(topic_id, edition, limit, metric_cfg["selection_locks"])
    expected = {kind: graph.expected(kind, params) for kind in ("Q1", "Q3")}
    if source == "snapshot":
        return expected
    if source != "neo4j":
        raise DataError("Nguồn truy vấn không hợp lệ")
    try:
        from src.trend.query_check import db_binding, http_rows, template
        http = os.environ.get("A_PAGES_NEO4J_HTTP")
        if http:
            password = os.environ.get("NEO4J_PASSWORD")
            auth = (os.environ.get("NEO4J_USER", "neo4j"), password) if password else None
            db_binding(http, graph, cfg["content_sha256"], auth)
            observed = {kind: http_rows(http, template(root, query_cfg, kind), params, auth)[1] for kind in expected}
        else:
            from neo4j import GraphDatabase, Query, READ_ACCESS
            from src.graph.load_neo4j import credentials
            from src.integration.neo4j import db_records, compare_records
            uri, user, password = credentials()
            m, ns, es = read_snapshot(within(root, cfg["graph_manifest"]).parent, cfg["project_id"])
            with GraphDatabase.driver(uri, auth=(user, password), connection_timeout=3,
                                      connection_acquisition_timeout=5, max_transaction_retry_time=0) as driver:
                with driver.session(database="neo4j", default_access_mode=READ_ACCESS) as session:
                    compare_records(m, ns, es, *db_records(session, cfg["project_id"]))
                    observed = {kind: [r.data() for r in session.run(Query(template(root, query_cfg, kind), timeout=20), **params)]
                                for kind in expected}
        if any(normalized_rows(observed[kind]) != normalized_rows(expected[kind]) for kind in expected):
            raise DataError("Kết quả Neo4j khác bản H8 đã khóa")
        return observed
    except Exception as error:
        raise DataError("Không thể xác nhận kết nối và dữ liệu Neo4j. Kiểm tra DB đúng H8 hoặc chọn bản lưu đã khóa.") from error


def paper_graph(graph, pid, tid, max_authors=20, max_nodes=80):
    """Only actual directed edges; truncation affects rendering, never counts."""
    if pid not in graph.nodes or tid not in graph.nodes or max_nodes < 2 or max_authors < 1:
        raise DataError("Giới hạn/nút đồ thị con không hợp lệ")
    node_ids = {pid, tid}
    edges = {}
    for kind in TOPIC_TYPES.values():
        for edge in graph.outgoing[pid, kind]:
            if edge["dst"] == tid:
                edges[edge["edge_id"]] = edge
    all_authors = sorted(graph.incoming[pid, "AUTHORED"], key=lambda e: (e["src"], e["edge_id"]))
    author_ids = sorted({e["src"] for e in all_authors})[:max_authors]
    for au in all_authors:
        if au["src"] not in author_ids or pid not in au.get("paper_ids", []):
            continue
        if au["src"] not in node_ids and len(node_ids) >= max_nodes:
            continue
        node_ids.add(au["src"])
        edges[au["edge_id"]] = au
        for af in sorted(graph.outgoing[au["src"], "AFFILIATED_WITH"], key=lambda e: e["dst"]):
            if pid not in af.get("paper_ids", []) or (af["dst"] not in node_ids and len(node_ids) >= max_nodes):
                continue
            node_ids.add(af["dst"])
            edges[af["edge_id"]] = af
            for bi in graph.outgoing[af["dst"], "BASED_IN"]:
                if bi["dst"] in node_ids or len(node_ids) < max_nodes:
                    node_ids.add(bi["dst"])
                    edges[bi["edge_id"]] = bi
    records = [dict(graph.nodes[nid]) for nid in sorted(node_ids) if nid in graph.nodes]
    records += [dict(source=e["src"], target=e["dst"], type=e["type"]) for _, e in sorted(edges.items())
                if e["src"] in node_ids and e["dst"] in node_ids]
    return records, dict(authors_shown=sum(nid in node_ids for nid in author_ids), authors_total=len({e["src"] for e in all_authors}), nodes=len(node_ids))


def topic_subgraph(graph, tid, paper_ids, institution_ids=None, country_ids=None, max_nodes=80):
    """Directed subgraph of a topic, optionally limited to given institutions or to papers linking all given countries."""
    if tid not in graph.nodes or max_nodes < 2:
        raise DataError("Giới hạn/nút đồ thị con không hợp lệ")
    node_ids, edges = {tid}, {}
    inst, countries = set(institution_ids or ()), set(country_ids or ())
    papers = sorted({pid for pid in paper_ids if pid in graph.nodes})

    def add(chains):
        needed = {n for e in chains for n in (e["src"], e["dst"])} - node_ids
        if len(node_ids) + len(needed) > max_nodes:
            return
        node_ids.update(needed)
        edges.update((e["edge_id"], e) for e in chains)

    for pid in papers:
        topic_edges = [e for kind in TOPIC_TYPES.values() for e in graph.outgoing[pid, kind] if e["dst"] == tid]
        if not (inst or countries):
            add(topic_edges)
            continue
        chains = {}  # key (institution or country) -> edges linking the paper to it
        for au in sorted(graph.incoming[pid, "AUTHORED"], key=lambda e: (e["src"], e["edge_id"])):
            if pid not in (au.get("paper_ids") or []):
                continue
            for af in sorted(graph.outgoing[au["src"], "AFFILIATED_WITH"], key=lambda e: (e["dst"], e["edge_id"])):
                if pid not in (af.get("paper_ids") or []):
                    continue
                if inst:
                    if af["dst"] in inst:
                        chains.setdefault(af["dst"], []).append([au, af, *graph.outgoing[af["dst"], "BASED_IN"]])
                else:
                    for bi in graph.outgoing[af["dst"], "BASED_IN"]:
                        if bi["dst"] in countries:
                            chains.setdefault(bi["dst"], []).append([au, af, bi])
        if inst and not chains or countries and set(chains) != countries:
            continue
        add(topic_edges)
        for group in chains.values():
            for chain in group:
                add(chain)
    records = [dict(graph.nodes[nid]) for nid in sorted(node_ids) if nid in graph.nodes]
    records += [dict(source=e["src"], target=e["dst"], type=e["type"]) for _, e in sorted(edges.items())
                if e["src"] in node_ids and e["dst"] in node_ids]
    return records, dict(nodes=len(node_ids), papers_shown=sum(pid in node_ids for pid in papers), papers_total=len(papers))


def evidence(root, pid, evidence_ids):
    folder = within(root, config(root)["graph_manifest"]).parent
    wanted = set(evidence_ids)
    rows = []
    with (folder / "evidence.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            if row["evidence_id"] in wanted and row.get("paper_id") == pid:
                rows.append(row)
    source_ids = {r.get("source_record_id") for r in rows}
    sources = {}
    with (folder / "source_records.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            if row["source_record_id"] in source_ids:
                sources[row["source_record_id"]] = row
    return [dict(row, source_url=sources.get(row.get("source_record_id"), {}).get("url")) for row in sorted(rows, key=lambda r: r["evidence_id"])]


def related_groups(root, graph, tid, edition):
    cfg = config(root)
    summary_path, members_path = within(root, cfg["h9_summary"]), within(root, cfg["h9_members"])
    if not summary_path.exists() or not members_path.exists():
        return "missing", []
    try:
        summary = json.loads(summary_path.read_text("utf-8"))["snapshot"]
        if (summary.get("project_id"), summary.get("snapshot_id"), summary.get("content_hash")) != (cfg["project_id"], cfg["snapshot_id"], cfg["content_sha256"]):
            return "mismatch", []
        with members_path.open(encoding="utf-8-sig", newline="") as stream:
            members = list(csv.DictReader(stream))
        authors = {nid for nid, p in graph.nodes.items() if p["label"] == "Author"}
        mapping = {r["author_id"]: r["community_id"] for r in members}
        if len(mapping) != len(members) or set(mapping) != authors or any(not value for value in mapping.values()):
            return "invalid", []
        all_papers, topic_papers = defaultdict(set), defaultdict(set)
        topic_ids = set(graph.paper_sources(tid, edition)[1])
        for pid, p in graph.nodes.items():
            if p["label"] != "Paper" or p.get("scope") != "core" or edition not in (None, p.get("conference", "") + str(p.get("conference_year", ""))):
                continue
            for edge in graph.incoming[pid, "AUTHORED"]:
                if edge["src"] in mapping and pid in edge.get("paper_ids", []):
                    cid = mapping[edge["src"]]
                    all_papers[cid].add(pid)
                    if pid in topic_ids:
                        topic_papers[cid].add(pid)
        rows = [dict(community_id=cid, n_topic_papers=len(ids), n_group_papers=len(all_papers[cid]),
                     share=len(ids) / len(all_papers[cid])) for cid, ids in topic_papers.items()]
        return "ready", sorted(rows, key=lambda r: (-r["n_topic_papers"], r["community_id"]))
    except (ValueError, KeyError, OSError):
        return "invalid", []


def similar_topics(root, graph, tid):
    cfg = config(root)
    meta = within(root, cfg["h12_manifest"])
    if not meta.exists():
        return "missing", []
    try:
        manifest = json.loads(meta.read_text("utf-8"))
        if (manifest.get("snapshot_id"), manifest.get("content_sha256")) != (cfg["snapshot_id"], cfg["content_sha256"]):
            return "mismatch", []
        entries = [entry for entry in manifest["files"] if Path(entry["path"]).name == "similar_topics.csv"]
        if len(entries) != 1:
            return "invalid", []
        rows = read_table(checked(root, cfg["h12_similar"], entries[0]["sha256"]))
        output, seen, ranks = [], set(), set()
        for row in rows:
            a, b = row["topic_id"], row["similar_topic_id"]
            score, rank = float(row["cosine"]), int(row["rank"])
            if (a == b or a not in graph.nodes or b not in graph.nodes or graph.nodes[a]["label"] not in TOPIC_TYPES
                    or graph.nodes[b]["label"] not in TOPIC_TYPES or not math.isfinite(score) or not -1 <= score <= 1
                    or not 1 <= rank <= 5 or (a, b) in seen or (a, rank) in ranks):
                return "invalid", []
            seen.add((a, b))
            ranks.add((a, rank))
            if a == tid:
                output.append(dict(topic_id=b, topic_name=graph.nodes[b]["name"], rank=rank, cosine=score))
        return "ready", sorted(output, key=lambda r: (r["rank"], r["topic_id"]))[:5]
    except (ValueError, KeyError, OSError):
        return "invalid", []
