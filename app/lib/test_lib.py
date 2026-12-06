import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib import load_table
from lib.data import TABLES, query_path, table_path
from lib.subgraph import subgraph_html
from lib.theme import THEME

NODES = [
    {"id": "p1", "label": "Paper", "name": "Alpha Paper", "cvf_url": "https://example.org/p1"},
    {"id": "a1", "label": "Author", "name": "Ada Author"},
]
EDGES = [{"source": "a1", "target": "p1", "type": "AUTHORED"}]


class LibTest(unittest.TestCase):
    def test_query_name_rejects_paths(self):
        for bad in ("../x", "a/b", "a\\b", "", "x.cypher"):
            with self.assertRaises(ValueError):
                query_path(bad)
        self.assertTrue(query_path("count_by_type").exists())
        self.assertTrue(query_path("trend_count_by_type").exists())

    def test_driver_has_short_timeouts(self):
        from lib import data
        data._driver.clear()
        self.addCleanup(data._driver.clear)
        with mock.patch.dict("os.environ", {"NEO4J_PASSWORD": "x"}), mock.patch("neo4j.GraphDatabase.driver") as make:
            data._driver()
        kwargs = make.call_args.kwargs
        for key in ("connection_timeout", "connection_acquisition_timeout", "max_transaction_retry_time"):
            self.assertLessEqual(kwargs[key], 5)

    def test_load_table_registry(self):
        self.assertTrue(table_path("communities").as_posix().endswith("outputs/trend/sna/communities.csv"))
        with self.assertRaises(KeyError):
            load_table("nope")
        with mock.patch.dict(TABLES, {"topic_leaders": "outputs/trend/metrics/missing.csv"}), \
                self.assertRaises(FileNotFoundError) as cm:
            load_table("topic_leaders")
        self.assertIn("not available yet", str(cm.exception))

    def test_render_subgraph_html(self):
        html = subgraph_html(NODES + EDGES)
        for s in ("Alpha Paper", "Ada Author", "AUTHORED", "https://example.org/p1", THEME["label_colors"]["Paper"], '"arrows": "to"', "network.on('click'"):
            self.assertIn(s, html)

    def test_subgraph_dedupes_edges_and_sets_height(self):
        html = subgraph_html(NODES + EDGES + EDGES, height=600)
        self.assertEqual(html.count('"label": "AUTHORED"'), 1)
        self.assertIn("height: 580px", html)


if __name__ == "__main__":
    unittest.main()
