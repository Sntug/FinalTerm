"""H11 traps: same-paper affiliation, distinct authors, empty data and scope."""
import copy
import json
import os
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

from src.collect.common import REPO_ROOT
from src.trend.query_check import CONFIG, db_binding, example_cases, http_rows, template
from src.trend.query_reference import QueryGraph, normalized_rows

EDITIONS = ["CVPR2024", "CVPR2025", "CVPR2026", "ICCV2023", "ICCV2025"]


def fixture(project="h11_fixture", snapshot="snapshot:fixture"):
    nodes, edges = [], []

    def node(nid, label, **props):
        props = dict(id=nid, name=nid, project_id=project, snapshot_id=snapshot, validation_status="accepted", **props)
        nodes.append((label, props))
        return nid

    def edge(src, kind, dst, paper_ids=None, suffix=""):
        edges.append((src, kind, dst, dict(project_id=project, edge_id=f"{src}:{kind}:{dst}:{suffix}",
                                         paper_ids=paper_ids or [], evidence_ids=["evidence:" + src + kind + dst],
                                         source_origin=["OpenAlex"], weight=60)))

    node("task:main", "Task")
    node("task:empty", "Task")
    node("task:other", "Task")
    node("method:one", "Method")
    node("dataset:one", "Dataset")
    for i in range(1, 10):
        node(f"p{i}", "Paper", scope="core", abstract="An abstract", conference="CVPR", conference_year=2025,
             cvf_url=f"https://example.invalid/p{i}")
    for i in range(1, 7):
        node(f"a{i}", "Author")
    for iid in ["US", "US2", "VN", "FR", "NoCountry"]:
        node("i" + iid, "Institution")
    for code in ["US", "VN", "FR"]:
        node("country:" + code, "Country")
    for iid, code in [("US", "US"), ("US2", "US"), ("VN", "VN"), ("FR", "FR")]:
        # Static institution location: the supporting source can belong to p5.
        edge("i" + iid, "BASED_IN", "country:" + code, ["p5"])
    for pid in ["p1", "p2", "p3", "p4", "p6", "p7", "p8", "p9"]:
        edge(pid, "STUDIES_TASK", "task:main", [pid])
    edge("p5", "STUDIES_TASK", "task:other", ["p5"])
    edge("p1", "USES_METHOD", "method:one", ["p1"])
    edge("p1", "EVALUATED_ON", "dataset:one", ["p1"])
    for aid, pid in [("a1", "p1"), ("a2", "p1"), ("a3", "p1"), ("a1", "p2"),
                     ("a4", "p3"), ("a5", "p4"), ("a5", "p5"), ("a6", "p6")]:
        edge(aid, "AUTHORED", pid, [pid])
    edge("a1", "AUTHORED", "p1", ["p1"], "duplicate_observation")
    for aid, iid, pids in [("a1", "iUS", ["p1", "p2"]), ("a1", "iVN", ["p2"]),
                           ("a2", "iVN", ["p1"]), ("a3", "iUS", ["p1"]), ("a3", "iUS2", ["p1"]),
                           ("a5", "iFR", ["p5"]), ("a6", "iNoCountry", ["p6"])]:
        edge(aid, "AFFILIATED_WITH", iid, pids)
    for _, props in nodes:
        if props["id"] == "p7":
            props["scope"] = "context"
        if props["id"] == "p8":
            props["abstract"] = None
        if props["id"] == "p9":
            props["validation_status"] = "needs_review"
    # Trap: same project, stale snapshot, connected to current paper.
    node("stale_author", "Author")
    nodes[-1][1]["snapshot_id"] = "snapshot:old"
    edge("stale_author", "AUTHORED", "p1", ["p1"])
    edge("stale_author", "AFFILIATED_WITH", "iFR", ["p1"])
    node("foreign_author", "Author")
    nodes[-1][1]["project_id"] = "foreign_" + project
    edge("foreign_author", "AUTHORED", "p1", ["p1"])
    edge("foreign_author", "AFFILIATED_WITH", "iFR", ["p1"])
    return nodes, edges, QueryGraph(nodes, edges, project, snapshot)


