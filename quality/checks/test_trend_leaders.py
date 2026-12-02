"""H10b: distinct attribution, unknown affiliations, fixed H9 and replay."""
import csv
import io
import json
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

from src.collect.common import REPO_ROOT
from src.trend import leaders as L
from src.trend.query_reference import QueryGraph


def fixture():
    nodes, edges = [], []
    def node(label, nid, **props):
        nodes.append((label, dict(id=nid, name=nid, project_id="p", snapshot_id="s", validation_status="accepted", **props)))
    for a in ("a1", "a2", "a3"):
        node("Author", a)
    for i in ("i1", "i2"):
        node("Institution", i)
    node("Task", "t")
    node("Method", "m")
    node("Dataset", "zero")
    for pid, conf, year in (("p1", "CVPR", 2024), ("p2", "CVPR", 2024), ("p3", "CVPR", 2025),
                            ("p4", "CVPR", 2025), ("p5", "ICCV", 2025), ("p6", "CVPR", 2025)):
        node("Paper", pid, conference=conf, conference_year=year, scope="core", abstract="abstract")
    def edge(a, kind, b, papers):
        edges.append((a, kind, b, dict(edge_id="e" + str(len(edges)), paper_ids=papers, evidence_ids=["proof"], project_id="p")))
    for a, p in (("a1", "p1"), ("a2", "p1"), ("a1", "p2"), ("a1", "p3"), ("a3", "p4"), ("a1", "p5"), ("a1", "p6")):
        edge(a, "AUTHORED", p, [p])
    edge("a1", "AFFILIATED_WITH", "i1", ["p1", "p2"])
    edge("a2", "AFFILIATED_WITH", "i1", ["p1"])
    edge("a1", "AFFILIATED_WITH", "i2", ["p5"])
    for p, kind, t in (("p1", "STUDIES_TASK", "t"), ("p3", "STUDIES_TASK", "t"),
                        ("p4", "USES_METHOD", "m"), ("p5", "USES_METHOD", "m"), ("p6", "USES_METHOD", "m")):
        edge(p, kind, t, [p])
    graph = QueryGraph(nodes, edges, "p", "s")
    eligible = {"CVPR2024": {"p1", "p2"}, "CVPR2025": {"p3", "p4", "p6"}, "ICCV2025": {"p5"}}
    member = {"a1": "G1", "a2": "G1", "a3": "S001"}
    groups, cores = {"G1": {"a1", "a2"}, "S001": {"a3"}}, {"G1": "a1", "S001": "a3"}
    return graph, eligible, member, groups, cores


def h9_fixture():
    return {
        "communities.csv": [dict(author_id=a, community_id=c) for a, c in fixture()[2].items()],
        "kcore.csv": [dict(author_id=a, community_id=c, is_community_core="1" if a in ("a1", "a3") else "0")
                      for a, c in fixture()[2].items()],
        "pagerank_author.csv": [dict(author_id=a, rank=str(i), pagerank="0.3333333333") for i, a in enumerate(("a1", "a2", "a3"), 1)],
        "pagerank_institution.csv": [dict(institution_id=a, rank=str(i), pagerank="0.5") for i, a in enumerate(("i1", "i2"), 1)],
        "group_ranking.csv": [dict(venue_edition=e, community_id=c, n_papers=str(p), n_active_authors=str(n), core_author_id=a)
                              for e, c, p, n, a in (("CVPR2024", "G1", 2, 2, "a1"), ("CVPR2025", "G1", 2, 1, "a1"),
                                                    ("CVPR2025", "S001", 1, 1, "a3"), ("ICCV2025", "G1", 1, 1, "a1"))],
    }


