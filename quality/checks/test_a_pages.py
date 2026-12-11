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
_ORIG_RELEASE = None
_ORIG_CONFIG = None


def setUpModule():
    global _ORIG_RELEASE, _ORIG_CONFIG
    _ORIG_RELEASE = os.environ.get("MXH_RELEASE")
    _ORIG_CONFIG = data.CONFIG
    os.environ["MXH_RELEASE"] = "v3"
    data.CONFIG = "config/a_pages_v1.json"


def tearDownModule():
    if _ORIG_RELEASE is None:
        os.environ.pop("MXH_RELEASE", None)
    else:
        os.environ["MXH_RELEASE"] = _ORIG_RELEASE
    if _ORIG_CONFIG is not None:
        data.CONFIG = _ORIG_CONFIG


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

    def test_real_h9_h12_are_ready_on_locked_h8(self):
        state, groups = data.related_groups(ROOT, self.graph, "method:diffusion-model", "CVPR2025")
        self.assertEqual(state, "ready")
        self.assertTrue(groups)
        state, topics = data.similar_topics(ROOT, self.graph, "method:diffusion-model")
        self.assertEqual(state, "ready")
        self.assertTrue(topics)

    def test_missing_and_stale_related_inputs_are_isolated_fixtures(self):
        with tempfile.TemporaryDirectory(prefix="a-pages-test-", dir=ROOT / ".venv-a4") as folder:
            root = Path(folder)
            cfg = self.optional_root(root, self.graph)
            self.assertEqual(data.related_groups(root, self.graph, "method:diffusion-model", None), ("missing", []))
            self.assertEqual(data.similar_topics(root, self.graph, "method:diffusion-model"), ("missing", []))
            for key in ("h9_summary", "h9_members", "h12_manifest"):
                (root / cfg[key]).parent.mkdir(parents=True, exist_ok=True)
            (root / cfg["h9_summary"]).write_bytes(json_bytes(dict(snapshot=dict(project_id="old", snapshot_id="old", content_hash="old"))))
            (root / cfg["h9_members"]).write_text("author_id,community_id\na,L001\n", encoding="utf8")
            (root / cfg["h12_manifest"]).write_bytes(json_bytes(dict(snapshot_id="old", content_sha256="old")))
            self.assertEqual(data.related_groups(root, self.graph, "method:diffusion-model", None), ("mismatch", []))
            self.assertEqual(data.similar_topics(root, self.graph, "method:diffusion-model"), ("mismatch", []))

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
        self.assertEqual(app.selectbox(key="a_pair").value, "CVPR2025_2026")
        app.selectbox(key="a_change_venue").select("ICCV").run()
        self.assertEqual(app.selectbox(key="a_pair").value, "ICCV2023_2025")
        self.assertEqual(app.selectbox(key="a_edition").value, "ICCV2025")

    def test_back_link_restores_iccv_context(self):
        app = self.app("1_Xu_huong.py", dict(venue_edition="ICCV2025"), initial={"a_venue": "CVPR"})
        self.assertEqual(app.selectbox(key="a_venue").value, "ICCV")
        self.assertEqual(app.selectbox(key="a_edition").value, "ICCV2025")

    def test_type_and_search_filter_keep_q_value(self):
        app = self.app("1_Xu_huong.py")
        app.selectbox(key="a_change_kind").select("Method").run()
        app.text_input(key="a_change_search").input("diffusion").run()
        self.assertEqual([e.message for e in app.exception], [])
        frame = next(d.value for d in app.dataframe if "Kiểm định đã hiệu chỉnh (q)" in d.value.columns)
        row = frame.loc[frame["Chủ đề"] == "Diffusion Model"]
        self.assertEqual(len(row), 1)
        self.assertAlmostEqual(row.iloc[0]["Kiểm định đã hiệu chỉnh (q)"], 0.006193908674823426)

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
        with patch("app.a.data.similar_topics", return_value=("mismatch", [])), \
             patch("app.a.data.related_groups", return_value=("mismatch", [])):
            app = self.app("2a_Chu_de.py", dict(topic_id="method:diffusion-model", venue_edition="CVPR2025"))
        self.assertTrue(any("Chưa có dữ liệu chủ đề tương tự" in x.value for x in app.info))
        self.assertTrue(any("Chưa có phân nhóm" in x.value for x in app.info))

    def test_bound_related_data_has_results_instead_of_missing_messages(self):
        app = self.app("2a_Chu_de.py", dict(topic_id="method:diffusion-model", venue_edition="CVPR2025"))
        self.assertFalse(any("Chưa có dữ liệu chủ đề tương tự" in x.value or "Chưa có phân nhóm" in x.value for x in app.info))
        self.assertTrue(any("Bài chủ đề / bài nhóm" in d.value.columns for d in app.dataframe))

    def test_group_back_link_aliases_preserve_topic_and_period(self):
        app = self.app("2a_Chu_de.py", dict(topic="method:diffusion-model", edition="CVPR2025"))
        self.assertEqual(app.selectbox(key="a_topic_id").value, "method:diffusion-model")
        self.assertEqual(app.selectbox(key="a_topic_edition").value, "CVPR2025")
        self.assertEqual(app.metric[0].value, "21/350")

    def test_canonical_topic_link_wins_over_legacy_alias(self):
        app = self.app("2a_Chu_de.py", dict(topic="dataset:ade20k", edition="CVPR2024",
                                           topic_id="method:diffusion-model", venue_edition="CVPR2025"))
        self.assertEqual(app.selectbox(key="a_topic_id").value, "method:diffusion-model")
        self.assertEqual(app.selectbox(key="a_topic_edition").value, "CVPR2025")

    def test_group_link_uses_B_parameters_and_all_editions_do_not_silently_narrow(self):
        app = self.app("2a_Chu_de.py", dict(topic_id="method:diffusion-model", venue_edition="CVPR2025"))
        links = [e.proto for e in app.get("page_link") if e.proto.label.startswith("Mở nhóm ")]
        self.assertEqual(len(links), 1)
        from urllib.parse import parse_qs
        params = parse_qs(links[0].query_string)
        self.assertEqual(params["edition"], ["CVPR2025"])
        self.assertEqual(params["topic"], ["method:diffusion-model"])
        self.assertTrue(params["community"][0].startswith(("L", "C", "S")))
        app = self.app("2a_Chu_de.py", dict(topic_id="method:diffusion-model", venue_edition="all"))
        self.assertFalse(any(e.proto.label.startswith("Mở nhóm ") for e in app.get("page_link")))
        self.assertTrue(any("Chọn một kỳ nghiên cứu" in e.value for e in app.caption))

    def test_group_page_receives_the_generated_link_context(self):
        from urllib.parse import parse_qs
        from app.test_pages_b import page as group_page
        app = self.app("2a_Chu_de.py", dict(topic_id="method:diffusion-model", venue_edition="CVPR2025"))
        link = next(e.proto for e in app.get("page_link") if e.proto.label.startswith("Mở nhóm "))
        params = {k: v[0] for k, v in parse_qs(link.query_string).items()}
        with patch("lib.sna.graph_problem", return_value="Offline integration test"):
            group = group_page("2b_Nhom.py", **params)
        self.assertEqual([e.value for e in group.exception], [])
        self.assertEqual(group.selectbox(key="edition").value, "CVPR2025")
        self.assertEqual(group.selectbox(key="community").value, params["community"])
        self.assertEqual(group.selectbox(key="topic").value, "method:diffusion-model")

    def test_same_topic_round_trip_restores_widgets_after_page_cleanup(self):
        from urllib.parse import parse_qs
        from app import test_pages_b
        app = self.app("2a_Chu_de.py", dict(topic_id="method:diffusion-model", venue_edition="CVPR2025"))
        link = next(e.proto for e in app.get("page_link") if e.proto.label.startswith("Mở nhóm "))
        params = {k: v[0] for k, v in parse_qs(link.query_string).items()}
        app.switch_page("pages/2b_Nhom.py")
        app.query_params.clear()
        app.query_params.update(params)
        with patch("lib.sna.graph_problem", return_value="Offline integration test"):
            app.run()
        app.switch_page("pages/2a_Chu_de.py")
        app.query_params.clear()
        app.query_params.update(topic_id="method:diffusion-model", venue_edition="CVPR2025")
        app.run()
        self.assertEqual([e.value for e in app.exception], [])
        self.assertEqual(app.selectbox(key="a_topic_id").value, "method:diffusion-model")
        self.assertEqual(app.metric[0].value, "21/350")

    def test_requested_topic_outside_group_top_k_keeps_its_evidence_link(self):
        from app.test_pages_b import page as group_page
        from urllib.parse import parse_qs
        calls = []
        def runner(name, **params):
            if name != "trend_q1b":
                return []
            calls.append(params["limit"])
            tids = ["task:fixture"] if params["limit"] < 1000 else ["task:fixture", "method:diffusion-model"]
            return [dict(topic_id=t, topic_name=t, topic_type="Task" if t.startswith("task:") else "Method",
                         n_topic_papers=1, n_group_text_papers=1, n_group_papers=1, n_total_papers=350,
                         core_author_id=params["core_author_id"], core_author_name="Core", source_papers=[]) for t in tids]
        with patch("lib.sna.graph_problem", return_value=None), patch("lib.run_cypher", side_effect=runner):
            app = group_page("2b_Nhom.py", community="C002", edition="CVPR2025", topic="method:diffusion-model")
        self.assertEqual([e.value for e in app.exception], [])
        self.assertEqual(calls, [8, 1000])
        link = next(e.proto for e in app.get("page_link") if e.proto.label == "Mở trang Chủ đề cho chủ đề này")
        self.assertEqual(parse_qs(link.query_string), dict(topic_id=["method:diffusion-model"], venue_edition=["CVPR2025"]))

    def test_neo4j_failure_does_not_leave_stale_counts_on_screen(self):
        app = self.app("2a_Chu_de.py", dict(topic_id="method:diffusion-model", venue_edition="CVPR2025"))
        original = ui.query_results
        def fail_live(*args):
            if args[5] == "neo4j":
                raise data.DataError("Neo4j không đúng H8")
            return original(*args)
        with patch("app.a.ui.query_results", side_effect=fail_live):
            app.radio(key="a_query_mode").set_value("neo4j").run()
        self.assertEqual([e.message for e in app.exception], [])
        self.assertEqual(app.metric[0].value, "21/350")
        self.assertTrue(any("Quốc gia A" in d.value.columns for d in app.tabs[1].dataframe))
        self.assertFalse(any("Tổ chức" in d.value.columns for d in app.tabs[0].dataframe))
        self.assertTrue(any("không đúng H8" in x.value for x in app.error))


if __name__ == "__main__":
    unittest.main()
