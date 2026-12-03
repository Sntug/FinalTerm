"""Verify A's frozen RAG questions or evaluate A+B on the locked local H8."""
import argparse
import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

from src.clean.text import sha256
from src.collect.common import REPO_ROOT, json_bytes, within
from src.graph.load_neo4j import content_hash, credentials
from . import leaders

MANIFEST = "quality/rag/questions_A_manifest.json"
GROUPS = {"1-hop", "multi-hop", "aggregate", "empty"}
INTENTS = {"trend", "groups_for_topic", "group_topics", "org", "out_of_scope"}


def read_questions(path):
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]


def verify(root=REPO_ROOT):
    meta = json.loads(within(root, MANIFEST).read_text("utf8"))
    if meta["version"] != "rag-a-acceptance-1.0.0":
        raise ValueError("Unsupported RAG question pack")
    for path, info in meta["inputs"].items():
        body = within(root, path).read_bytes()
        if info.get("lf_normalized"):
            body = body.replace(b"\r\n", b"\n")
        if sha256(body) != info["sha256"]:
            raise ValueError("RAG acceptance input changed: " + path)
    h10b_path = "outputs/trend/metrics/topic_leaders_manifest.json"
    h10b = json.loads(within(root, h10b_path).read_text("utf8"))
    for entry in h10b["files"]:
        path = (Path(h10b_path).parent / entry["path"]).as_posix()
        if sha256(within(root, path).read_bytes()) != entry["sha256"]:
            raise ValueError("H10b output changed: " + path)
    a = read_questions(within(root, meta["questions_A"]))
    b = read_questions(within(root, meta["questions_B"]))
    if len(a) != 10 or len(b) != 10 or len({q["id"] for q in a + b}) != 20:
        raise ValueError("Need ten A and ten B cases with distinct IDs")
    if {q["id"] for q in a} != {f"A{i:02d}" for i in range(1, 11)}:
        raise ValueError("A question ID inventory changed")
    for q in a + b:
        if q["group"] not in GROUPS or q["lang"] not in ("vi", "en") or q["expected_intent"] not in INTENTS:
            raise ValueError("Invalid question category/language/intent")
        if not q["turns"] or any(not isinstance(t, str) or not t.strip() for t in q["turns"]):
            raise ValueError("Question turns must not be empty")
        for oracle in (q["oracle"], q.get("cypher_check", {})):
            code = oracle.get("cypher", "")
            if re.search(r"\b(CREATE|MERGE|DELETE|DETACH|SET|REMOVE|DROP|LOAD|FOREACH|USE)\b", code, re.I):
                raise ValueError("Acceptance Cypher must be read-only")
    for pair in {q["pair_id"] for q in a if q.get("pair_id")}:
        members = [q for q in a if q.get("pair_id") == pair]
        if len(members) != 2 or {q["lang"] for q in members} != {"vi", "en"} or members[0]["oracle"] != members[1]["oracle"]:
            raise ValueError("A bilingual pair does not share its oracle")
    cfg, verified, graph, member, groups, cores, sources, h9 = leaders.load(root)
    if (meta["snapshot_id"], meta["content_sha256"]) != (graph.snapshot_id, verified["content_sha256"]):
        raise ValueError("Question pack belongs to a different H8")
    return meta, a, b, graph, groups


def binding(session, graph, expected_hash):
    ns = [r.data() for r in session.run("MATCH (n {project_id:$p}) RETURN labels(n) AS labels, properties(n) AS props", p=graph.project_id)]
    es = [r.data() for r in session.run("MATCH (a)-[r]->(b) WHERE a.project_id=$p OR b.project_id=$p "
                                      "RETURN a.id AS src,type(r) AS type,b.id AS dst,properties(r) AS props,"
                                      "a.project_id AS ap,b.project_id AS bp", p=graph.project_id)]
    if (any(len(n["labels"]) != 1 or n["props"].get("snapshot_id") != graph.snapshot_id for n in ns)
            or any(e["ap"] != graph.project_id or e["bp"] != graph.project_id for e in es)):
        raise ValueError("Neo4j holds another snapshot or crosses project boundaries")
    actual = content_hash([(n["labels"][0], n["props"]) for n in ns],
                          [(e["src"], e["type"], e["dst"], e["props"]) for e in es])
    if actual != expected_hash:
        raise ValueError("Neo4j content differs from frozen H8")
    return actual