class AttributionTests(unittest.TestCase):
    def rows(self):
        return L.calculate(*fixture())

    def test_shared_paper_and_multiple_mentions_count_once(self):
        args = fixture()
        graph = args[0]
        graph.incoming["t", "STUDIES_TASK"] *= 5
        rs, evidence, _ = L.calculate(*args)
        group = next(r for r in rs if (r["venue_edition"], r["topic_id"], r["leader_type"]) == ("CVPR2024", "t", "Group"))
        self.assertEqual((group["n_papers"], group["n_leader_papers"], group["n_group_papers"], group["share"]), (1, 2, 2, .5))
        source = next(r for r in evidence if r["venue_edition"] == "CVPR2024" and r["topic_id"] == "t" and r["leader_type"] == "Group")
        self.assertEqual((source["paper_ids"], source["denominator_paper_ids"]), (["p1"], ["p1", "p2"]))

    def test_institution_deduplicates_authors_and_does_not_infer_other_paper_affiliation(self):
        rs, _, coverage = self.rows()
        r = next(r for r in rs if r["venue_edition"] == "CVPR2024" and r["leader_type"] == "Institution")
        self.assertEqual((r["n_papers"], r["n_leader_papers"], r["share"]), (1, 2, .5))
        self.assertFalse(any(r["venue_edition"] == "CVPR2025" and r["leader_type"] == "Institution" for r in rs))
        c = next(c for c in coverage if c["venue_edition"] == "CVPR2025" and c["topic_id"] == "t")
        self.assertEqual((c["n_topic_papers"], c["n_topic_papers_with_affiliation"], c["n_topic_papers_without_affiliation"]), (1, 0, 1))

    def test_singleton_group_and_irrelevant_ids_stay_null(self):
        rs, _, _ = self.rows()
        r = next(r for r in rs if r["community_id"] == "S001")
        self.assertEqual((r["n_papers"], r["n_group_papers"], r["share"]), (1, 1, 1))
        self.assertIsNone(r["institution_id"])
        self.assertIsNone(r["author_id"])
        author = next(r for r in rs if r["leader_type"] == "Author")
        self.assertIsNone(author["community_id"])
        self.assertIsNone(author["n_group_papers"])

    def test_first_observed_reports_tied_editions_without_claiming_priority(self):
        rs, evidence, _ = self.rows()
        r = next(r for r in rs if r["author_id"] == "a1" and r["topic_id"] == "m")
        self.assertEqual(r["first_observed_year"], 2025)
        self.assertEqual(r["first_observed_editions"], ["CVPR2025", "ICCV2025"])
        self.assertEqual(r["observation_note"], "đã xuất hiện ở kỳ CVPR2025, ICCV2025 trong mẫu")
        first = next(e["first_observed"] for e in evidence if e["leader_id"] == "a1" and e["topic_id"] == "m")
        self.assertEqual(first["paper_ids"], ["p5", "p6"])

    def test_excluded_papers_do_not_enter_denominators_or_first_observed(self):
        args = list(fixture()); args[1] = dict(args[1], CVPR2024={"p2"})
        rs, _, _ = L.calculate(*args)
        self.assertFalse(any(r["venue_edition"] == "CVPR2024" for r in rs))
        r = next(r for r in rs if r["author_id"] == "a1" and r["topic_id"] == "t")
        self.assertEqual(r["first_observed_editions"], ["CVPR2025"])

    def test_zero_topics_are_omitted_and_ties_use_id(self):
        rs, _, coverage = self.rows()
        self.assertFalse(any(r["topic_id"] == "zero" for r in rs))
        self.assertEqual(len(coverage), 9)
        tied = [r for r in rs if r["venue_edition"] == "CVPR2024" and r["leader_type"] == "Author"]
        self.assertEqual([(r["author_id"], r["rank"]) for r in tied], [("a1", 1), ("a2", 2)])

    def test_order_independent_sources_and_ranks(self):
        args = list(fixture()); expected = L.calculate(*args)
        args[0].nodes = dict(reversed(list(args[0].nodes.items())))
        for edges in args[0].incoming.values():
            edges.reverse()
        for edges in args[0].outgoing.values():
            edges.reverse()
        args[1] = dict(reversed(list(args[1].items())))
        self.assertEqual(expected, L.calculate(*args))

    def test_complete_h9_is_recounted_against_graph(self):
        self.assertEqual(L.memberships(fixture()[0], h9_fixture())[0], fixture()[2])
        for mutation in ("duplicate", "missing", "core", "count", "rank", "institution"):
            h9 = h9_fixture()
            if mutation == "duplicate": h9["communities.csv"].append(h9["communities.csv"][0])
            if mutation == "missing": h9["communities.csv"].pop()
            if mutation == "core": h9["kcore.csv"][0]["is_community_core"] = "0"
            if mutation == "count": h9["group_ranking.csv"][0]["n_papers"] = "3"
            if mutation == "rank": h9["pagerank_author.csv"][0]["rank"] = "2"
            if mutation == "institution": h9["pagerank_institution.csv"].pop()
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                L.memberships(fixture()[0], h9)


