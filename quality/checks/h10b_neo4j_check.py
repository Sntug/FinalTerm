"""Read-only H10b parity against an explicit loopback Neo4j copy of locked H8."""
import argparse
import csv
import io
import json
import time
from collections import defaultdict
from pathlib import Path

from src.clean.text import sha256
from src.collect.common import REPO_ROOT, json_bytes
from src.trend import leaders
from src.trend.query_check import db_binding, http_rows


def check(url, progress=None):
    root = REPO_ROOT
    leaders.run(root, "verify")
    cfg, verified, graph, member, groups, cores, _, _ = leaders.load(root)
    folder = root / cfg["output_dir"]
    meta = json.loads((folder / "topic_leaders_manifest.json").read_text("utf8"))
    bodies = {}
    for entry in meta["files"]:
        body = (folder / entry["path"]).read_bytes()
        if sha256(body) != entry["sha256"]:
            raise ValueError("H10b output hash mismatch")
        bodies[entry["path"]] = body
    proofs = [json.loads(line) for line in bodies["topic_leader_evidence.jsonl"].splitlines()]
    expected = {(r["leader_type"], r["leader_id"], r["venue_edition"], r["topic_id"]): set(r["paper_ids"]) for r in proofs}
    denominators = {(r["leader_type"], r["leader_id"], r["venue_edition"]): set(r["denominator_paper_ids"]) for r in proofs}
    before = db_binding(url, graph, verified["content_sha256"], None)
    eligible = sorted({p for info in verified["editions"].values() for p in info["eligible_ids"]})
    queries = {
        "Author": "MATCH (owner:Author {project_id:$p})-[au:AUTHORED]->(paper:Paper {project_id:$p}) "
                  "WHERE paper.id IN $eligible AND paper.id IN au.paper_ids ",
        "Institution": "MATCH (a:Author {project_id:$p})-[au:AUTHORED]->(paper:Paper {project_id:$p}), "
                       "(a)-[af:AFFILIATED_WITH]->(owner:Institution {project_id:$p}) "
                       "WHERE paper.id IN $eligible AND paper.id IN au.paper_ids AND paper.id IN af.paper_ids ",
    }
    matched, author_totals = {}, {}
    for kind, prefix in queries.items():
        params = dict(p=graph.project_id, eligible=eligible)
        _, totals = http_rows(url, prefix + "RETURN owner.id AS id, paper.conference + toString(paper.conference_year) AS edition, "
                            "collect(DISTINCT paper.id) AS papers", params)
        all_papers = {(r["id"], r["edition"]): set(r["papers"]) for r in totals}
        if kind == "Author":
            author_totals = all_papers
        _, facts = http_rows(url, prefix + "MATCH (paper)-[:STUDIES_TASK|USES_METHOD|EVALUATED_ON]->(topic) "
                           "RETURN owner.id AS id, paper.conference + toString(paper.conference_year) AS edition, "
                           "topic.id AS topic, collect(DISTINCT paper.id) AS papers", params)
        observed = {(kind, r["id"], r["edition"], r["topic"]): set(r["papers"]) for r in facts}
        if observed != {k: v for k, v in expected.items() if k[0] == kind}:
            raise ValueError(kind + " topic paper IDs differ from Cypher")
        if any(v != all_papers[k[1], k[2]] for k, v in denominators.items() if k[0] == kind):
            raise ValueError(kind + " denominator paper IDs differ from Cypher")
        matched[kind] = len(observed)
    for (kind, cid, ed), ids in denominators.items():
        if kind == "Group":
            actual = set().union(*(author_totals.get((a, ed), set()) for a in groups[cid]))
            if actual != ids:
                raise ValueError("Group denominator paper IDs differ from Cypher authorships")
    ranking = list(csv.DictReader(io.StringIO((root / "outputs/trend/sna/group_ranking.csv").read_text("utf-8-sig"))))
    text = (root / "queries/trend_q1b.cypher").read_text("utf8")
    observed = {}
    start = time.perf_counter()
    for count, item in enumerate(ranking, 1):
        cid, ed = item["community_id"], item["venue_edition"]
        _, results = http_rows(url, text, dict(project_id=graph.project_id, author_ids=sorted(groups[cid]),
                                               core_author_id=cores[cid], venue_edition=ed, limit=1000))
        for row in results:
            if row["n_group_papers"] != int(item["n_papers"]):
                raise ValueError("Q1b group denominator differs from H9")
            if row["topic_id"] is None:
                continue
            key = "Group", cid, ed, row["topic_id"]
            ids = {p["paper_id"] for p in row["source_papers"]}
            if row["n_topic_papers"] != len(ids) or key in observed:
                raise ValueError("Q1b counted duplicate source papers")
            observed[key] = ids
        if progress and count % 100 == 0:
            progress(f"Q1b/H10b parity: {count}/{len(ranking)} groups/editions")
    if observed != {k: v for k, v in expected.items() if k[0] == "Group"}:
        raise ValueError("Group topic paper IDs differ from Q1b")
    matched["Group"] = len(observed)
    after = db_binding(url, graph, verified["content_sha256"], None)
    return dict(passed=True, snapshot_id=graph.snapshot_id, content_sha256=before, content_unchanged=before == after,
                h10b_manifest_sha256=sha256((folder / "topic_leaders_manifest.json").read_bytes()),
                rows_checked=matched, q1b_group_edition_cases=len(ranking), q1b_seconds=round(time.perf_counter() - start, 3),
                comparison="Exact topic and denominator paper ID sets for all three leader types; all H9 group/edition cases through B Q1b.",
                model_calls=0, network_scope="Explicit loopback Neo4j only", limitation="A local parity check; does not replace B R1/R6 or audit/gold scores.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--http-url", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = check(args.http_url, lambda s: print(s, flush=True))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(json_bytes(result))
    print(json.dumps(result, ensure_ascii=True, indent=2))
