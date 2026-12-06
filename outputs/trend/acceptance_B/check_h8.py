import json, sys
from collections import Counter
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from src.graph.load_neo4j import credentials, content_hash, read_snapshot, LABELS
from src.graph.snapshot import recount
from neo4j import GraphDatabase

P = "mxh_cv_trend"
lock = json.loads((ROOT / "outputs/trend/snapshot_check.json").read_text())
conn = credentials()
manifest, nodes, rels = read_snapshot(ROOT / "data/processed/mxh_cv_trend/graph", P)
with GraphDatabase.driver(conn[0], auth=(conn[1], conn[2])) as d, d.session(database="neo4j", default_access_mode="READ") as s:
    db_nodes = [(next(l for l in r["labels"] if l in LABELS), r["props"]) for r in s.run(
        "MATCH (n) WHERE n.project_id=$p AND any(l IN labels(n) WHERE l IN $labels) RETURN labels(n) AS labels, properties(n) AS props", p=P, labels=list(LABELS))]
    db_rels = [(r["s"], r["t"], r["d"], r["props"]) for r in s.run(
        "MATCH (a)-[r]->(b) WHERE a.project_id=$p AND b.project_id=$p RETURN a.id AS s, type(r) AS t, b.id AS d, properties(r) AS props", p=P)]
    snap_ids = [r["sid"] for r in s.run("MATCH (n {project_id:$p}) RETURN DISTINCT n.snapshot_id AS sid", p=P)]
    projects = {r["p"]: r["c"] for r in s.run("MATCH (n) RETURN n.project_id AS p, count(*) AS c")}
    version = s.run("CALL dbms.components() YIELD name, versions RETURN name, versions[0] AS v").single()
rc = recount(conn, P)
h = content_hash(db_nodes, db_rels)
out = dict(project_id=P, neo4j=f"{version['name']} {version['v']}", bolt=conn[0], projects_in_db=projects,
           db_snapshot_ids=snap_ids, expected_snapshot_id=lock["snapshot_id"],
           db_content_sha256=h, csv_content_sha256=content_hash(nodes, rels), expected_content_sha256=lock["content_sha256"],
           recount=rc, expected_recount=lock["conditions"]["recount"]["manifest"])
out["pass"] = dict(snapshot_id=snap_ids == [lock["snapshot_id"]], content_hash=h == lock["content_sha256"] == out["csv_content_sha256"],
                   node_count=rc["node_count"] == 9141, edge_count=rc["edge_count"] == 39359,
                   counts_by_label=rc["counts_by_label"] == lock["conditions"]["recount"]["manifest"]["counts_by_label"],
                   counts_by_type=rc["counts_by_type"] == lock["conditions"]["recount"]["manifest"]["counts_by_type"])
print(json.dumps(out, indent=1, ensure_ascii=False))
