import csv
import gzip
import json
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent

P = "mxh_cv_trend"
G = ROOT / "data/processed/mxh_cv_trend/graph"
TOPIC, EDITION, BEFORE = "task:3d-reconstruction", "CVPR2026", "CVPR2025"
UI = {
    "trend_top": ("task:3d-reconstruction", 4, 350, 7, 350),
    "rag_groups": ["C065", "C213", "C516"],
    "nhom_leaders": [("C065", 1, 1), ("C213", 1, 1), ("C516", 1, 1), ("L020", 1, 2), ("L035", 1, 1)],
    "c065_cvpr2026": dict(rank="77/145", n_papers=1, n_active=5, members=12, core="author:openalex:A5030948871",
                         n_group_papers=1, n_text=1, n_total=350,
                         paper="cvf:CVPR2026:Wang_PoInit-of-View_Poisoning_Initialization_of_Views_Transfers_Across_Multiple_3D_Reconstruction_CVPR_2026",
                         evidence_text="3D reconstruction"),
    "l020_cvpr2026": dict(rank="18/145", n_papers=2, n_active=10, members=48,
                         paper="cvf:CVPR2026:Han_Emergent_Outlier_View_Rejection_in_Visual_Geometry_Grounded_Transformers_CVPR_2026"),
    "c065_iccv2023": dict(rank="80/218", n_papers=1, n_active=6, n_topics=0),
    "c065_cvpr2024": dict(absent=True, n_group_papers=0),
    "s004_cvpr2025": dict(rank="246/250", members=1, n_topics=0),
    "nerf_insts": {"institution:openalex:I35440088": (2, 9), "institution:openalex:I1291425158": (1, 9),
                   "institution:openalex:I157485424": (1, 9)},
    "nerf_coverage": (8, 9),
}


