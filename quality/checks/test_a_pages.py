"""A UI: frozen inputs, filter semantics, guarded joins, widgets and empty cases."""
import copy
import csv
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest
from app.a import data, ui
from src.clean.text import sha256
from src.collect.common import json_bytes, record_bytes, within
from quality.checks.test_trend_queries import fixture

ROOT = data.ROOT


class DataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = data.load_metrics(ROOT)
        cls.graph = data.load_graph(ROOT)

    def test_csv_false_is_false_and_zero_denominator_is_null(self):
        body = b'gate_passed,is_candidate,x,n,share,reasons\nFalse,False,0,0,,[]\n'
        row = data.read_table(body)[0]
        self.assertIs(row["gate_passed"], False)
        self.assertIs(row["is_candidate"], False)
        self.assertIsNone(row["share"])
        with self.assertRaises(data.DataError):
            data.read_table(body.replace(b'False,False', b'false,False'))

    def test_all_605_topic_counts_match_actual_h8(self):
        rows = self.bundle["tables"]["topic_share"]
        self.assertEqual(len(rows), 605)
        for row in rows:
            self.assertEqual(len(self.graph.paper_sources(row["topic_id"], row["edition"])[1]), row["x"])
            self.assertEqual(row["n"], 350)

    def test_ui_filter_never_recomputes_bh_or_denominators(self):
        rows = [r for r in self.bundle["tables"]["topic_change"] if r["pair_id"] == "CVPR2025_2026"]
        original = next(r for r in rows if r["topic_id"] == "method:diffusion-model")
        filtered = data.filter_topics(rows, "Method", "DIFFUSION", limit=1)
        self.assertEqual(filtered, [original])
        self.assertEqual(filtered[0]["bh_family_size"], 121)
        self.assertAlmostEqual(filtered[0]["q_value"], 0.006193908674823426)
        self.assertEqual((filtered[0]["n_before"], filtered[0]["n_after"]), (350, 350))
        self.assertEqual(data.filter_topics(rows, search="there-is-no-such-topic"), [])

    def test_all_editions_use_1750_denominator_not_topic_paper_count(self):
        self.assertEqual(data.topic_share(self.bundle, "method:diffusion-model", None)["n"], 1750)
        self.assertEqual(data.topic_share(self.bundle, "method:diffusion-model", None)["x"], 57)
        self.assertEqual(data.topic_share(self.bundle, "method:diffusion-model", "CVPR2025")["x"], 21)

    def copy_metric_inputs(self, root):
        cfg = data.config(ROOT)
        manifest = json.loads((ROOT / cfg["metrics_manifest"]).read_text("utf-8"))
        metric_cfg = json.loads((ROOT / manifest["config_path"]).read_text("utf-8"))
        paths = [data.CONFIG, cfg["metrics_manifest"], cfg["graph_manifest"], manifest["config_path"],
                 metric_cfg["lock_report"], metric_cfg["h7_manifest"]]
        paths += [(Path(cfg["metrics_manifest"]).parent / entry["path"]).as_posix() for entry in manifest["files"]]
        for name in paths:
            dest = within(root, name)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, dest)

    def test_metrics_work_without_graph_tables_but_tampering_is_blocked(self):
        with tempfile.TemporaryDirectory(prefix="a-pages-test-", dir=ROOT / ".venv-a4") as folder:
            root = Path(folder).resolve()
            self.assertTrue(root.is_relative_to(ROOT / ".venv-a4"))
            self.copy_metric_inputs(root)
            self.assertEqual(len(data.load_metrics(root)["tables"]["topic_share"]), 605)
            sig = data.signature(root)
            path = root / "outputs/trend/metrics/topic_share.csv"
            path.write_bytes(path.read_bytes().replace(b"CVPR2024", b"CVPR2099", 1))
            self.assertNotEqual(sig, data.signature(root))
            with self.assertRaises(data.DataError):
                data.load_metrics(root)

    def test_other_snapshot_and_receipt_tamper_are_blocked(self):
        with tempfile.TemporaryDirectory(prefix="a-pages-test-", dir=ROOT / ".venv-a4") as folder:
            root = Path(folder).resolve()
            self.assertTrue(root.is_relative_to(ROOT / ".venv-a4"))
            self.copy_metric_inputs(root)
            cfg = data.config(root)
            cfg["snapshot_id"] = "snapshot:wrong"
            (root / data.CONFIG).write_bytes(json_bytes(cfg))
            with self.assertRaisesRegex(data.DataError, "snapshot khác"):
                data.load_metrics(root)
            cfg["snapshot_id"] = self.bundle["config"]["snapshot_id"]
            (root / data.CONFIG).write_bytes(json_bytes(cfg))
            receipt = root / "outputs/trend/snapshot_check.json"
            receipt.write_bytes(receipt.read_bytes() + b"\n")
            with self.assertRaises(data.DataError):
                data.load_metrics(root)

    def test_paper_subgraph_uses_real_directions_and_same_paper_affiliation(self):
        _, _, graph = fixture()
        records, shown = data.paper_graph(graph, "p4", "task:main")
        self.assertNotIn("iFR", {r["id"] for r in records if "id" in r})
        records, shown = data.paper_graph(graph, "p1", "task:main", max_nodes=4)
        ids = {r["id"] for r in records if "id" in r}
        self.assertLessEqual(len(ids), 4)
        for row in records:
            if "source" in row:
                self.assertIn(row["source"], ids)
                self.assertIn(row["target"], ids)
                if row["type"] == "AUTHORED":
                    self.assertEqual(row["target"], "p1")
        with self.assertRaises(data.DataError):
            data.paper_graph(graph, "p1", "task:main", max_nodes=1)

    def test_evidence_ids_and_text_match_selected_paper(self):
        source = next(iter(self.graph.paper_sources("method:diffusion-model", "CVPR2025")[1].values()))
        ids = [eid for edge in source["topic_edges"] for eid in edge["evidence_ids"]]
        rows = data.evidence(ROOT, source["paper_id"], ids)
        self.assertEqual({r["evidence_id"] for r in rows}, set(ids))
        abstract = self.graph.nodes[source["paper_id"]]["abstract"]
        for row in rows:
            self.assertEqual(row["paper_id"], source["paper_id"])
            self.assertTrue(row["source_url"])
            self.assertEqual(abstract[row["start_char"]:row["end_char"]], row["evidence_text"])

    def optional_root(self, root, graph):
        cfg = data.config(ROOT)
        cfg.update(project_id=graph.project_id, snapshot_id=graph.snapshot_id, content_sha256="fixture-content")
        target = within(root, data.CONFIG)
        target.parent.mkdir(parents=True)
        target.write_bytes(json_bytes(cfg))
        return cfg

    def test_real_stale_h9_and_unbound_h12_are_not_displayed(self):
        self.assertEqual(data.related_groups(ROOT, self.graph, "method:diffusion-model", None), ("mismatch", []))
        self.assertEqual(data.similar_topics(ROOT, self.graph, "method:diffusion-model"), ("missing", []))

    def test_bound_h9_deduplicates_papers_shared_by_members(self):
        _, _, graph = fixture()
        with tempfile.TemporaryDirectory(prefix="a-pages-test-", dir=ROOT / ".venv-a4") as folder:
            root = Path(folder).resolve()
            self.assertTrue(root.is_relative_to(ROOT / ".venv-a4"))
            cfg = self.optional_root(root, graph)
            members = [dict(author_id=f"a{i}", community_id="G1" if i <= 2 else "G" + str(i)) for i in range(1, 7)]
            summary = dict(snapshot=dict(project_id=graph.project_id, snapshot_id=graph.snapshot_id, content_hash=cfg["content_sha256"]))
            path = root / cfg["h9_summary"]
            path.parent.mkdir(parents=True)
            path.write_bytes(json_bytes(summary))
            (root / cfg["h9_members"]).write_bytes(record_bytes("members.csv", ["author_id", "community_id"], members))
            state, rows = data.related_groups(root, graph, "task:main", None)
            self.assertEqual(state, "ready")
            first = next(r for r in rows if r["community_id"] == "G1")
            self.assertEqual((first["n_topic_papers"], first["n_group_papers"]), (2, 2))
            (root / cfg["h9_members"]).write_bytes(record_bytes("members.csv", ["author_id", "community_id"], members + [members[0]]))
            self.assertEqual(data.related_groups(root, graph, "task:main", None), ("invalid", []))

    def test_h12_requires_matching_snapshot_hash_and_unique_rank(self):
        _, _, graph = fixture()
        with tempfile.TemporaryDirectory(prefix="a-pages-test-", dir=ROOT / ".venv-a4") as folder:
            root = Path(folder).resolve()
            self.assertTrue(root.is_relative_to(ROOT / ".venv-a4"))
            cfg = self.optional_root(root, graph)
            rows = [dict(topic_id="task:main", similar_topic_id="method:one", rank=1, cosine=.5),
                    dict(topic_id="task:main", similar_topic_id="dataset:one", rank=2, cosine=.3)]
            path = root / cfg["h12_similar"]
            path.parent.mkdir(parents=True)
            def write():
                body = record_bytes("similar.csv", list(rows[0]), rows)
                path.write_bytes(body)
                meta = dict(snapshot_id=cfg["snapshot_id"], content_sha256=cfg["content_sha256"], files=[dict(path="similar_topics.csv", sha256=sha256(body))])
                (root / cfg["h12_manifest"]).write_bytes(json_bytes(meta))
            write()
            state, result = data.similar_topics(root, graph, "task:main")
            self.assertEqual(state, "ready")
            self.assertEqual([r["rank"] for r in result], [1, 2])
            path.write_bytes(path.read_bytes() + b"\n")
            self.assertEqual(data.similar_topics(root, graph, "task:main"), ("invalid", []))
            rows[1]["rank"] = 1
            write()
            self.assertEqual(data.similar_topics(root, graph, "task:main"), ("invalid", []))

    def test_neo4j_mismatch_is_blocked_and_errors_do_not_echo_secrets(self):
        with patch.dict(os.environ, {"A_PAGES_NEO4J_HTTP": "http://127.0.0.1:18674"}), \
             patch("src.trend.query_check.db_binding", side_effect=RuntimeError("secret-password-value")):
            with self.assertRaises(data.DataError) as caught:
                data.bound_queries(ROOT, self.graph, "method:diffusion-model", "CVPR2025", 5, "neo4j")
            self.assertNotIn("secret-password-value", str(caught.exception))

    @unittest.skipUnless(os.environ.get("A_PAGES_TEST_HTTP"), "Set explicit local H8 test URL")
    def test_live_neo4j_answers_match_snapshot_mode(self):
        with patch.dict(os.environ, {"A_PAGES_NEO4J_HTTP": os.environ["A_PAGES_TEST_HTTP"]}):
            expected = data.bound_queries(ROOT, self.graph, "method:diffusion-model", "CVPR2025", 5)
            self.assertEqual(data.bound_queries(ROOT, self.graph, "method:diffusion-model", "CVPR2025", 5, "neo4j"), expected)


