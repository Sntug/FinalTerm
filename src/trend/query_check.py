"""Publish H11 examples or compare read-only Cypher with an independent reference."""
import argparse
import base64
import json
import os
import re
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from src.clean.text import sha256
from src.collect.common import REPO_ROOT, json_bytes, publish, record_bytes, within
from src.graph.load_neo4j import content_hash, read_snapshot
from .inputs import load_inputs
from .query_reference import QueryGraph, TOPIC_TYPES, normalized_rows

CONFIG = "config/a_trend_queries_v1.json"
CODE = ("src/trend/query_check.py", "src/trend/query_reference.py")


def template(root, cfg, kind):
    if kind not in cfg["templates"]:
        raise ValueError("Expected Q1 or Q3")
    text = within(root, cfg["templates"][kind]).read_text("utf-8")
    code = re.sub(r"//[^\n]*", "", text)
    if set(re.findall(r"\$([A-Za-z_][A-Za-z0-9_]*)", code)) != set(cfg["parameters"]):
        raise ValueError("Template parameter contract mismatch")
    if re.search(r"\b(CREATE|MERGE|DELETE|DETACH|SET|REMOVE|DROP|LOAD|FOREACH|USE)\b", code, re.I):
        raise ValueError("H11 template must be read-only")
    return text


def load(root):
    cfg = json.loads(within(root, CONFIG).read_text("utf-8"))
    if cfg["version"] != "h11-a-1.0.0":
        raise ValueError("Unsupported H11 config")
    metric_bytes = within(root, cfg["metrics_config"]).read_bytes()
    if sha256(metric_bytes) != cfg["metrics_config_sha256"]:
        raise ValueError("H10a config changed")
    metrics = json.loads(metric_bytes)
    upstream_bytes = within(root, cfg["metrics_manifest"]).read_bytes()
    if sha256(upstream_bytes) != cfg["metrics_manifest_sha256"]:
        raise ValueError("H10a metrics manifest changed")
    upstream = json.loads(upstream_bytes)
    lf_sources = set(upstream["lf_normalized_sources"])
    for path, expected in upstream["sources"].items():
        data = within(root, path).read_bytes()
        actual = sha256(data.replace(b"\r\n", b"\n") if path in lf_sources else data)
        if actual != expected:
            raise ValueError("Upstream H10a source changed: " + path)
    metric_folder = within(root, cfg["metrics_manifest"]).parent
    for entry in upstream["files"]:
        if sha256(within(metric_folder, entry["path"]).read_bytes()) != entry["sha256"]:
            raise ValueError("Upstream H10a output changed: " + entry["path"])
    verified = load_inputs(root, metrics)
    verified["sources"].update(upstream["sources"])
    manifest, nodes, edges = read_snapshot(within(root, metrics["snapshot_manifest"]).parent, metrics["project_id"])
    graph = QueryGraph(nodes, edges, metrics["project_id"], manifest["snapshot_id"])
    for kind in cfg["templates"]:
        template(root, cfg, kind)
    return cfg, metrics, verified, graph


def example_cases(graph, editions):
    top = {}
    for label in TOPIC_TYPES:
        ids = [tid for tid, p in graph.nodes.items() if p["label"] == label]
        top[label] = min(ids, key=lambda tid: (-len(graph.paper_sources(tid, None)[1]), tid))
    zero_topic, zero_edition = next((tid, edition) for tid, p in sorted(graph.nodes.items()) if p["label"] in TOPIC_TYPES
                                   for edition in sorted(editions) if not graph.paper_sources(tid, edition)[1])
    task_name = graph.nodes[top["Task"]]["name"]
    specs = [
        ("q1_vi", "Q1", top["Task"], None, f"Tổ chức nào làm chủ đề {task_name} trong mẫu năm kỳ?"),
        ("q1_en", "Q1", top["Task"], None, f"Which institutions work on {task_name} in the five-edition sample?"),
        ("q3_vi", "Q3", top["Task"], "CVPR2025", f"Cặp quốc gia nào hợp tác về {task_name} ở CVPR 2025?"),
        ("q3_en", "Q3", top["Task"], "CVPR2025", f"Which country pairs collaborate on {task_name} at CVPR 2025?"),
        ("q1_method", "Q1", top["Method"], "CVPR2026", "Tổ chức nào làm phương pháp này ở CVPR 2026?"),
        ("q3_method", "Q3", top["Method"], None, "Cặp quốc gia nào có hai tác giả khác nhau cùng làm phương pháp này trong một bài?"),
        ("q1_dataset", "Q1", top["Dataset"], "ICCV2025", "Tổ chức nào có bài được đánh giá trên bộ dữ liệu này ở ICCV 2025?"),
        ("q3_dataset", "Q3", top["Dataset"], "ICCV2023", "Cặp quốc gia nào hợp tác trong các bài dùng bộ dữ liệu này ở ICCV 2023?"),
        ("q1_unknown", "Q1", "task:h11-no-such-topic", None, "Tổ chức nào làm chủ đề không có trong snapshot?"),
        ("q3_empty_edition", "Q3", zero_topic, zero_edition, "Chủ đề có trong snapshot nhưng không có bài trong kỳ này thì trả gì?"),
    ]
    return [dict(case_id=cid, query=kind, question=question,
                 parameters=graph.parameters(tid, edition, 10, editions)) for cid, kind, tid, edition, question in specs]


