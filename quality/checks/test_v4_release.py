"""End-to-end verification tests for synchronized v4 default release and preserved v3 artifacts."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from app.a import data as a_data
from app.lib.release import active_release
from src.analysis.reuse_sna import NON_TOPIC_EDGES, reuse_sna
from src.collect.common import REPO_ROOT
from src.graph.load_neo4j import read_snapshot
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
        sha_line = (REPO_ROOT / "outputs/trend/v4/h8_lock_882dea0c.zip.sha256").read_text("utf-8").strip()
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
        self.assertEqual(h9["reused_from"]["verified_identical_non_topic_edges"], 38453)

    def test_load_metrics_and_graph_for_default_v4_and_v3_override(self):
        env = dict(os.environ)
        env.pop("MXH_RELEASE", None)
        with patch.dict(os.environ, env, clear=True):
            bundle_v4 = a_data.load_metrics(REPO_ROOT)
            graph_v4 = a_data.load_graph(REPO_ROOT)
            self.assertEqual(len(bundle_v4["tables"]["topic_share"]), 720)
            self.assertEqual(bundle_v4["summary"]["topic_count"], 144)
            self.assertEqual(graph_v4.snapshot_id, bundle_v4["config"]["snapshot_id"])
            self.assertIn("882dea0c", graph_v4.snapshot_id)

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
            self.assertIn("882dea0c", store.snapshot_id())
            self.assertEqual(len(store.table("topic_share")), 720)
            self.assertEqual(len(store.table("topic_leaders")), 12037)
            self.assertEqual(len(store.lexicon()["topics"]), 144)

    def test_rag_store_bidirectional_release_switch(self):
        base = dict(os.environ)
        base.pop("MXH_RELEASE", None)
        with patch.dict(os.environ, base, clear=True):
            v4_first = Store(root=REPO_ROOT)
            self.assertIn("882dea0c", v4_first.snapshot_id())
            self.assertEqual(len(v4_first.table("topic_share")), 720)
            self.assertEqual(len(v4_first.lexicon()["topics"]), 144)

        with patch.dict(os.environ, {**base, "MXH_RELEASE": "v3"}, clear=True):
            v3_mid = Store(root=REPO_ROOT)
            self.assertIn("7a183262", v3_mid.snapshot_id())
            self.assertEqual(len(v3_mid.table("topic_share")), 605)
            self.assertEqual(len(v3_mid.lexicon()["topics"]), 121)

        with patch.dict(os.environ, {**base, "MXH_RELEASE": "v4"}, clear=True):
            v4_back = Store(root=REPO_ROOT)
            self.assertIn("882dea0c", v4_back.snapshot_id())
            self.assertEqual(len(v4_back.table("topic_share")), 720)
            self.assertEqual(len(v4_back.lexicon()["topics"]), 144)

    def test_reuse_sna_rejects_cites_edge_tamper(self):
        self.assertIn("CITES", NON_TOPIC_EDGES)
        v3_dir = REPO_ROOT / "data/processed/mxh_cv_trend/graph"
        v4_dir = REPO_ROOT / "data/processed/mxh_cv_trend_v4/graph"
        v3_loaded = read_snapshot(v3_dir, "mxh_cv_trend")
        v4_manifest, v4_nodes, v4_rels = read_snapshot(v4_dir, "mxh_cv_trend")
        drop_idx = next(i for i, (_, kind, _, _) in enumerate(v4_rels) if kind == "CITES")
        tampered_rels = [rel for i, rel in enumerate(v4_rels) if i != drop_idx]

        def fake_read_snapshot(graph_dir, project_id):
            if Path(graph_dir).resolve() == v3_dir.resolve():
                return v3_loaded
            return v4_manifest, v4_nodes, tampered_rels

        with patch("src.analysis.reuse_sna.read_snapshot", side_effect=fake_read_snapshot):
            with self.assertRaisesRegex(ValueError, "differs between v3 and v4"):
                reuse_sna(REPO_ROOT, "config/trend_sna_v4.json")

    def test_h9_h12_git_provenance(self):
        h9 = json.loads((REPO_ROOT / "outputs/trend/v4/sna/manifest.json").read_text("utf-8"))
        h12 = json.loads((REPO_ROOT / "outputs/trend/v4/embed/manifest.json").read_text("utf-8"))
        self.assertTrue(h9.get("code_commit"))
        self.assertTrue(h12.get("code_commit"))
        self.assertIn("src/analysis/reuse_sna.py", {entry["path"] for entry in h9["code"]})
        self.assertEqual(h12["runtime"]["path"], "outputs/trend/v4/embed/runtime_h12.json")

        if (REPO_ROOT / ".git").exists():
            for manifest in (h9, h12):
                commit = manifest["code_commit"]
                entries = [*manifest["code"], manifest["config"]]
                for entry in entries:
                    blob = subprocess.check_output(
                        ["git", "show", f"{commit}:{entry['path']}"],
                        cwd=REPO_ROOT,
                    )
                    self.assertEqual(
                        hashlib.sha256(blob.replace(b"\r\n", b"\n")).hexdigest(),
                        entry["sha256"],
                        msg=f"Provenance mismatch for {entry['path']} at {commit}",
                    )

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
