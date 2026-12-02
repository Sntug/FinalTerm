import csv
import hashlib
import json
import statistics
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

import networkx as nx

from src.embed import embed
from src.trend.query_reference import normalized_rows

from . import sna
from .load import ROOT

OUT = ROOT / "outputs/trend/sna/runtime_h8.json"
SNA_STEPS = ("load_snapshot", "ordered_graph", "components", "communities", "core_authors", "core_numbers",
             "group_ranking", "distances", "small_world", "ranked_table", "coverage", "cites", "write_csv")
EMBED_STEPS = ("read_graph", "fastrp", "nearest", "project_2d", "write_csv")
Q1B = ROOT / "queries/trend_q1b.cypher"
Q1B_LIMIT = 8
Q1B_REPEATS = 5
A_CONFIG = ROOT / "config/a_trend_queries_v1.json"
SNA_CONFIG = "config/trend_sna.json"
EMBED_CONFIG = "config/b_embed.json"
SNA_CODE = ("src/analysis/__init__.py", "src/analysis/__main__.py", "src/analysis/analyze.py", "src/analysis/figures.py",
            "src/analysis/load.py", "src/analysis/sna.py", "src/analysis/runtime.py", "src/graph/load_neo4j.py",
            "handoff/mxh_contract_v2/contract_v2/__init__.py", "handoff/mxh_contract_v2/contract_v2/migrate.py",
            "handoff/mxh_contract_v2/contract_v2/model.py", "handoff/mxh_contract_v2/contract_v2/text.py")
EMBED_CODE = ("src/embed/__init__.py", "src/embed/embed.py", "src/analysis/runtime.py")
LIBRARIES = ("networkx", "numpy", "scipy", "umap-learn", "scikit-learn", "numba", "pynndescent", "neo4j")


class Timer:
    def __init__(self, module, names):
        self.seconds, self.calls, self.depth = defaultdict(float), defaultdict(int), 0
        for name in names:
            setattr(module, name, self.wrap(name, getattr(module, name)))

    def wrap(self, name, fn):
        def timed(*a, **k):
            if self.depth:
                return fn(*a, **k)
            self.depth, start = 1, time.perf_counter()
            try:
                return fn(*a, **k)
            finally:
                self.seconds[name] += time.perf_counter() - start
                self.calls[name] += 1
                self.depth = 0
        return timed

    def report(self, names, total):
        steps = {n: {"seconds": round(self.seconds[n], 3), "calls": self.calls[n]} for n in names}
        return {"steps": steps, "total_s": round(total, 3), "other_s": round(total - sum(self.seconds.values()), 3)}


def timed_run(module, names, call):
    timer = Timer(module, names)
    start = time.perf_counter()
    result = call()
    return result, timer.report(names, time.perf_counter() - start)


def sha256(path):
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def same_files(tmp, official):
    names = sorted(p.name for p in Path(tmp).iterdir())
    for name in names:
        assert (Path(tmp) / name).read_bytes() == (Path(official) / name).read_bytes(), f"khác byte: {official}/{name}"
    return {name: sha256(Path(official).relative_to(ROOT) / name) for name in names}


def timed_query(session, text, params):
    runs = []
    for _ in range(Q1B_REPEATS + 1):
        start = time.perf_counter()
        rows = [x.data() for x in session.run(text, **params)]
        runs.append(time.perf_counter() - start)
    return rows, {"median_s": round(statistics.median(runs[1:]), 3), "min_s": round(min(runs[1:]), 3),
                  "max_s": round(max(runs[1:]), 3), "repeats": Q1B_REPEATS}