def read(name, path=G):
    with open(path / name, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def norm(s):
    return " ".join(unicodedata.normalize("NFC", s or "").casefold().split())


def check(cid, item, expected, observed, evidence, checks=None):
    row = dict(id=cid, item=item, expected=expected, observed=observed, evidence=evidence,
               result="PASS" if expected == observed else "FAIL")
    if checks is not None:
        checks.append(row)
    return row


def evaluate_author(aid, node, db_name, a_row, src, work, graph_insts):
    """Classify one Author D4 record as PASS, WARN, or FAIL against raw OpenAlex."""
    props = json.loads(node["properties_json"] or "{}") if node else {}
    oa = props.get("openalex_id", "")
    notes, fail, warn, found_insts = [], False, False, []
    if node is None or db_name != node["name"]:
        fail = True
        notes.append("graph node missing or Neo4j name differs from nodes.csv")
    if oa.rsplit("/", 1)[-1] != aid.rsplit(":", 1)[-1]:
        fail = True
        notes.append(f"openalex_id {oa} does not match graph id")
    if src and work is not None:
        hit = [x for x in work.get("authorships", []) if x["author"]["id"] == oa]
        if not hit:
            fail = True
            notes.append("author id not in raw OpenAlex work")
        else:
            h = hit[0]
            if node and norm(h["author"]["display_name"]) != norm(node["name"]):
                warn = True
                notes.append(f"OpenAlex display_name '{h['author']['display_name']}' differs from graph name")
            raw_insts = {"institution:openalex:" + i["id"].rsplit("/", 1)[-1] for i in h.get("institutions", []) if i.get("id")}
            g = set(graph_insts or ())
            if g - raw_insts:
                fail = True
                notes.append(f"extra affiliation: raw {sorted(raw_insts)} vs graph {sorted(g)}")
            if raw_insts - g:
                warn = True
                notes.append(f"missing affiliation: raw {sorted(raw_insts)} vs graph {sorted(g)}")
            for i in h.get("institutions", []):
                if i.get("id"):
                    found_insts.append((i, src["raw_path"]))
            notes.append(f"paper {a_row['paper_id']}; affiliation {sorted(g) or 'none'}")
    else:
        fail = True
        notes.append("no identity source record")
    status = "FAIL" if fail else ("WARN" if warn else "PASS")
    return status, "; ".join(notes), found_insts


def evaluate_institution(iid, node, db_name, seen_entry, graph_country):
    """Classify one Institution D4 record as PASS, WARN, or FAIL against raw OpenAlex."""
    notes, fail, warn = [], False, False
    if node is None or db_name != node["name"]:
        fail = True
        notes.append("graph node missing or Neo4j name differs from nodes.csv")
    if seen_entry:
        i, _ = seen_entry
        if node and norm(i["display_name"]) != norm(node["name"]):
            warn = True
            notes.append(f"OpenAlex display_name '{i['display_name']}' differs")
        raw_code = (i.get("country_code") or "").strip()
        raw_country = ("country:" + raw_code) if raw_code else ""
        if raw_country and not graph_country:
            warn = True
            notes.append(f"missing BASED_IN: raw {raw_country} vs graph None")
        elif not raw_country and graph_country:
            fail = True
            notes.append(f"extra BASED_IN: {graph_country} vs raw none")
        elif raw_country and graph_country and graph_country.casefold() != raw_country.casefold():
            fail = True
            notes.append(f"BASED_IN {graph_country} vs raw {raw_country}")
        notes.append(f"country {graph_country}; ror {i.get('ror')}")
    else:
        fail = True
        notes.append("institution not found in raw OpenAlex records of path papers")
    status = "FAIL" if fail else ("WARN" if warn else "PASS")
    return status, "; ".join(notes)


def main():
    from neo4j import GraphDatabase
    sys.path.insert(0, str(ROOT))
    from src.graph.load_neo4j import credentials

    change = read("topic_change.csv", ROOT / "outputs/trend/metrics")
    leaders = read("topic_leaders.csv", ROOT / "outputs/trend/metrics")
    ranking = read("group_ranking.csv", ROOT / "outputs/trend/sna")
    communities = read("communities.csv", ROOT / "outputs/trend/sna")
    members_of = defaultdict(list)
    for r in communities:
        members_of[r["community_id"]].append(r["author_id"])
    q1b = (ROOT / "queries/trend_q1b.cypher").read_text(encoding="utf-8")
    evidence = {}
    with open(G / "evidence.jsonl", encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            evidence[d["evidence_id"]] = d
    lead_ev = [json.loads(l) for l in open(ROOT / "outputs/trend/metrics/topic_leader_evidence.jsonl", encoding="utf-8")]

    conn = credentials()
    driver = GraphDatabase.driver(conn[0], auth=(conn[1], conn[2]))
    S = driver.session(database="neo4j", default_access_mode="READ")
    checks = []

    def cy(text, **kw):
        return [dict(r) for r in S.run(text, p=P, **kw)]

    def ed_rank(edition, cid):
        rows = sorted([r for r in ranking if r["venue_edition"] == edition],
                      key=lambda r: (-int(r["n_papers"]), -int(r["n_active_authors"]), r["community_id"]))
        ids = [r["community_id"] for r in rows]
        return (f"{ids.index(cid) + 1}/{len(ids)}" if cid in ids else None), next((r for r in rows if r["community_id"] == cid), None)

    def run_q1b(cid, edition, core=None):
        return [dict(r) for r in S.run(q1b, project_id=P, author_ids=members_of[cid], core_author_id=core,
                                       venue_edition=edition, limit=1000)]

    pairs = [r for r in change if r["pair_id"] == "CVPR2025_2026"]
    top = max(pairs, key=lambda r: float(r["delta_pp"]))
    check("T1", "Trend hop: top rising CVPR2025->2026 topic (UI Hoi dap)",
          list(UI["trend_top"]), [top["topic_id"], int(top["x_before"]), int(top["n_before"]), int(top["x_after"]), int(top["n_after"])],
          "outputs/trend/metrics/topic_change.csv", checks)
    count_q = ("MATCH (p:Paper {project_id:$p}) WHERE p.conference+toString(p.conference_year)=$e "
               "WITH collect(p) AS ps UNWIND ps AS p OPTIONAL MATCH (p)-[:STUDIES_TASK]->(t {project_id:$p, id:$t}) "
               "WITH size(ps) AS n, collect(DISTINCT CASE WHEN t IS NOT NULL THEN p.id END) AS ids RETURN n, ids")
    db = {e: cy(count_q, e=e, t=TOPIC)[0] for e in (BEFORE, EDITION)}
    check("T1c", "Trend hop: numerators/denominators from direct Cypher",
          [4, 350, 7, 350], [len(db[BEFORE]["ids"]), db[BEFORE]["n"], len(db[EDITION]["ids"]), db[EDITION]["n"]],
          "Neo4j STUDIES_TASK count", checks)
    topic_papers = sorted(db[EDITION]["ids"])

    rows = sorted([r for r in leaders if r["venue_edition"] == EDITION and r["topic_id"] == TOPIC and r["leader_type"] == "Group"],
                  key=lambda r: int(r["rank"]))
    file_leaders = [(r["community_id"], int(r["n_papers"]), int(float(r["n_group_papers"]))) for r in rows]
    check("T2", "Topic->group hop: groups on page Nhom = topic_leaders.csv", UI["nhom_leaders"], file_leaders,
          "outputs/trend/metrics/topic_leaders.csv", checks)
    check("T2r", "GraphRAG answer lists top-3 groups of H10b", UI["rag_groups"], [r[0] for r in file_leaders[:3]],
          "outputs/trend/metrics/topic_leaders.csv", checks)
    q1b_leaders = []
    group_paper = {}
    for cid, _, _ in file_leaders:
        res = run_q1b(cid, EDITION)
        t = next((r for r in res if r["topic_id"] == TOPIC), None)
        group_paper[cid] = [p["paper_id"] for p in t["source_papers"]] if t else []
        q1b_leaders.append((cid, t["n_topic_papers"] if t else 0, res[0]["n_group_papers"]))
    check("T2c", "Topic->group hop: Q1b live Cypher gives same numerators/denominators", file_leaders, q1b_leaders,
          "queries/trend_q1b.cypher on Neo4j", checks)
    ev_rows = {(e["leader_id"], e["venue_edition"], e["topic_id"]): e for e in lead_ev if e["leader_type"] == "Group"}
    check("T2e", "Topic->group hop: H10b evidence paper IDs = Q1b paper IDs",
          {c: sorted(ev_rows[(c, EDITION, TOPIC)]["paper_ids"]) for c, _, _ in file_leaders},
          {c: sorted(v) for c, v in group_paper.items()}, "outputs/trend/metrics/topic_leader_evidence.jsonl", checks)
    check("T2u", "All leader papers belong to the 7 topic papers of CVPR2026", True,
          all(p in topic_papers for v in group_paper.values() for p in v), "Neo4j", checks)

    c = UI["c065_cvpr2026"]
    rank, row = ed_rank(EDITION, "C065")
    res = run_q1b("C065", EDITION, c["core"])
    t = next(r for r in res if r["topic_id"] == TOPIC)
    ev_ids = t["source_papers"][0]["evidence_ids"]
    check("T3a", "Group hop C065/CVPR2026: rank, papers, active authors, members (group_ranking.csv, communities.csv)",
          [c["rank"], c["n_papers"], c["n_active"], c["members"]],
          [rank, int(row["n_papers"]), int(row["n_active_authors"]), len(members_of["C065"])],
          "outputs/trend/sna/group_ranking.csv", checks)
    check("T3b", "Group hop C065/CVPR2026: Q1b totals (group papers, text papers, edition papers, core)",
          [c["n_group_papers"], c["n_text"], c["n_total"], c["core"]],
          [res[0]["n_group_papers"], res[0]["n_group_text_papers"], res[0]["n_total_papers"], res[0]["core_author_id"]],
          "queries/trend_q1b.cypher", checks)
    check("T3c", "Paper hop: C065 evidence paper ID", [c["paper"]], [p["paper_id"] for p in t["source_papers"]],
          "Neo4j + UI table", checks)
    check("T3d", "Evidence hop: evidence IDs resolve in evidence.jsonl to the paper and the shown sentence",
          [[c["paper"], c["evidence_text"]]] * len(ev_ids), [[evidence[e]["paper_id"], evidence[e]["evidence_text"]] for e in ev_ids],
          "data/processed/mxh_cv_trend/graph/evidence.jsonl", checks)
    co = cy("MATCH (a:Author {project_id:$p})-[:AUTHORED]->(x:Paper {project_id:$p, id:$id}) WHERE a.id IN $m RETURN collect(a.id) AS ids",
            id=c["paper"], m=members_of["C065"])[0]["ids"]
    check("T3e", "Edge case: several group members co-author one paper; paper counted once",
          [5, 1], [len(co), res[0]["n_group_papers"]], "Neo4j AUTHORED", checks)
    l = UI["l020_cvpr2026"]
    rank, row = ed_rank(EDITION, "L020")
    check("T3f", "Group hop L020/CVPR2026: rank, papers, active authors, members, evidence paper",
          [l["rank"], l["n_papers"], l["n_active"], l["members"], [l["paper"]]],
          [rank, int(row["n_papers"]), int(row["n_active_authors"]), len(members_of["L020"]), group_paper["L020"]],
          "group_ranking.csv + Q1b", checks)

    i = UI["c065_iccv2023"]
    rank, row = ed_rank("ICCV2023", "C065")
    res = run_q1b("C065", "ICCV2023")
    check("T4a", "Edge case: group with few papers, C065/ICCV2023 (1 paper, no topic extracted)",
          [i["rank"], i["n_papers"], i["n_active"], i["n_topics"]],
          [rank, int(row["n_papers"]), int(row["n_active_authors"]), sum(1 for r in res if r["topic_id"])],
          "group_ranking.csv + Q1b", checks)
    rank, row = ed_rank("CVPR2024", "C065")
    res = run_q1b("C065", "CVPR2024")
    check("T4b", "Edge case: group absent from edition, C065/CVPR2024", [None, 0], [rank, res[0]["n_group_papers"]],
          "group_ranking.csv + Q1b", checks)
    s = UI["s004_cvpr2025"]
    rank, row = ed_rank("CVPR2025", "S004")
    res = run_q1b("S004", "CVPR2025")
    check("T4c", "Edge case: single-author group S004/CVPR2025", [s["rank"], s["members"], s["n_topics"]],
          [rank, len(members_of["S004"]), sum(1 for r in res if r["topic_id"])], "group_ranking.csv + Q1b", checks)
    check("T4d", "Edge case: unknown topic has no H10b rows", 0,
          sum(1 for r in leaders if r["topic_id"] == "task:does-not-exist"), "topic_leaders.csv", checks)
    check("T4e", "Edge case: k-core >= 20 inside C065 gives no node", 0,
          sum(1 for r in read("kcore.csv", ROOT / "outputs/trend/sna") if r["community_id"] == "C065" and int(r["core_number"]) >= 20),
          "outputs/trend/sna/kcore.csv", checks)

    aff = cy("MATCH (a:Author {project_id:$p, id:'author:openalex:A5134800023'})-[r:AFFILIATED_WITH]->(i:Institution {project_id:$p}) "
             "WHERE $id IN r.paper_ids RETURN collect(i.id) AS ids", id=c["paper"])[0]["ids"]
    inst_paper = cy("MATCH (a:Author {project_id:$p})-[:AUTHORED]->(x:Paper {project_id:$p, id:$id}) MATCH (a)-[r:AFFILIATED_WITH]->(i:Institution) "
                    "WHERE $id IN r.paper_ids RETURN collect(DISTINCT i.id) AS ids", id=c["paper"])[0]["ids"]
    check("T5a", "Edge case: author with two affiliations on one paper (Weijie Wang on PoInit-of-View)",
          sorted(["institution:openalex:I193223587", "institution:openalex:I2277624104"]), sorted(aff),
          "Neo4j AFFILIATED_WITH.paper_ids", checks)
    check("T5b", "Edge case: paper with several institutions (PoInit-of-View)",
          sorted(["institution:openalex:I193223587", "institution:openalex:I2277624104", "institution:openalex:I87445476"]),
          sorted(inst_paper), "Neo4j AFFILIATED_WITH.paper_ids", checks)

    nerf = cy("MATCH (x:Paper {project_id:$p})-[:USES_METHOD]->(:Method {project_id:$p, id:'method:neural-radiance-field'}) "
              "WHERE trim(coalesce(x.abstract,''))<>'' "
              "OPTIONAL MATCH (a:Author {project_id:$p})-[:AUTHORED]->(x) OPTIONAL MATCH (a)-[r:AFFILIATED_WITH]->(i:Institution) WHERE x.id IN r.paper_ids "
              "RETURN x.id AS paper, collect(DISTINCT i.id) AS insts")
    per_inst = defaultdict(set)
    for r in nerf:
        for iid in r["insts"]:
            per_inst[iid].add(r["paper"])
    check("T6", "GraphRAG org answer (NeRF): institution paper counts / topic papers, and coverage",
          [{k: list(v) for k, v in UI["nerf_insts"].items()}, list(UI["nerf_coverage"])],
          [{k: [len(per_inst[k]), len(nerf)] for k in UI["nerf_insts"]}, [sum(1 for r in nerf if r["insts"]), len(nerf)]],
          "Neo4j USES_METHOD + AFFILIATED_WITH", checks)

    nodes = {r["id"]: r for r in read("nodes.csv")}
    authorships = read("authorships.csv")
    sources = {}
    with open(G / "source_records.jsonl", encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            sources[d["source_record_id"]] = d
    raw_cache = {}

    def raw(path):
        if path not in raw_cache:
            with gzip.open(ROOT / path) as f:
                raw_cache[path] = json.load(f)
        return raw_cache[path]

    cores = {r["community_id"]: r["core_author_id"] for r in ranking if r["venue_edition"] == EDITION}
    path_papers = set(topic_papers)
    path_authors = set(members_of["C065"]) | {cores[cid] for cid, _, _ in file_leaders}
    path_authors |= {r["author_id"] for r in authorships if r["paper_id"] in path_papers and r["author_id"]}
    path_insts = set(UI["nerf_insts"])
    for r in authorships:
        if r["paper_id"] in path_papers and r["institution_id"]:
            path_insts.add(r["institution_id"])

    graph_aff = defaultdict(set)
    for r in cy("MATCH (a:Author {project_id:$p})-[r:AFFILIATED_WITH]->(i:Institution {project_id:$p}) WHERE a.id IN $ids "
                "UNWIND r.paper_ids AS pid RETURN a.id AS a, pid, i.id AS i", ids=sorted(path_authors)):
        graph_aff[(r["a"], r["pid"])].add(r["i"])
    db_names = {r["id"]: r["name"] for r in cy("MATCH (n {project_id:$p}) WHERE n.id IN $ids RETURN n.id AS id, n.name AS name",
                                             ids=sorted(path_authors | path_insts))}
    inst_country = {r["i"]: r["c"] for r in cy("MATCH (i:Institution {project_id:$p})-[:BASED_IN]->(c:Country) WHERE i.id IN $ids "
                                              "RETURN i.id AS i, c.id AS c", ids=sorted(path_insts))}

    d4 = []
    inst_seen = defaultdict(list)
    for aid in sorted(path_authors):
        node = nodes.get(aid)
        props = json.loads(node["properties_json"] or "{}") if node else {}
        oa = props.get("openalex_id", "")
        mine = [r for r in authorships if r["author_id"] == aid]
        shown = [r for r in mine if r["paper_id"] in path_papers] or mine
        a = shown[0]
        src = sources.get(a["identity_source_record_id"])
        work = raw(src["raw_path"]) if src else None
        status, note, found_insts = evaluate_author(aid, node, db_names.get(aid), a, src, work, graph_aff.get((aid, a["paper_id"]), set()))
        for inst_obj, raw_path in found_insts:
            inst_seen["institution:openalex:" + inst_obj["id"].rsplit("/", 1)[-1]].append((inst_obj, raw_path))
        d4.append(dict(entity_type="Author", graph_id=aid, display_name=node["name"] if node else "", source_id=oa,
                       source_file_or_url=(src["raw_path"] + " | " + src["url"]) if src else "",
                       check_result=status, note=note))

    for iid in sorted(path_insts):
        node = nodes.get(iid)
        props = json.loads(node["properties_json"] or "{}") if node else {}
        oa = props.get("openalex_id", "https://openalex.org/" + iid.rsplit(":", 1)[-1])
        seen = inst_seen.get(iid)
        if not seen:
            r = next((r for r in authorships if r["institution_id"] == iid), None)
            src = sources.get(r["affiliation_source_record_id"]) if r else None
            if src:
                for x in raw(src["raw_path"]).get("authorships", []):
                    for inst_obj in x.get("institutions", []):
                        if inst_obj.get("id", "").endswith("/" + iid.rsplit(":", 1)[-1]):
                            seen = [(inst_obj, src["raw_path"])]
        seen_entry = seen[0] if seen else None
        status, note = evaluate_institution(iid, node, db_names.get(iid), seen_entry, inst_country.get(iid))
        d4.append(dict(entity_type="Institution", graph_id=iid, display_name=node["name"] if node else "", source_id=oa,
                       source_file_or_url=seen_entry[1] if seen_entry else "",
                       check_result=status, note=note))

    S.close()
    driver.close()
    with open(OUT / "d4_identity_B.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(d4[0]))
        w.writeheader()
        w.writerows(d4)
    (OUT / "c3_crosscheck.json").write_text(json.dumps(dict(topic=TOPIC, edition=EDITION, topic_papers=topic_papers,
                                                            group_papers=group_paper, checks=checks), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for c in checks:
        print(c["result"], c["id"], c["item"], "" if c["result"] == "PASS" else f"expected={c['expected']} observed={c['observed']}")
    print({k: sum(1 for r in d4 if r["check_result"] == k) for k in ("PASS", "WARN", "FAIL")}, len(d4))


if __name__ == "__main__":
    main()