def evaluate(root=REPO_ROOT, out_dir="outputs/trend/rag_20_check"):
    from neo4j import GraphDatabase, READ_ACCESS
    from src.rag import data, eval as evaluator

    meta, a, b, graph, groups = verify(root)
    folder = within(root, out_dir)
    allowed = within(root, "outputs/trend")
    if (not folder.is_relative_to(allowed) or folder == allowed or folder == allowed / "rag"
            or folder.exists() and any(folder.iterdir())):
        raise ValueError("Use a new/empty acceptance output folder; never overwrite B results")
    uri, user, password = credentials()
    if urlsplit(uri).hostname not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("Acceptance runner requires a local Neo4j instance")
    config = data.load_config()
    if config["use_fixtures"] or config["project_id"] != graph.project_id:
        raise ValueError("RAG must use real tables from the locked project")
    expected = []
    store = data.Store()
    with GraphDatabase.driver(uri, auth=(user, password)) as driver, \
            driver.session(database="neo4j", default_access_mode=READ_ACCESS) as session:
        before = binding(session, graph, meta["content_sha256"])
        # Resolve independent oracles before asking the RAG engine any A question.
        for q in a:
            values = evaluator.expected_values(q["oracle"], store)
            table_rows = None
            if "table" in q["oracle"]:
                oracle = q["oracle"]
                frame = store.table(oracle["table"])
                query = oracle.get("query")
                if query:
                    if "topic" in oracle:
                        query = query.replace("{topic}", evaluator.expected_values(oracle["topic"], store)[0])
                    frame = frame.query(query)
                table_rows = json.loads(frame[frame[oracle["column"]].isin(values)].to_json(orient="records", force_ascii=False))
            check = q.get("cypher_check", q["oracle"])
            rows = []
            if "cypher" in check:
                params = {"project_id": graph.project_id}
                if check.get("community"):
                    params["author_ids"] = sorted(groups.get(check["community"], set()))
                if check.get("groups_from_h9"):
                    params["groups"] = [dict(community_id=c, author_ids=sorted(ids)) for c, ids in sorted(groups.items())]
                if check.get("topic_from_oracle"):
                    params["topic_id"] = evaluator.expected_values(q["oracle"]["topic"], store)[0]
                rows = [r.data() for r in session.run(check["cypher"], **params)]
                if [str(r[check["column"]]) for r in rows] != values:
                    raise ValueError("Cypher/table oracle mismatch: " + q["id"])
            witness = q.get("witness")
            paths = None
            if witness:
                params = graph.parameters(witness["topic_id"], witness["venue_edition"], 3,
                                          ("CVPR2024", "CVPR2025", "CVPR2026", "ICCV2023", "ICCV2025"))
                paths = graph.expected(witness["query"], params)
            expected.append(dict(id=q["id"], expected=values, table_rows=table_rows, cypher_rows=rows, source_paths=paths,
                                 manual_reviewed=False, scope_rule=q.get("scope_rule")))
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "expected_A.json").write_bytes(json_bytes(expected))
        summary = evaluator.run(a + b, folder, slm=None, explain=False)
        after = binding(session, graph, meta["content_sha256"])
    code = ("src/trend/rag_acceptance.py", "src/rag/engine.py", "src/rag/router.py", "src/rag/data.py", "src/rag/eval.py",
            "app/lib/data.py", "config/b_rag.json")
    receipt = dict(snapshot_id=graph.snapshot_id, content_sha256=before, content_unchanged=before == after,
                   questions_A=10, questions_B=10, definitions_manifest_sha256=sha256(within(root, MANIFEST).read_bytes()),
                   code_hashing="CRLF-to-LF normalized", code_sha256={p: sha256(within(root, p).read_bytes().replace(b"\r\n", b"\n")) for p in code},
                   automatic_summary=summary, model_calls=0, slm_enabled=False, human_review_complete=False,
                   latency_policy="Existing B evaluator records the last turn latency of each case, not the full conversation sum.",
                   limitations=["Functional acceptance cases on a known frozen sample, not a random or blind generalization benchmark.",
                                "Auto source checks are data consistency checks, not human evidence relevance judgments.",
                                "Manual grading and SLM-enabled evaluation remain separate B/group work."],
                   files=[dict(path=p.name, sha256=sha256(p.read_bytes())) for p in sorted(folder.iterdir()) if p.is_file()])
    (folder / "receipt.json").write_bytes(json_bytes(receipt))
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("verify", "evaluate"))
    parser.add_argument("--out", default="outputs/trend/rag_20_check")
    args = parser.parse_args()
    try:
        if args.mode == "verify":
            meta, a, b, graph, groups = verify()
            result = dict(passed=True, snapshot_id=graph.snapshot_id, questions_A=len(a), questions_B=len(b),
                          total=len(a + b), groups=dict(Counter(q["group"] for q in a + b)), model_calls=0)
        else:
            result = evaluate(out_dir=args.out)
    except (ValueError, KeyError, OSError) as error:
        parser.exit(1, str(error) + "\n")
    print(json.dumps(result, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
