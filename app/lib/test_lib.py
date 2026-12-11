import os
import shutil
import subprocess
import sys
import tempfile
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
        from lib.release import active_release
        self.assertTrue(table_path("communities").as_posix().endswith(active_release()["tables"]["communities"]))
        for version in ("v4", "v5"):
            with mock.patch.dict("os.environ", {"MXH_RELEASE": version}):
                self.assertTrue(table_path("communities").as_posix().endswith(f"outputs/trend/{version}/sna/communities.csv"))
        with mock.patch.dict("os.environ", {"MXH_RELEASE": "v3"}):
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
        self.assertEqual(html.count('"title": "AUTHORED"'), 1)
        self.assertIn("height: 580px", html)

    def test_stop_sh_uses_pid_and_path_checks_without_pkill(self):
        root = Path(__file__).resolve().parents[2]
        stop_text = (root / "stop.sh").read_text(encoding="utf-8")
        self.assertNotIn("pkill", stop_text)
        self.assertIn(".streamlit_app.pid", stop_text)
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            other = Path(tmp) / "other_neo4j"
            (repo / ".neo4j-pilot/bin").mkdir(parents=True)
            (other / "bin").mkdir(parents=True)
            shutil.copy2(root / "stop.sh", repo / "stop.sh")
            marker_other = Path(tmp) / "other_stopped"
            marker_repo = Path(tmp) / "repo_stopped"
            for d, marker in ((other, marker_other), (repo / ".neo4j-pilot", marker_repo)):
                script = d / "bin/neo4j"
                script.write_text(f"#!/usr/bin/env bash\n[ \"$1\" = stop ] && touch '{marker}'\n", encoding="utf-8")
                script.chmod(0o755)
            link = Path(tmp) / "neo4j_link"
            link.symlink_to(other)
            sleeper = subprocess.Popen(["sleep", "30"])
            try:
                (repo / ".streamlit_app.pid").write_text(f"{sleeper.pid}\n", encoding="utf-8")
                env = {**os.environ, "NEO4J_LINK": str(link)}
                res = subprocess.run(["bash", str(repo / "stop.sh")], capture_output=True, text=True, env=env, check=True)
                self.assertIsNone(sleeper.poll())
                self.assertFalse(marker_other.exists())
                self.assertFalse(marker_repo.exists())
                self.assertIn("không phải app của checkout này", res.stdout)
                link.unlink()
                link.symlink_to(repo / ".neo4j-pilot")
                subprocess.run(["bash", str(repo / "stop.sh")], capture_output=True, text=True, env=env, check=True)
                self.assertTrue(marker_repo.exists())
                self.assertFalse(marker_other.exists())
            finally:
                sleeper.terminate()
                sleeper.wait()


if __name__ == "__main__":
    unittest.main()