def build(root):
    cfg, metrics, verified, graph = load(root)
    cases = example_cases(graph, metrics["selection_locks"])
    rows = [dict(case, rows=graph.expected(case["query"], case["parameters"])) for case in cases]
    outputs = {"examples.jsonl": record_bytes("examples.jsonl", [], rows)}
    upstream = json.loads(within(root, cfg["metrics_manifest"]).read_text("utf-8"))
    sources = {path: value for path, value in verified["sources"].items()}
    normalized = set(upstream["lf_normalized_sources"])
    normalized.update(CODE)
    normalized.update(cfg["templates"].values())
    for path in (CONFIG, *CODE, *cfg["templates"].values(), cfg["metrics_manifest"]):
        data = within(root, path).read_bytes()
        sources[path] = sha256(data.replace(b"\r\n", b"\n") if path in normalized else data)
    manifest = dict(version=cfg["version"], snapshot_id=graph.snapshot_id, content_sha256=verified["content_sha256"],
                    metrics_config_sha256=cfg["metrics_config_sha256"], cases=len(rows),
                    source_hashing="Byte-exact except explicitly listed LF-normalized sources, as in H10a.",
                    lf_normalized_sources=sorted(normalized & set(sources)), sources=dict(sorted(sources.items())),
                    files=[dict(path=name, sha256=sha256(data), record_count=len(rows)) for name, data in outputs.items()],
                    limitation="Reference examples and Cypher parity checks do not grade graph/NLP correctness or complete R3/R4/RAG acceptance.")
    outputs["manifest.json"] = json_bytes(manifest)
    return cfg, graph, outputs


def run(root, mode):
    cfg, graph, outputs = build(root)
    folder = within(root, cfg["output_dir"])
    if mode == "export":
        publish({folder / name: data for name, data in outputs.items()})
    elif mode == "verify":
        for name, data in outputs.items():
            if not (folder / name).is_file() or (folder / name).read_bytes() != data:
                raise ValueError("H11 replay mismatch: " + name)
    else:
        raise ValueError("Expected export or verify")
    return dict(passed=True, mode=mode, snapshot_id=graph.snapshot_id, cases=10,
                manifest_sha256=sha256(outputs["manifest.json"]), network_requests=0, model_calls=0)


def http_rows(url, text, params=None, auth=None):
    parsed = urlsplit(url)
    if (parsed.scheme != "http" or parsed.hostname not in ("127.0.0.1", "localhost", "::1")
            or parsed.username or parsed.password or parsed.path not in ("", "/") or parsed.query or parsed.fragment):
        raise ValueError("Neo4j check requires an explicit local HTTP base URL")
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if auth:
        headers["Authorization"] = "Basic " + base64.b64encode((auth[0] + ":" + auth[1]).encode()).decode()
    body = json_bytes({"statements": [{"statement": text, "parameters": params or {}, "resultDataContents": ["row"]}]})
    request = urllib.request.Request(url.rstrip("/") + "/db/neo4j/tx/commit", headers=headers, data=body, method="POST")
    with urllib.request.urlopen(request, timeout=60) as response:
        payload = json.load(response)
    if payload.get("errors"):
        error = payload["errors"][0]
        raise ValueError(error["code"] + ": " + error["message"])
    result = payload["results"][0]
    return result["columns"], [dict(zip(result["columns"], entry["row"])) for entry in result["data"]]


