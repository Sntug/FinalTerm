"""End-to-end verification tests for synchronized v4 default release and preserved v3 artifacts."""
import hashlib
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from app.a import data as a_data
from app.lib.release import active_release
from src.collect.common import REPO_ROOT
from src.rag.data import Store


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class V4ReleaseTests(unittest.TestCase):
    def test_active_release_defaults_to_v4_and_supports_v3_override(self):
        env = dict(os.environ)
        env.pop("MXH_RELEASE", None)
        with patch.dict(os.environ, env, clear=True):
            self.assertEqual(active_release(REPO_ROOT)["name"], "v4")
            self.assertEqual(active_release(REPO_ROOT)["a_pages"], "config/a_pages_v4.json")
        with patch.dict(os.environ, {"MXH_RELEASE": "v3"}):
            self.assertEqual(active_release(REPO_ROOT)["name"], "v3")
            self.assertEqual(active_release(REPO_ROOT)["a_pages"], "config/a_pages_v1.json")

    def test_v4_restore_zip_and_downstream_manifests_match(self):
        sha_line = (REPO_ROOT / "outputs/trend/v4/h8_lock_b1f206d9.zip.sha256").read_text("utf-8").strip()
        expected_sha, zip_name = sha_line.split()
        self.assertEqual(_sha256(REPO_ROOT / "outputs/trend/v4" / zip_name), expected_sha)

        pages = json.loads((REPO_ROOT / "config/a_pages_v4.json").read_text("utf-8"))
        h8 = json.loads((REPO_ROOT / "data/processed/mxh_cv_trend_v4/graph/snapshot_manifest.json").read_text("utf-8"))
        h9 = json.loads((REPO_ROOT / "outputs/trend/v4/sna/manifest.json").read_text("utf-8"))
        h10a = json.loads((REPO_ROOT / "outputs/trend/v4/metrics/metrics_manifest.json").read_text("utf-8"))
        h10b = json.loads((REPO_ROOT / "outputs/trend/v4/metrics/topic_leaders_manifest.json").read_text("utf-8"))
        h11 = json.loads((REPO_ROOT / "outputs/trend/v4/h11_a/manifest.json").read_text("utf-8"))
        h12 = json.loads((REPO_ROOT / "outputs/trend/v4/embed/manifest.json").read_text("utf-8"))

        sid, chash = pages["snapshot_id"], pages["content_sha256"]
        self.assertEqual(h8["snapshot_id"], sid)
        for m in (h9, h10a, h10b, h11, h12):
            self.assertEqual((m["snapshot_id"], m["content_sha256"]), (sid, chash))
        self.assertEqual(_sha256(REPO_ROOT / pages["metrics_manifest"]), pages["metrics_manifest_sha256"])
        self.assertEqual(_sha256(REPO_ROOT / pages["query_manifest"]), pages["query_manifest_sha256"])
        self.assertEqual(h9["reused_from"]["verified_identical_non_topic_nodes"], 9020)
        self.assertEqual(h9["reused_from"]["verified_identical_non_topic_edges"], 37760)

    def test_load_metrics_and_graph_for_default_v4_and_v3_override(self):
        env = dict(os.environ)
        env.pop("MXH_RELEASE", None)
        with patch.dict(os.environ, env, clear=True):
            bundle_v4 = a_data.load_metrics(REPO_ROOT)
            graph_v4 = a_data.load_graph(REPO_ROOT)
            self.assertEqual(len(bundle_v4["tables"]["topic_share"]), 720)
            self.assertEqual(bundle_v4["summary"]["topic_count"], 144)
            self.assertEqual(graph_v4.snapshot_id, bundle_v4["config"]["snapshot_id"])
            self.assertIn("b1f206d9", graph_v4.snapshot_id)

        with patch.dict(os.environ, {"MXH_RELEASE": "v3"}):
            bundle_v3 = a_data.load_metrics(REPO_ROOT)
            self.assertEqual(len(bundle_v3["tables"]["topic_share"]), 605)
            self.assertEqual(bundle_v3["summary"]["topic_count"], 121)
            if (REPO_ROOT / "data/processed/mxh_cv_trend/graph/nodes.csv").is_file():
                graph_v3 = a_data.load_graph(REPO_ROOT)
                self.assertIn("7a183262", graph_v3.snapshot_id)

    def test_rag_store_defaults_to_v4(self):
        env = dict(os.environ)
        env.pop("MXH_RELEASE", None)
        with patch.dict(os.environ, env, clear=True):
            store = Store(root=REPO_ROOT)
            self.assertIn("b1f206d9", store.snapshot_id())
            self.assertEqual(len(store.table("topic_share")), 720)
            self.assertEqual(len(store.table("topic_leaders")), 12001)
            self.assertEqual(len(store.lexicon()["topics"]), 144)

    def test_v3_locked_artifacts_remain_unmodified(self):
        r5 = json.loads((REPO_ROOT / "config/a_r5_evaluation_v1.json").read_text("utf-8"))
        for key in ("freeze", "protocol", "runtime_patch", "h7_manifest", "h8_manifest", "R1"):
            ref = r5["sources"][key]
            raw = (REPO_ROOT / ref["path"]).read_bytes()
            self.assertIn(ref["sha256"], (_sha256(REPO_ROOT / ref["path"]), hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()))
        v3_zip = (REPO_ROOT / "outputs/trend/h8_lock_7a183262.zip.sha256").read_text("utf-8").split()[0]
        self.assertEqual(_sha256(REPO_ROOT / "outputs/trend/h8_lock_7a183262.zip"), v3_zip)

    def test_streamlit_pages_smoke_on_default_v4(self):
        env = dict(os.environ)
        env.pop("MXH_RELEASE", None)
        with patch.dict(os.environ, env, clear=True):
            app = AppTest.from_file(str(REPO_ROOT / "app/Home.py"), default_timeout=30)
            app.run()
            self.assertEqual([e.value for e in app.exception], [])
            for page in ("pages/1_Xu_huong.py", "pages/2a_Chu_de.py"):
                with self.subTest(page=page):
                    app.switch_page(page)
                    app.run()
                    self.assertEqual([e.value for e in app.exception], [])


if __name__ == "__main__":
    unittest.main()