class ReferenceTests(unittest.TestCase):
    def setUp(self):
        self.nodes, self.edges, self.graph = fixture()

    def params(self, **overrides):
        return self.graph.parameters(overrides.get("topic_id", "task:main"), overrides.get("venue_edition"), overrides.get("limit", 20), EDITIONS)

    def test_q1_same_paper_distinct_and_missing_coverage(self):
        rows = self.graph.expected("Q1", self.params())
        self.assertEqual([(r["institution_id"], r["n_papers"]) for r in rows], [("iUS", 2), ("iVN", 2), ("iNoCountry", 1), ("iUS2", 1)])
        self.assertEqual(rows[0]["n_topic_papers"], 5)
        self.assertEqual(rows[0]["n_topic_papers_with_affiliation"], 3)
        self.assertEqual(rows[0]["n_topic_papers_without_affiliation"], 2)
        self.assertEqual(rows[0]["affiliation_coverage"], 3 / 5)
        self.assertEqual(rows[0]["n_authorships"], 7)
        self.assertEqual(rows[0]["n_authorships_with_affiliation"], 5)
        self.assertEqual(rows[0]["authorship_affiliation_coverage"], 5 / 7)

    def test_affiliation_from_other_paper_is_never_borrowed(self):
        rows = self.graph.expected("Q1", self.params())
        self.assertNotIn("iFR", {r["institution_id"] for r in rows})
        other = self.graph.expected("Q1", self.params(topic_id="task:other"))
        self.assertEqual((other[0]["institution_id"], other[0]["n_papers"]), ("iFR", 1))

    def test_q3_two_authors_unordered_pair_once_per_paper(self):
        rows = self.graph.expected("Q3", self.params())
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual((row["country_a_id"], row["country_b_id"], row["n_papers"]), ("country:US", "country:VN", 1))
        self.assertEqual(row["n_topic_papers_with_country"], 2)
        self.assertEqual(row["n_topic_papers_with_international_pair"], 1)
        self.assertEqual(row["n_authorships_with_country"], 4)
        self.assertEqual(row["country_coverage"], 2 / 5)
        self.assertEqual([p["paper_id"] for p in row["source_papers"]], ["p1"])

    def test_single_author_with_two_countries_does_not_make_pair(self):
        # p2 has a single author with US and VN affiliation; only p1 is counted.
        rows = self.graph.expected("Q3", self.params())
        self.assertNotIn("p2", [p["paper_id"] for row in rows for p in row["source_papers"]])

    def test_multiple_affiliations_same_country_do_not_inflate_paper_count(self):
        row = self.graph.expected("Q3", self.params())[0]
        self.assertGreater(len(row["source_papers"][0]["witness_paths"]), 1)
        self.assertEqual(row["n_papers"], 1)

    def test_limit_never_changes_denominators_or_coverage(self):
        a = self.graph.expected("Q1", self.params())[0]
        rows = self.graph.expected("Q1", self.params(limit=1))
        self.assertEqual(len(rows), 1)
        self.assertEqual(a, rows[0])

    def test_known_empty_unknown_and_edition_empty_are_distinguished(self):
        for kind in ("Q1", "Q3"):
            for kwargs, exists in [(dict(topic_id="task:empty"), True), (dict(topic_id="missing"), False), (dict(venue_edition="ICCV2025"), True)]:
                rows = self.graph.expected(kind, self.params(**kwargs))
                self.assertEqual(len(rows), 1)
                self.assertEqual((rows[0]["topic_exists"], rows[0]["n_topic_papers"], rows[0]["n_papers"]), (exists, 0, 0))
                self.assertEqual(rows[0]["source_papers"], [])
                self.assertIsNone(rows[0]["affiliation_coverage" if kind == "Q1" else "country_coverage"])

    def test_all_three_topic_types(self):
        for tid in ["task:main", "method:one", "dataset:one"]:
            for kind in ("Q1", "Q3"):
                self.assertTrue(self.graph.expected(kind, self.params(topic_id=tid))[0]["source_papers"])

    def test_sources_have_real_edge_ids_and_directions(self):
        ids = {props["edge_id"] for _, _, _, props in self.edges}
        for row in self.graph.expected("Q1", self.params()):
            for paper in row["source_papers"]:
                self.assertTrue(paper["cvf_url"])
                self.assertTrue(paper["topic_edges"][0]["evidence_ids"])
                for path in paper["witness_paths"]:
                    self.assertTrue(set(path["edge_ids"]) <= ids)
                    self.assertEqual(path["directions"], ["in", "out"])

    def test_scopes_and_wrong_relation_do_not_leak(self):
        sources = self.graph.paper_sources("task:main", None)[1]
        self.assertEqual(set(sources), {"p1", "p2", "p3", "p4", "p6"})
        self.assertNotIn("foreign_author", self.graph.nodes)
        self.assertNotIn("stale_author", self.graph.nodes)
        wrong = ("p5", "USES_METHOD", "task:main", dict(project_id=self.graph.project_id, edge_id="wrong", evidence_ids=[]))
        graph = QueryGraph(self.nodes, self.edges + [wrong], self.graph.project_id, self.graph.snapshot_id)
        self.assertEqual(graph.paper_sources("task:main", None)[1], sources)

    def test_parameters_and_binding_reject_ambiguous_input(self):
        for value in [0, -1, 1001, True, "10", 1.5]:
            with self.assertRaises(ValueError):
                self.params(limit=value)
        with self.assertRaises(ValueError):
            self.params(venue_edition="CVPR2099")
        with self.assertRaises(ValueError):
            self.params(topic_id="")
        params = self.params()
        params["snapshot_id"] = "old"
        with self.assertRaises(ValueError):
            self.graph.expected("Q1", params)

    def test_templates_read_only_with_exact_parameter_contract(self):
        cfg = json.loads((REPO_ROOT / CONFIG).read_text("utf-8"))
        for kind in ("Q1", "Q3"):
            self.assertTrue(template(REPO_ROOT, cfg, kind))
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for code in ["CREATE (n)", "MATCH (n) RETURN $extra", "MATCH (n) SET n.value=1"]:
                (root / "q.cypher").write_text(code)
                with self.assertRaises(ValueError):
                    template(root, dict(templates={"Q1": "q.cypher"}, parameters={}), "Q1")

    def test_http_checker_refuses_remote_or_embedded_credentials(self):
        for url in ["https://example.com", "http://remote:7474", "http://user:secret@localhost:7474", "http://localhost:7474/path"]:
            with self.assertRaises(ValueError):
                http_rows(url, "RETURN 1")

    def test_bilingual_examples_share_exact_parameters_and_answers(self):
        cases = example_cases(self.graph, EDITIONS)
        self.assertEqual(len(cases), 10)
        for left, right in [(cases[0], cases[1]), (cases[2], cases[3])]:
            self.assertEqual(left["parameters"], right["parameters"])
            self.assertEqual(self.graph.expected(left["query"], left["parameters"]), self.graph.expected(right["query"], right["parameters"]))

    def test_db_preflight_rejects_wrong_snapshot_and_content(self):
        for nodes in [[dict(labels=["Paper"], props=dict(id="p", snapshot_id="wrong"))], []]:
            with patch("src.trend.query_check.http_rows", side_effect=[([], nodes), ([], [])]):
                with self.assertRaises(ValueError):
                    db_binding("http://localhost:18674", self.graph, "0" * 64, None)