def db_binding(url, graph, expected_hash, auth):
    _, ns = http_rows(url, "MATCH (n {project_id:$p}) RETURN labels(n) AS labels, properties(n) AS props", {"p": graph.project_id}, auth)
    _, es = http_rows(url, "MATCH (a)-[r]->(b) WHERE a.project_id=$p OR b.project_id=$p "
                        "RETURN a.id AS src, type(r) AS type, b.id AS dst, properties(r) AS props, a.project_id AS ap, b.project_id AS bp",
                      {"p": graph.project_id}, auth)
    if (any(len(n["labels"]) != 1 or n["props"].get("snapshot_id") != graph.snapshot_id for n in ns)
            or len({n["props"]["id"] for n in ns}) != len(ns)
            or any(e["ap"] != graph.project_id or e["bp"] != graph.project_id for e in es)):
        raise ValueError("Neo4j snapshot tags or project boundaries differ from H8")
    actual = content_hash([(n["labels"][0], n["props"]) for n in ns], [(e["src"], e["type"], e["dst"], e["props"]) for e in es])
    if actual != expected_hash:
        raise ValueError("Neo4j graph content does not match the locked H8")
    return actual


def check_neo4j(root, url, all_cases=False, progress=None):
    cfg, metrics, verified, graph = load(root)
    user, password = os.environ.get("NEO4J_USER"), os.environ.get("NEO4J_PASSWORD")
    auth = (user or "neo4j", password) if password else None
    before = db_binding(url, graph, verified["content_sha256"], auth)
    cases = example_cases(graph, metrics["selection_locks"])
    if all_cases:
        cases = [dict(case_id=f"{kind}:{tid}:{edition}", query=kind,
                      parameters=graph.parameters(tid, edition, 1000, metrics["selection_locks"]))
                 for tid, p in sorted(graph.nodes.items()) if p["label"] in TOPIC_TYPES
                 for edition in [None, *sorted(metrics["selection_locks"])] for kind in ("Q1", "Q3")] + cases
    timings, checked, source_papers = {"Q1": [], "Q3": []}, 0, 0
    for case in cases:
        kind, params = case["query"], case["parameters"]
        expected = graph.expected(kind, params)
        started = time.perf_counter()
        columns, observed = http_rows(url, template(root, cfg, kind), params, auth)
        timings[kind].append(time.perf_counter() - started)
        if columns != cfg["result_columns"][kind] or normalized_rows(observed) != normalized_rows(expected):
            raise ValueError("Cypher/reference mismatch: " + case["case_id"])
        checked += 1
        source_papers += sum(len(row["source_papers"]) for row in expected)
        if progress and checked % 100 == 0:
            progress(f"H11 parity: {checked}/{len(cases)} cases passed")
    after = db_binding(url, graph, verified["content_sha256"], auth)
    return dict(passed=True, snapshot_id=graph.snapshot_id, content_sha256=before, content_unchanged=before == after,
                cases_checked=checked, source_paper_rows_checked=source_papers, all_topics_editions=all_cases,
                query_runtime_seconds={kind: dict(calls=len(values), total=round(sum(values), 6), max=round(max(values), 6))
                                       for kind, values in timings.items()}, model_calls=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("export", "verify", "check-neo4j"))
    parser.add_argument("--http-url", help="explicit local Neo4j HTTP URL; reads only the locked H8")
    parser.add_argument("--all", action="store_true", help="check every topic x edition plus all-editions, for both queries")
    args = parser.parse_args()
    try:
        if args.mode == "check-neo4j":
            if not args.http_url:
                raise ValueError("check-neo4j requires --http-url")
            result = check_neo4j(REPO_ROOT, args.http_url, args.all, lambda message: print(message, flush=True))
        else:
            result = run(REPO_ROOT, args.mode)
    except (ValueError, KeyError, OSError) as error:
        parser.exit(1, str(error) + "\n")
    print(json.dumps(result, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