def read_rows(name):
    with (ROOT / "outputs/trend/sna" / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def neo4j_timings(project_id):
    from neo4j import READ_ACCESS, GraphDatabase

    from src.graph.load_neo4j import credentials

    first = {}
    for r in read_rows("group_ranking.csv"):
        first.setdefault(r["venue_edition"], r)
    members = defaultdict(list)
    for r in read_rows("communities.csv"):
        members[r["community_id"]].append(r["author_id"])
    text = Q1B.read_text(encoding="utf-8")
    uri, user, password = credentials()
    out = {}
    with GraphDatabase.driver(uri, auth=(user, password)) as driver, \
            driver.session(database="neo4j", default_access_mode=READ_ACCESS) as session:
        for period, r in first.items():
            params = {"project_id": project_id, "author_ids": members[r["community_id"]], "core_author_id": r["core_author_id"],
                      "venue_edition": period, "limit": Q1B_LIMIT}
            rows, stats = timed_query(session, text, params)
            out[period] = {"community_id": r["community_id"], "author_ids": len(params["author_ids"]), "limit": Q1B_LIMIT,
                           "rows": len(rows), **stats}
        q1_q3 = q1_q3_timings(session)
        version = session.run("CALL dbms.components() YIELD name, versions RETURN name, versions").single().data()
    return out, q1_q3, f"{version['name']} {version['versions'][0]}"


def q1_q3_timings(session):
    config = json.loads(A_CONFIG.read_text(encoding="utf-8"))
    examples_path = Path(config["output_dir"]) / "examples.jsonl"
    examples = [json.loads(line) for line in (ROOT / examples_path).read_text(encoding="utf-8").splitlines() if line]
    out = {}
    for query, template in config["templates"].items():
        text = (ROOT / template).read_text(encoding="utf-8")
        cases = {}
        for example in (e for e in examples if e["query"] == query):
            rows, stats = timed_query(session, text, example["parameters"])
            if normalized_rows(rows) != normalized_rows(example["rows"]):
                raise AssertionError(f"{example['case_id']}: kết quả Neo4j khác đáp án mẫu H11")
            p = example["parameters"]
            cases[example["case_id"]] = {"topic_id": p["topic_id"], "venue_edition": p["venue_edition"], "limit": p["limit"],
                                         "rows": len(rows), "rows_match_example": True, **stats}
        out[query] = {"template": template, "template_sha256": sha256(template), "cases": cases}
    config_path = A_CONFIG.relative_to(ROOT).as_posix()
    out["config"] = {"path": config_path, "sha256": sha256(config_path)}
    out["examples"] = {"path": examples_path.as_posix(), "sha256": sha256(examples_path)}
    return out


def sysctl(key):
    return subprocess.run(["sysctl", "-n", key], capture_output=True, text=True).stdout.strip()


def main():
    cfg = json.loads(sna.CONFIG.read_text(encoding="utf-8"))
    econfig = embed.load_config()
    einput = ROOT / econfig["input_dir"]
    with tempfile.TemporaryDirectory() as tmp:
        sna_tmp, embed_tmp = Path(tmp) / "sna", Path(tmp) / "embed"
        summary, sna_time = timed_run(sna, SNA_STEPS, lambda: sna.run(cfg, sna_tmp))
        sna_files = same_files(sna_tmp, ROOT / cfg["out"])
        result, embed_time = timed_run(embed, EMBED_STEPS, lambda: embed.run(econfig, einput, embed_tmp))
        embed_files = same_files(embed_tmp, ROOT / econfig["output_dir"])
    info = summary["snapshot"]
    q1b, q1_q3, neo4j_version = neo4j_timings(info["project_id"])
    g, _ = sna.load_snapshot(ROOT / cfg["snapshot"])
    c, d = summary["coauthor"], summary["pagerank"]
    ids = [r for r in nx.get_node_attributes(g, "label").values()]

    report = {
        "environment": {
            "project_id": info["project_id"], "snapshot_id": info["snapshot_id"], "content_hash": info["content_hash"],
            "python": sys.version.split()[0], "libraries": {d: metadata.version(d) for d in LIBRARIES},
            "neo4j": neo4j_version, "cpu": sysctl("machdep.cpu.brand_string"), "ram_bytes": int(sysctl("hw.memsize")),
            "measured_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
        "input_sizes": {
            "h8_nodes": g.number_of_nodes(), "h8_edges": g.number_of_edges(),
            "h8_nodes_by_label": {k: ids.count(k) for k in sorted(set(ids))},
            "coauthor": {"nodes": c["nodes"], "edges": c["edges"]}, "lcc": {"nodes": c["lcc_nodes"], "edges": c["lcc_edges"]},
            "institution": {"nodes": d["institution_nodes"], "edges": d["institution_edges"]},
            "embed": {"nodes": result["nodes"], "edges": result["edges"], "topics": result["topics"]},
        },
        "sna": {**sna_time, "files": sna_files, "code": {p: sha256(p) for p in SNA_CODE},
                "config": {"path": SNA_CONFIG, "sha256": sha256(SNA_CONFIG)}},
        "embed": {**embed_time, "files": embed_files, "code": {p: sha256(p) for p in EMBED_CODE},
                  "config": {"path": EMBED_CONFIG, "sha256": sha256(EMBED_CONFIG)}},
        "q1b": q1b,
        "q1_q3": q1_q3,
        "notes": [
            "Mỗi bước đo thời gian bao gồm cả các hàm con được gọi bên trong; chỉ tính lời gọi ngoài cùng nên không đếm trùng.",
            "other_s là phần còn lại: ghi summary.json, tính các bảng nhỏ và phần chuẩn hoá không bọc.",
            "Kết quả của lần chạy đo giờ được ghi vào thư mục tạm và đã kiểm tra giống từng byte với file chính thức.",
            "Q1b: 1 lần chạy nóng trước, sau đó 5 lần đo; limit bằng giá trị mặc định của thanh trượt trong trang 2b_Nhom (8); nhóm là nhóm hạng 1 của từng kỳ.",
            "Q1 và Q3: tham số là 10 ví dụ của H11 (limit 10), 1 lần chạy nóng rồi 5 lần đo; số dòng trả về bằng đáp án mẫu của H11 (rows_match_example).",
        ],
    }
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(OUT)


if __name__ == "__main__":
    main()