class RealH8Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg, cls.output, cls.summary = L.build(REPO_ROOT)
        cls.rows = list(csv.DictReader(io.StringIO(cls.output["topic_leaders.csv"].decode("utf-8-sig"))))
        cls.evidence = [json.loads(line) for line in cls.output["topic_leader_evidence.jsonl"].splitlines()]

    def test_every_row_has_distinct_source_papers_and_full_denominator(self):
        self.assertEqual(len(self.rows), len(self.evidence))
        for row, proof in zip(self.rows, self.evidence):
            self.assertEqual((row["venue_edition"], row["topic_id"], row["leader_type"], row["leader_id"]),
                             tuple(proof[k] for k in ("venue_edition", "topic_id", "leader_type", "leader_id")))
            self.assertEqual(int(row["n_papers"]), len(set(proof["paper_ids"])))
            self.assertEqual(int(row["n_leader_papers"]), len(set(proof["denominator_paper_ids"])))
            self.assertTrue(set(proof["paper_ids"]) <= set(proof["denominator_paper_ids"]))
            self.assertAlmostEqual(float(row["share"]), int(row["n_papers"]) / int(row["n_leader_papers"]))
            self.assertTrue(all(p["paths"] and p["topic_edge_ids"] and p["evidence_ids"] for p in proof["source_papers"]))

    def test_groups_match_A_ui_recount_for_all_topics_and_editions(self):
        from app.a import data
        graph = data.load_graph(REPO_ROOT)
        expected = defaultdict(dict)
        for row in self.rows:
            if row["leader_type"] == "Group":
                expected[row["venue_edition"], row["topic_id"]][row["community_id"]] = (int(row["n_papers"]), int(row["n_group_papers"]))
        for c in self.summary["topic_coverage"]:
            state, rs = data.related_groups(REPO_ROOT, graph, c["topic_id"], c["venue_edition"])
            self.assertEqual(state, "ready")
            self.assertEqual({r["community_id"]: (r["n_topic_papers"], r["n_group_papers"]) for r in rs},
                             expected[c["venue_edition"], c["topic_id"]])

    def test_institutions_match_H11_paper_bound_paths(self):
        from app.a import data
        graph = data.load_graph(REPO_ROOT)
        expected = defaultdict(dict)
        for row in self.rows:
            if row["leader_type"] == "Institution":
                expected[row["venue_edition"], row["topic_id"]][row["institution_id"]] = int(row["n_papers"])
        for c in self.summary["topic_coverage"]:
            params = graph.parameters(c["topic_id"], c["venue_edition"], 1000, self.summary["editions"])
            rs = graph.expected("Q1", params)
            self.assertEqual({r["institution_id"]: r["n_papers"] for r in rs if r["institution_id"]},
                             expected[c["venue_edition"], c["topic_id"]])
            self.assertEqual(rs[0]["n_topic_papers_with_affiliation"], c["n_topic_papers_with_affiliation"])

    def test_hash_tamper_is_rejected_before_loading(self):
        cfg = self.cfg
        with tempfile.TemporaryDirectory(dir=REPO_ROOT / ".venv-a4") as tmp:
            root = Path(tmp).resolve(); self.assertTrue(root.is_relative_to(REPO_ROOT / ".venv-a4"))
            path = root / L.CONFIG; path.parent.mkdir(parents=True)
            path.write_text(json.dumps(cfg), encoding="utf8")
            query = root / cfg["query_config"]; query.parent.mkdir(parents=True, exist_ok=True)
            query.write_text("{}", encoding="utf8")
            with self.assertRaisesRegex(ValueError, "input hash mismatch"):
                L.load(root)

    def test_offline_export_verify_replay_and_overwrite_guard(self):
        with tempfile.TemporaryDirectory(prefix="h10b-test-", dir=REPO_ROOT / "outputs/trend") as tmp:
            folder = Path(tmp).resolve(); self.assertTrue(folder.is_relative_to(REPO_ROOT / "outputs/trend"))
            relative = folder.relative_to(REPO_ROOT).as_posix()
            with patch("urllib.request.urlopen", side_effect=AssertionError("network forbidden")):
                L.run(REPO_ROOT, "export", output_dir=relative)
                L.run(REPO_ROOT, "verify", output_dir=relative)
                target = folder / "topic_leaders.csv"; before = target.read_bytes()
                target.write_bytes(before + b"\n")
                with self.assertRaisesRegex(ValueError, "replay mismatch"):
                    L.run(REPO_ROOT, "verify", output_dir=relative)
                with self.assertRaisesRegex(ValueError, "Refusing to overwrite"):
                    L.run(REPO_ROOT, "export", output_dir=relative)
                self.assertEqual(target.read_bytes(), before + b"\n")


class ConsumerTests(unittest.TestCase):
    def test_group_oracle_excludes_other_leader_types_before_top_k(self):
        import pandas as pd
        from src.rag.eval import expected_values
        frame = pd.DataFrame(dict(community_id=[None, "G1", None, "G2"], n_papers=[12, 5, 4, 3]))
        class Store:
            def table(self, name):
                return frame
        oracle = dict(table="topic_leaders", column="community_id", sort="n_papers", top=2)
        self.assertEqual(expected_values(oracle, Store()), ["G1", "G2"])


if __name__ == "__main__":
    unittest.main()