class PageTests(unittest.TestCase):
    def app(self, page, query=None, initial=None):
        app = AppTest.from_file(str(ROOT / "app/Home.py"), default_timeout=60)
        if query:
            app.query_params.update(query)
        if initial:
            for key, value in initial.items():
                app.session_state[key] = value
        app.switch_page("pages/" + page).run()
        self.assertEqual([e.message for e in app.exception], [])
        return app

    def test_trend_default_metrics_and_three_pair_options(self):
        app = self.app("1_Xu_huong.py")
        self.assertEqual(app.selectbox(key="a_pair").value, "CVPR2025_2026")
        self.assertEqual([m.value for m in app.metric], ["350/350", "121", "234/350", "1"])
        self.assertEqual(len(app.tabs), 4)

    def test_change_venue_resets_incompatible_periods(self):
        app = self.app("1_Xu_huong.py")
        app.selectbox(key="a_venue").select("ICCV").run()
        self.assertEqual([e.message for e in app.exception], [])
        self.assertEqual(app.selectbox(key="a_pair").value, "ICCV2023_2025")
        self.assertEqual(app.selectbox(key="a_edition").value, "ICCV2025")

    def test_back_link_restores_iccv_context(self):
        app = self.app("1_Xu_huong.py", dict(venue_edition="ICCV2025"), initial={"a_venue": "CVPR"})
        self.assertEqual(app.selectbox(key="a_venue").value, "ICCV")
        self.assertEqual(app.selectbox(key="a_edition").value, "ICCV2025")

    def test_type_and_search_filter_keep_q_value(self):
        app = self.app("1_Xu_huong.py")
        app.selectbox(key="a_kind").select("Method").run()
        app.text_input(key="a_search").input("diffusion").run()
        self.assertEqual([e.message for e in app.exception], [])
        frame = next(d.value for d in app.dataframe if "q" in d.value.columns)
        row = frame.loc[frame["Chủ đề"] == "Diffusion Model"]
        self.assertEqual(len(row), 1)
        self.assertAlmostEqual(row.iloc[0]["q"], 0.006193908674823426)

    def test_search_empty_and_emerging_empty_are_honest(self):
        app = self.app("1_Xu_huong.py")
        app.text_input(key="a_search").input("not-a-real-topic").run()
        self.assertEqual([e.message for e in app.exception], [])
        self.assertEqual(app.metric[1].value, "0")
        self.assertTrue(any("Chưa có chủ đề" in item.value for item in app.info))

    def test_gate_fail_and_zero_denominator_render_without_claims(self):
        bundle = copy.deepcopy(data.load_metrics(ROOT))
        for row in bundle["tables"]["comparability"]:
            if row["pair_id"] == "CVPR2025_2026":
                row.update(gate_passed=False, reasons=["after:empty_denominator"])
        for row in bundle["tables"]["topic_change"]:
            if row["pair_id"] == "CVPR2025_2026":
                row.update(label="chỉ mô tả", delta_pp=None, p_value=None, q_value=None)
        for row in bundle["tables"]["topic_share"]:
            if row["edition"] == "CVPR2026":
                row.update(x=0, n=0, share=None, wilson95_low=None, wilson95_high=None)
        bundle["summary"]["editions"]["CVPR2026"].update(n=0, papers_without_topic=0)
        with patch("app.a.ui.get_metrics", return_value=bundle):
            app = self.app("1_Xu_huong.py", initial={"a_pair": "CVPR2025_2026", "a_edition": "CVPR2026"})
        self.assertEqual(app.metric[0].value, "0/350")
        self.assertEqual(app.metric[3].value, "0")
        self.assertTrue(any("Chỉ mô tả" in x.value for x in app.warning))

    def test_topic_deep_link_counts_and_scope_change(self):
        app = self.app("2a_Chu_de.py", dict(topic_id="method:diffusion-model", venue_edition="CVPR2025"))
        self.assertEqual(app.metric[0].value, "21/350")
        app.selectbox(key="a_topic_edition").select(None).run()
        self.assertEqual([e.message for e in app.exception], [])
        self.assertEqual(app.metric[0].value, "57/1750")
        self.assertEqual(app.query_params["venue_edition"], "all")

    def test_invalid_topic_link_does_not_silently_choose_another(self):
        app = self.app("2a_Chu_de.py", dict(topic_id="missing-id"))
        self.assertEqual(len(app.metric), 0)
        self.assertIsNone(app.selectbox(key="a_topic_id").value)
        self.assertTrue(any("không có" in x.value for x in app.warning))

    def test_topic_link_can_cross_a_previously_selected_type(self):
        app = self.app("2a_Chu_de.py", dict(topic_id="task:image-generation", venue_edition="CVPR2025"), initial={"a_topic_kind": "Method"})
        self.assertEqual(app.selectbox(key="a_topic_id").value, "task:image-generation")
        self.assertEqual(app.selectbox(key="a_topic_kind").value, "all")
        self.assertTrue(app.metric)

    def test_topic_zero_papers_keeps_350_denominator(self):
        app = self.app("2a_Chu_de.py", dict(topic_id="dataset:ade20k", venue_edition="CVPR2024"))
        self.assertEqual([m.value for m in app.metric], ["0/350", "0.0%", "0/0", "0/0"])
        self.assertTrue(any("Chưa thấy bài" in x.value for x in app.info))

    def test_stale_related_data_has_empty_state_not_fake_results(self):
        app = self.app("2a_Chu_de.py", dict(topic_id="method:diffusion-model", venue_edition="CVPR2025"))
        self.assertTrue(any("Chưa có dữ liệu chủ đề tương tự" in x.value for x in app.info))
        self.assertTrue(any("Chưa có phân nhóm" in x.value for x in app.info))

    def test_neo4j_failure_does_not_leave_stale_counts_on_screen(self):
        app = self.app("2a_Chu_de.py", dict(topic_id="method:diffusion-model", venue_edition="CVPR2025"))
        with patch("app.a.ui.query_results", side_effect=data.DataError("Neo4j không đúng H8")):
            app.radio(key="a_query_mode").set_value("neo4j").run()
        self.assertEqual([e.message for e in app.exception], [])
        self.assertEqual(len(app.metric), 0)
        self.assertTrue(any("không đúng H8" in x.value for x in app.error))


if __name__ == "__main__":
    unittest.main()