@unittest.skipUnless(os.environ.get("H11_TEST_NEO4J_HTTP"), "Set H11_TEST_NEO4J_HTTP to a dedicated local test instance")
class CypherTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.url = os.environ["H11_TEST_NEO4J_HTTP"]
        if urlsplit(cls.url).port in (None, 7474, 17474):
            raise ValueError("Refuse fixture writes on default/production HTTP ports")
        cls.project = "h11_fixture_" + uuid.uuid4().hex
        cls.nodes, cls.edges, cls.graph = fixture(cls.project)
        cls.cfg = json.loads((REPO_ROOT / CONFIG).read_text("utf-8"))
        # Only create a fresh UUID-scoped fixture; no deletion or replacement.
        for label in sorted({label for label, _ in cls.nodes}):
            records = [p for kind, p in cls.nodes if kind == label]
            http_rows(cls.url, f"UNWIND $rows AS props CREATE (n:{label}) SET n=props", {"rows": records})
        for kind in sorted({kind for _, kind, _, _ in cls.edges}):
            records = [dict(src=s, dst=d, props=p) for s, k, d, p in cls.edges if k == kind]
            http_rows(cls.url, f"UNWIND $rows AS row MATCH (a {{id:row.src}}),(b {{id:row.dst}}) "
                      f"WHERE a.project_id IN $projects AND b.project_id IN $projects CREATE (a)-[r:{kind}]->(b) SET r=row.props",
                      {"rows": records, "projects": [cls.project, "foreign_" + cls.project]})

    def check(self, kind, **overrides):
        params = self.graph.parameters(overrides.get("topic_id", "task:main"), overrides.get("venue_edition"), overrides.get("limit", 20), EDITIONS)
        columns, rows = http_rows(self.url, template(REPO_ROOT, self.cfg, kind), params)
        self.assertEqual(columns, self.cfg["result_columns"][kind])
        self.assertEqual(normalized_rows(rows), normalized_rows(self.graph.expected(kind, params)))
        return rows

    def test_q1_real_cypher_handles_all_fixture_traps(self):
        self.check("Q1")

    def test_q3_real_cypher_handles_all_fixture_traps(self):
        self.check("Q3")

    def test_limits_are_applied_after_coverage(self):
        self.check("Q1", limit=1)
        self.check("Q3", limit=1)

    def test_all_topic_types_and_edition_filter(self):
        for kind in ("Q1", "Q3"):
            for topic in ("method:one", "dataset:one", "task:other"):
                self.check(kind, topic_id=topic, venue_edition="CVPR2025")

    def test_unknown_topic_and_zero_papers(self):
        for kind in ("Q1", "Q3"):
            self.check(kind, topic_id="unknown")
            self.check(kind, topic_id="task:empty")
            self.check(kind, venue_edition="ICCV2025")

    def test_wrong_snapshot_returns_no_cross_snapshot_results(self):
        for kind in ("Q1", "Q3"):
            params = self.graph.parameters("task:main", None, 20, EDITIONS)
            params["snapshot_id"] = "snapshot:old"
            _, rows = http_rows(self.url, template(REPO_ROOT, self.cfg, kind), params)
            self.assertEqual((rows[0]["topic_exists"], rows[0]["n_topic_papers"], rows[0]["source_papers"]), (False, 0, []))


if __name__ == "__main__":
    unittest.main()
