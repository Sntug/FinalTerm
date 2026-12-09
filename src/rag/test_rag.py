import ast
import csv
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from src.rag import data, engine, router

ROOT = Path(__file__).resolve().parents[2]
DEMO_1 = "Chủ đề nào tăng mạnh nhất ở CVPR?"
DEMO_2 = "Nhóm nào đang làm chủ đề đó?"
VLM = "method:vision-language-model"
PAPER = "cvf:CVPR2026:Alpha_Paper"
AUTHOR = "author:openalex:A1"


def write_csv(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        writer.writerows(rows)


def make_root(folder):
    root = Path(folder)
    shutil.copytree(ROOT / "src/rag/fixtures", root / "src/rag/fixtures")
    sna = root / "outputs/trend/sna"
    write_csv(sna / "communities.csv", ["author_id", "community_id"], [[AUTHOR, "C016"]])
    write_csv(sna / "group_ranking.csv",
              ["venue_edition", "community_id", "n_papers", "n_active_authors", "core_author_id"], [])
    write_csv(sna / "kcore.csv",
              ["author_id", "name", "core_number", "in_main_core", "community_id", "community_pagerank",
               "is_community_core"], [[AUTHOR, "Ada Lovelace", 1, 0, "C016", 1.0, 1]])
    write_csv(sna / "pagerank_author.csv",
              ["author_id", "name", "pagerank", "rank", "degree", "strength", "n_papers"],
              [[AUTHOR, "Ada Lovelace", 0.1, 1, 1, 1, 1]])
    write_csv(root / "nodes.csv", ["id", "label", "name", "properties_json"], [
        [VLM, "Method", "Vision-Language Model", json.dumps({"aliases": ["vision-language model", "VLM"]})],
        ["method:diffusion-model", "Method", "Diffusion Model", json.dumps({"aliases": ["diffusion model"]})],
        ["method:neural-radiance-field", "Method", "Neural Radiance Field", json.dumps({"aliases": ["NeRF"]})]])
    (root / "queries").mkdir()
    for name in ("trend_q1b", "rag_topic_papers"):
        (root / "queries" / f"{name}.cypher").write_text("RETURN 1", "utf-8")
    return root


def fake_runner(name, **params):
    if name == "rag_topic_papers":
        return [{"paper_id": PAPER, "title": "Alpha Paper", "cvf_url": "https://example.org/a"}]
    if name == "trend_q1b":
        return [{"topic_type": "Method", "topic_id": VLM, "topic_name": "Vision-Language Model",
                 "n_topic_papers": 1, "n_group_text_papers": 1, "n_group_papers": 1, "n_total_papers": 350,
                 "core_author_id": AUTHOR, "core_author_name": "Ada Lovelace",
                 "source_papers": [{"paper_id": PAPER, "title": "Alpha Paper"}]}]
    raise AssertionError(name)


class FakeSlm:
    def __init__(self, classification=None, text=""):
        self.classification, self.text, self.calls = classification, text, []

    def generate_json(self, prompt, schema, cache_key, **kwargs):
        self.calls.append("json")
        if self.classification is None:
            raise ConnectionError("down")
        return self.classification

    def generate_text(self, prompt, cache_key, **kwargs):
        self.calls.append("text")
        return self.text


class RagCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = make_root(folder.name)
        self.config = data.load_config() | {"use_fixtures": True, "columns": {}, "lexicon": ["nodes.csv"]}

    def store(self, **overrides):
        return data.Store(self.config | overrides, root=self.root, runner=fake_runner)

    def ask(self, question, context=None, slm=None, explain=False):
        return engine.ask(question, context, store=self.store(), slm=slm, explain=explain)


class RouterTest(RagCase):
    def intent(self, question, context=None, slm=None):
        return router.route(question, context or {}, self.store().lexicon(), slm=slm)

    def test_demo_pair(self):
        first = self.intent(DEMO_1)
        self.assertEqual((first["intent"], first["direction"], first["conference"]), ("trend", "up", "CVPR"))
        self.assertEqual(self.intent(DEMO_2, {"topic_id": VLM})["intent"], "groups_for_topic")

    def test_each_intent(self):
        cases = {
            "Chủ đề nào giảm ở ICCV?": "trend",
            "Which topic is rising fastest at CVPR?": "trend",
            "Which groups work on diffusion models?": "groups_for_topic",
            "Nhóm của Ada Lovelace đang nghiên cứu gì?": "group_topics",
            "Nhóm C016 làm gì?": "group_topics",
            "Nhóm S001 làm gì?": "group_topics",
            "Tổ chức nào làm NeRF?": "org",
            "Quốc gia nào hợp tác về NeRF?": "org",
            "Thời tiết hôm nay thế nào?": "out_of_scope",
            "Dự đoán chủ đề nào sẽ tăng năm 2027?": "out_of_scope",
            "Chủ đề nào tăng mạnh nhất ở NeurIPS?": "out_of_scope",
        }
        for question, expected in cases.items():
            with self.subTest(question):
                self.assertEqual(self.intent(question)["intent"], expected)

    def test_slm_only_when_rules_fail(self):
        slm = FakeSlm({"intent": "org", "topic": "NeRF"})
        self.intent(DEMO_1, slm=slm)
        self.assertEqual(slm.calls, [])
        found = self.intent("Ai đứng sau NeRF vậy?", slm=slm)
        self.assertEqual((found["intent"], found["route_by"], found["topic_id"]),
                         ("org", "slm", "method:neural-radiance-field"))

    def test_slm_down_means_out_of_scope(self):
        self.assertEqual(self.intent("Ai đứng sau NeRF vậy?", slm=FakeSlm())["intent"], "out_of_scope")

    def test_topic_alias_words_do_not_trigger_wrong_intent(self):
        lex = self.store().lexicon()
        lex["topics"].update({
            "task:human-pose-estimation": {"name": "Human Pose Estimation", "type": "Task",
                                           "aliases": {"human pose prediction"}},
            "task:optical-flow-estimation": {"name": "Optical Flow Estimation", "type": "Task",
                                             "aliases": {"optical flow prediction"}},
            "method:group-relative-policy-optimization": {
                "name": "Group Relative Policy Optimization", "type": "Method",
                "aliases": {"Group Relative Policy Optimization"},
            },
            "method:differentiable-rendering": {"name": "Differentiable Rendering", "type": "Method",
                                                "aliases": {"Differentiable Rendering"}},
        })
        cases = [
            ("Tổ chức nào làm human pose prediction?", "org", None, "task:human-pose-estimation"),
            ("Tổ chức nào làm optical flow prediction?", "org", None, "task:optical-flow-estimation"),
            ("Tổ chức nào làm Group Relative Policy Optimization?", "org", None,
             "method:group-relative-policy-optimization"),
            ("Differentiable Rendering thay đổi thế nào ở CVPR 2025?", "trend", "change",
             "method:differentiable-rendering"),
        ]
        for question, intent, direction, topic_id in cases:
            with self.subTest(question):
                got = router.route(question, {}, lex)
                self.assertEqual((got["intent"], got["direction"], got["topic_id"]), (intent, direction, topic_id))


class EngineTest(RagCase):
    def test_demo_pair_and_context(self):
        first = self.ask(DEMO_1)
        self.assertEqual(first["context"]["topic_id"], VLM)
        self.assertEqual((first["context"]["edition_from"], first["context"]["edition_to"]), ("CVPR2025", "CVPR2026"))
        for part in ("9/350", "14/350", "+1.43", "chưa đủ bằng chứng", PAPER):
            self.assertIn(part, first["text"])
        second = self.ask(DEMO_2, first["context"])
        self.assertEqual(second["intent"], "groups_for_topic")
        self.assertEqual(second["context"]["community_id"], "C016")
        for part in (VLM, "C016", "CVPR2026", PAPER):
            self.assertIn(part, second["text"])
        self.assertEqual(second["paper_ids"], [PAPER])
        self.assertTrue(second["fixture"])
        self.assertEqual(second["violations"], [])
        third = self.ask("Nhóm đó đang nghiên cứu gì?", second["context"])
        self.assertEqual(third["intent"], "group_topics")
        self.assertIn("C016", third["text"])

    def test_leaders_with_only_page_2b_columns(self):
        path = self.root / "outputs/trend/metrics/topic_leaders.csv"
        write_csv(path, ["topic_id", "venue_edition", "community_id"],
                  [[VLM, "CVPR2026", ""], [VLM, "CVPR2026", "C016"]])
        context = {"conference": "CVPR", "edition_to": "CVPR2026", "topic_id": VLM}
        answer = self.ask(DEMO_2, context)
        self.assertIn("Nhóm C016", answer["text"])
        self.assertIn("1/1 bài", answer["text"])
        self.assertEqual(answer["violations"], [])

    def test_more_groups_than_top_k_are_counted(self):
        path = self.root / "outputs/trend/metrics/topic_leaders.csv"
        write_csv(path, ["topic_id", "venue_edition", "community_id", "n_papers"],
                  [[VLM, "CVPR2026", f"C01{i}", 1] for i in range(5)])
        context = {"conference": "CVPR", "edition_to": "CVPR2026", "topic_id": VLM}
        answer = self.ask(DEMO_2, context)
        self.assertIn("(+2 nhóm khác, tổng 5 nhóm)", answer["text"])
        self.assertIn("Có 5 mục hòa ở mức cuối top 3 (xếp theo mã ID).", answer["notes"])
        self.assertEqual(answer["violations"], [])
        write_csv(path, ["topic_id", "venue_edition", "community_id", "n_papers"], [[VLM, "CVPR2026", "C016", 1]])
        self.assertNotIn("nhóm khác", self.ask(DEMO_2, context)["text"])

    def test_default_pair_skips_failed_gate(self):
        self.assertIn("chỉ mô tả", self.ask("Chủ đề nào tăng mạnh nhất ở ICCV?")["text"])
        path = self.root / "src/rag/fixtures/comparability.csv"
        path.write_text(path.read_text("utf-8").replace("CVPR2025,CVPR2026,true", "CVPR2025,CVPR2026,false"), "utf-8")
        self.assertEqual(self.ask(DEMO_1)["context"]["edition_to"], "CVPR2025")

    def test_other_trend_kinds(self):
        self.assertIn("chưa", self.ask("Chủ đề nào mới nổi ở CVPR?")["text"].lower())
        self.assertIn("/350", self.ask("Chủ đề nào phổ biến nhất ở CVPR 2026?")["text"])
        self.assertIn("ICCV2025", self.ask("CVPR và ICCV 2025 khác nhau ở chủ đề nào?")["text"])
        self.assertIn("9/350", self.ask("Vision-language model thay đổi thế nào ở CVPR?")["text"])

    def test_org_uses_fixture_queries(self):
        answer = self.ask("Tổ chức nào làm NeRF?")
        self.assertIn("institution:openalex:", answer["text"])
        self.assertTrue(answer["fixture"])
        self.assertEqual(answer["violations"], [])
        pairs = self.ask("Quốc gia nào hợp tác về NeRF?")
        self.assertIn("CN", pairs["text"])
        self.assertEqual(pairs["violations"], [])

    def test_unknown_is_plain(self):
        self.assertEqual(self.ask("Thời tiết hôm nay thế nào?")["paper_ids"], [])
        self.assertIn("chưa xác định", self.ask(DEMO_2)["text"].lower())
        self.assertIn("2022", self.ask("Chủ đề nào tăng mạnh nhất ở CVPR 2022?")["text"])
        self.assertIn("chưa", self.ask("Nhóm của Grace Hopper nghiên cứu gì?")["text"].lower())

    def test_neo4j_down_is_reported(self):
        def broken(name, **params):
            raise ConnectionError("Neo4j is not reachable")

        store = data.Store(self.config, root=self.root, runner=broken)
        answer = engine.ask(DEMO_1, None, store=store, explain=False)
        self.assertEqual(answer["paper_ids"], [])
        self.assertIn("14/350", answer["text"])
        self.assertTrue(any("Neo4j" in note for note in answer["notes"]))

    def test_explanation_is_kept_only_when_verified(self):
        good = FakeSlm(text="Vision-Language Model tăng từ 9/350 lên 14/350 bài, chưa đủ bằng chứng.")
        self.assertEqual(self.ask(DEMO_1, slm=good, explain=True)["explanation"], good.text)
        for bad in ("Xem thêm bài cvf:CVPR2026:Invented_Paper.", "Có 99 bài.", "Tỷ lệ là 14/9.", "Tăng mạnh."):
            with self.subTest(bad):
                text = bad if bad == "Tăng mạnh." else f"{bad} Chưa đủ bằng chứng."
                answer = self.ask(DEMO_1, slm=FakeSlm(text=text), explain=True)
                self.assertEqual(answer["explanation"], "")
                self.assertTrue(answer["violations"])

    def test_group_topics_orders_by_count_and_reports_hidden(self):
        def multi_q1b(name, **params):
            if name != "trend_q1b":
                return fake_runner(name, **params)
            return [
                {"topic_type": "Method", "topic_id": f"method:m{i}", "topic_name": f"Method {i}",
                 "n_topic_papers": 1, "n_group_text_papers": 5, "n_group_papers": 5, "n_total_papers": 350,
                 "core_author_id": AUTHOR, "core_author_name": "Ada Lovelace",
                 "source_papers": [{"paper_id": f"cvf:CVPR2026:M{i}", "title": f"M{i}"}]}
                for i in range(4)
            ] + [
                {"topic_type": "Task", "topic_id": "task:top", "topic_name": "Top Task",
                 "n_topic_papers": 2, "n_group_text_papers": 5, "n_group_papers": 5, "n_total_papers": 350,
                 "core_author_id": AUTHOR, "core_author_name": "Ada Lovelace",
                 "source_papers": [{"paper_id": PAPER, "title": "Alpha Paper"},
                                   {"paper_id": "cvf:CVPR2026:Beta_Paper", "title": "Beta Paper"}]}
            ]

        store = data.Store(self.config, root=self.root, runner=multi_q1b)
        answer = engine.ask("Nhóm C016 đang nghiên cứu gì?", store=store, explain=False)
        self.assertLess(answer["text"].index("task:top"), answer["text"].index("method:m0"))
        self.assertIn("(+1 chủ đề khác, tổng 5 chủ đề)", answer["text"])
        self.assertEqual(answer["violations"], [])

    def test_ui_marked_preserves_dotted_paper_ids(self):
        source = (ROOT / "app/pages/4_Hoi_dap.py").read_text("utf-8")
        tree = ast.parse(source)
        fn = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "marked")
        namespace = {"re": re}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), "<marked>", "exec"), namespace)
        pid = "cvf:ICCV2025:Chen_DC-AE_1.5_Accelerating_ICCV_2025"
        rendered = namespace["marked"]({"text": f"Bài: {pid}."})
        self.assertEqual(rendered, f"Bài: `{pid}`.")


class VerifyTest(unittest.TestCase):
    def test_rejects_invented_id_and_count(self):
        facts = engine.Facts()
        facts.id(PAPER)
        facts.ratio(9, 350)
        self.assertEqual(engine.verify(f"9/350 bài: {PAPER}.", facts), [])
        self.assertTrue(engine.verify("author:openalex:A999", facts))
        self.assertTrue(engine.verify("cvf:CVPR2026:Invented", facts))
        self.assertTrue(engine.verify("10 bài", facts))
        self.assertTrue(engine.verify("350/9", facts))


class LoaderTest(RagCase):
    def test_real_file_wins_over_fixture(self):
        store = self.store()
        store.table("topic_change")
        self.assertTrue(store.used[-1]["fixture"])
        shutil.copy(self.root / "src/rag/fixtures/topic_change.csv", self.make_real("topic_change.csv"))
        store = self.store()
        store.table("topic_change")
        self.assertFalse(store.used[-1]["fixture"])

    def make_real(self, name):
        path = self.root / "outputs/trend/metrics" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def test_fixture_only_when_configured(self):
        with self.assertRaises(data.Missing):
            self.store(use_fixtures=False).table("topic_change")
        with self.assertRaises(data.Missing):
            self.store(use_fixtures=False).query("trend_q1", topic_id="x", venue_edition=None)

    def test_column_rename_and_missing_column(self):
        write_csv(self.make_real("comparability.csv"), ["conference", "edition_from", "edition_to", "passed", "why"],
                  [["CVPR", "CVPR2025", "CVPR2026", "true", ""]])
        with self.assertRaises(data.Missing):
            self.store().table("comparability")
        frame = self.store(columns={"comparability": {"why": "reason"}}).table("comparability")
        self.assertEqual(frame["conference"].tolist(), ["CVPR"])

    def test_real_query_file_wins(self):
        (self.root / "queries/trend_q1.cypher").write_text("RETURN 1", "utf-8")
        store = data.Store(self.config, root=self.root, runner=lambda name, **params: [{"real": name}])
        self.assertEqual(store.query("trend_q1", topic_id="x", venue_edition=None), [{"real": "trend_q1"}])
        self.assertFalse(store.used[-1]["fixture"])


class EvalTest(RagCase):
    def test_question_file_runs_and_scores(self):
        from src.rag import eval as evaluation

        questions = evaluation.read_questions(ROOT / "src/rag/questions_B.jsonl")
        self.assertEqual(len(questions), 10)
        self.assertEqual(len({q["id"] for q in questions}), 10)
        self.assertTrue({"1-hop", "multi-hop", "aggregate", "empty"} <= {q["group"] for q in questions})
        self.assertTrue(any(q["lang"] == "en" for q in questions))
        out = self.root / "scores"
        item = {"id": "t1", "group": "multi-hop", "lang": "vi", "turns": [DEMO_1, DEMO_2],
                "expected_intent": "groups_for_topic",
                "oracle": {"table": "topic_leaders", "query": f"topic_id == '{VLM}' and venue_edition == 'CVPR2026'",
                           "column": "community_id"}}
        summary = evaluation.run([item], out, store_factory=self.store, explain=False)
        self.assertEqual((summary["n"], summary["auto_correct"]), (1, 1))
        row = next(csv.DictReader((out / "scores.csv").read_text("utf-8").splitlines()))
        self.assertEqual((row["id"], row["correct_manual"], row["fixture"]), ("t1", "", "True"))
        self.assertGreaterEqual(float(row["latency_s"]), 0)
        json.loads((out / "answers.jsonl").read_text("utf-8").splitlines()[0])


H = {
    "comparability": "pair_id,priority,before,after,gate_passed,reasons,text_coverage_gap_pp,bh_family_size,snapshot_id",
    "emerging": "pair_id,priority,before,after,topic_id,topic_type,topic_name,x_before,n_before,share_before,x_after,"
                "n_after,share_after,delta_pp,gate_passed,reasons,thresholds_met,is_candidate,label,zero_before_note,"
                "snapshot_id",
    "topic_change": "pair_id,priority,before,after,topic_id,topic_type,topic_name,x_before,n_before,share_before,"
                    "x_after,n_after,share_after,delta_pp,gate_passed,reasons,p_value,q_value,bh_family_size,label,"
                    "snapshot_id",
    "topic_share": "edition,topic_id,topic_type,topic_name,x,n,selected_count,share,wilson95_low,wilson95_high,"
                   "analyzable_fraction,text_count,nlp_success_count,snapshot_id",
    "venue_gap_2025": "topic_id,topic_type,topic_name,left,right,x_left,n_left,share_left,x_right,n_right,"
                      "share_right,delta_pp,label,coverage_reasons,snapshot_id",
    "topic_leaders": "venue_edition,topic_id,community_id,n_papers,n_group_papers",
}
DIFF = "method:diffusion-model"
GAP_LABEL = "khác biệt mô tả giữa hội nghị"
SNAPSHOT = "snapshot:v2:abc"


def put(root, name, **columns):
    header = H[name].split(",")
    path = root / "outputs/trend/metrics" / f"{name}.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    count = max(len(values) for values in columns.values())
    with open(path, "w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        for index in range(count):
            writer.writerow([columns[key][index] if key in columns else "" for key in header])


def vlm_rows(root, candidate=("False", "False")):
    topics = [VLM, DIFF]
    names = ["Vision-Language Model", "Diffusion Model"]
    put(root, "comparability",
        before=["CVPR2025", "CVPR2024", "CVPR2025"], after=["CVPR2026", "CVPR2025", "ICCV2025"],
        gate_passed=["True", "False", "True"], reasons=["[]", '["khoảng cách phủ văn bản", "mẫu nhỏ"]', "[]"])
    put(root, "topic_change",
        before=["CVPR2025", "CVPR2025", "CVPR2025", "CVPR2024"], after=["CVPR2026", "CVPR2026", "ICCV2025", "CVPR2025"],
        topic_id=[VLM, DIFF, VLM, VLM], topic_type=["Method"] * 4, topic_name=[names[0], names[1], names[0], names[0]],
        x_before=[9, 0, 1, 3], n_before=[350, 0, 350, 350], x_after=[14, 0, 99, 5], n_after=[350, 0, 350, 350],
        delta_pp=["1.43", "", "9.0", "0.57"], label=["chưa đủ bằng chứng", "", "x", "chưa đủ bằng chứng"])
    put(root, "emerging", before=["CVPR2025"] * 2, after=["CVPR2026"] * 2, topic_id=topics, topic_type=["Method"] * 2,
        topic_name=names, x_before=[0, 0], n_before=[350, 350], x_after=[4, 3], n_after=[350, 350],
        is_candidate=list(candidate))
    put(root, "topic_share", edition=["CVPR2026"] * 2, topic_id=topics, topic_type=["Method"] * 2, topic_name=names,
        x=[14, 0], n=[350, 0], share=["0.04", ""])
    put(root, "venue_gap_2025", topic_id=topics, topic_type=["Method"] * 2, topic_name=names, left=["CVPR2025"] * 2,
        right=["ICCV2025"] * 2, x_left=[9, 28], n_left=[350, 350], x_right=[10, 8], n_right=[350, 350],
        delta_pp=["-0.29", ""], label=[GAP_LABEL] * 2)


def q1_row(**extra):
    paper = {"paper_id": PAPER, "title": "Alpha Paper", "cvf_url": "https://example.org/a", "venue_edition": "CVPR2026",
             "topic_edges": [{"edge_id": "e1"}], "witness_paths": [{"author_id": AUTHOR, "edge_ids": ["e2"]}]}
    return {"project_id": "mxh_cv_trend", "topic_id": "method:neural-radiance-field", "topic_exists": True,
            "institution_id": "institution:openalex:I1", "institution_name": "Alpha University", "n_papers": 2,
            "n_topic_papers": 18, "n_topic_papers_with_affiliation": 17, "source_papers": [paper]} | extra


def q3_row(**extra):
    return {"topic_exists": True, "country_a_name": "China", "country_b_name": "Singapore", "n_papers": 3,
            "n_topic_papers": 18, "n_topic_papers_with_country": 17, "n_topic_papers_with_international_pair": 5,
            "source_papers": [q1_row()["source_papers"][0]]} | extra


def summary_row(base, **extra):
    return base | {"institution_id": None, "institution_name": None, "country_a_name": None, "country_b_name": None,
                   "n_papers": 0, "source_papers": []} | extra


class PartnerTablesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = make_root(folder.name)
        (self.root / "src/rag/fixtures/topic_leaders.csv").unlink()
        vlm_rows(self.root)
        self.config = data.load_config() | {"use_fixtures": False, "lexicon": ["nodes.csv"]}
        self.calls = []
        self.rows = {}

    def runner(self, name, **params):
        self.calls.append((name, params))
        if name == "rag_topic_papers":
            return fake_runner(name, **params)
        return self.rows[name]

    def store(self, **overrides):
        return data.Store(self.config | overrides, root=self.root, runner=self.runner)

    def ask(self, question, context=None):
        return engine.ask(question, context, store=self.store(), explain=False)

    def snapshot(self, project="mxh_cv_trend"):
        path = self.root / "outputs/trend/sna/summary.json"
        path.write_text(json.dumps({"snapshot": {"project_id": project, "snapshot_id": SNAPSHOT}}), "utf-8")
        for name in ("trend_q1", "trend_q3"):
            (self.root / "queries" / f"{name}.cypher").write_text("RETURN $snapshot_id", "utf-8")

    def test_every_table_renames_and_cross_conference_pairs_are_dropped(self):
        store = self.store()
        for name in ("topic_share", "topic_change", "emerging", "comparability", "venue_gap_2025"):
            self.assertFalse(data.REQUIRED[name] - set(store.table(name).columns), name)
        self.assertEqual(store.table("topic_change").conference.unique().tolist(), ["CVPR"])
        self.assertEqual(len(store.table("topic_change")), 3)
        self.assertEqual(store.table("comparability").edition_to.tolist(), ["CVPR2026", "CVPR2025"])
        self.assertFalse(any(source["fixture"] for source in store.used))

    def test_gate_false_with_json_reasons(self):
        answer = self.ask("Chủ đề nào tăng mạnh nhất ở CVPR 2025?")
        self.assertIn("chỉ mô tả: khoảng cách phủ văn bản; mẫu nhỏ", answer["text"])
        self.assertNotIn("chưa đủ bằng chứng", answer["text"])
        self.assertEqual(answer["violations"], [])

    def test_boolean_parsing(self):
        put(self.root, "comparability", before=["CVPR2020"] * 6, after=["CVPR2021"] * 6,
            gate_passed=["True", "false", "1", "", " TRUE ", "0"], reasons=["", "x", "[]", "x", "", "x"])
        frame = self.store().table("comparability")
        self.assertEqual(frame.passed.tolist(), [True, False, True, False, True, False])
        self.assertEqual(frame.reason.tolist(), ["", "x", "", "x", "", "x"])

    def test_blank_values_are_ignored(self):
        text = self.ask(DEMO_1)["text"]
        self.assertIn("Vision-Language Model", text)
        self.assertNotIn("Diffusion", text)
        popular = self.ask("Chủ đề nào phổ biến nhất ở CVPR 2026?")["text"]
        self.assertIn("14/350", popular)
        self.assertNotIn("Diffusion", popular)

    def test_emerging_needs_candidate_flag(self):
        self.assertIn("Chưa thấy ứng viên", self.ask("Chủ đề nào mới nổi ở CVPR?")["text"])
        vlm_rows(self.root, candidate=("False", "True"))
        text = self.ask("Chủ đề nào mới nổi ở CVPR?")["text"]
        self.assertIn("Diffusion Model", text)
        self.assertNotIn("Vision-Language Model", text)

    def test_venue_gap_sign_and_side_check(self):
        answer = self.ask("CVPR và ICCV 2025 khác nhau ở chủ đề nào?")
        self.assertIn("CVPR2025 9/350, ICCV2025 10/350, chênh -0.29", answer["text"])
        self.assertIn(f"nhãn: {GAP_LABEL}", answer["text"])
        self.assertNotIn("Diffusion", answer["text"])
        self.assertEqual(answer["violations"], [])
        put(self.root, "venue_gap_2025", topic_id=[VLM], topic_type=["Method"], topic_name=["VLM"], left=["ICCV2025"],
            right=["CVPR2025"], x_left=[1], n_left=[2], x_right=[1], n_right=[2], delta_pp=["0"], label=[GAP_LABEL])
        with self.assertRaises(data.Missing):
            self.store().table("venue_gap_2025")

    def test_real_table_is_never_replaced_by_fixture(self):
        answer = self.ask(DEMO_1)
        self.assertFalse(answer["fixture"])
        self.assertTrue(answer["answered"])

    def test_missing_leaders_is_reported_and_not_scored(self):
        from src.rag import eval as evaluation

        answer = self.ask(DEMO_2, {"conference": "CVPR", "edition_to": "CVPR2026", "topic_id": VLM})
        self.assertIn("chưa có dữ liệu", answer["text"])
        self.assertIn("H10b", answer["text"])
        item = {"id": "t1", "group": "multi-hop", "lang": "vi", "turns": [DEMO_1, DEMO_2],
                "expected_intent": "groups_for_topic",
                "oracle": {"table": "topic_leaders", "query": "topic_id == '{topic}'", "column": "community_id",
                           "topic": {"table": "topic_change", "query": "delta_pp > 0", "sort": "delta_pp", "top": 1,
                                     "column": "topic_id"}}}
        out = self.root / "scores"
        summary = evaluation.run([item], out, store_factory=self.store, explain=False)
        self.assertEqual((summary["auto_correct"], summary["not_scored"], summary["sources_ok"]), (0, 1, 0))
        row = next(csv.DictReader((out / "scores.csv").read_text("utf-8").splitlines()))
        self.assertEqual((row["correct_auto"], row["sources_ok_auto"], row["note"]),
                         ("", "", "chưa chấm được do thiếu H10b"))

    def test_nested_topic_oracle(self):
        from src.rag import eval as evaluation

        put(self.root, "topic_leaders", venue_edition=["CVPR2026"] * 2, topic_id=[VLM, DIFF],
            community_id=["C016", "C099"], n_papers=[3, 4])
        oracle = evaluation.read_questions(ROOT / "src/rag/questions_B.jsonl")[1]["oracle"]
        self.assertEqual(evaluation.expected_values(oracle, self.store()), ["C016"])

    def test_real_q1_and_q3_columns(self):
        self.snapshot()
        self.rows = {"trend_q1": [q1_row()], "trend_q3": [q3_row()]}
        q1 = self.ask("Tổ chức nào làm NeRF?")
        params = next(params for name, params in self.calls if name == "trend_q1")
        self.assertEqual(params, {"project_id": "mxh_cv_trend", "topic_id": "method:neural-radiance-field",
                                  "venue_edition": None, "limit": 3, "snapshot_id": SNAPSHOT})
        for part in ("Alpha University", "institution:openalex:I1", "2/18", "17/18", PAPER):
            self.assertIn(part, q1["text"])
        self.assertEqual(q1["violations"], [])
        self.assertEqual(q1["papers"][PAPER], {"paper_id": PAPER, "title": "Alpha Paper",
                                                "cvf_url": "https://example.org/a"})
        q3 = self.ask("Quốc gia nào hợp tác về NeRF?")
        params = next(params for name, params in self.calls if name == "trend_q3")
        self.assertEqual(params["snapshot_id"], SNAPSHOT)
        self.assertIn("China – Singapore: 3/18 bài", q3["text"])
        self.assertIn("Độ phủ: 17/18 bài về chủ đề có thông tin quốc gia; 5 bài có cặp quốc gia.", q3["text"])
        self.assertEqual(q3["violations"], [])
        self.assertNotIn("witness_paths", json.dumps(q3["papers"]))

    def test_summary_row_is_never_printed(self):
        self.snapshot()
        cases = [
            ({"topic_exists": False, "n_topic_papers": 0}, "snapshot đồ thị không có chủ đề"),
            ({"n_topic_papers": 0}, "không có bài nào về"),
            ({"n_topic_papers": 5, "n_topic_papers_with_affiliation": 0}, "không bài nào có thông tin tổ chức"),
        ]
        for extra, message in cases:
            with self.subTest(message):
                self.rows = {"trend_q1": [summary_row(q1_row(), **extra)]}
                answer = self.ask("Tổ chức nào làm NeRF?")
                self.assertFalse(answer["answered"])
                self.assertIn(message, answer["text"])
                self.assertNotIn("None", answer["text"])
        self.rows = {"trend_q3": [summary_row(q3_row(), n_topic_papers=5, n_topic_papers_with_country=2)]}
        answer = self.ask("Quốc gia nào hợp tác về NeRF?")
        self.assertIn("không bài nào có cặp quốc gia", answer["text"])

    def test_snapshot_project_mismatch_or_missing(self):
        self.snapshot(project="other")
        with self.assertRaises(data.Missing):
            self.store().query("trend_q1", topic_id="x", venue_edition=None, limit=3)
        (self.root / "outputs/trend/sna/summary.json").unlink()
        with self.assertRaises(data.Missing):
            self.store().query("trend_q1", topic_id="x", venue_edition=None, limit=3)

    def test_snapshot_guard_for_non_snapshot_query(self):
        self.snapshot()
        (self.root / "queries/trend_q1b.cypher").write_text("RETURN 1", "utf-8")
        (self.root / "queries/trend_snapshot_ids.cypher").write_text("RETURN [1] AS ids", "utf-8")
        self.rows = {"trend_snapshot_ids": [{"ids": ["snapshot:v2:other"]}], "trend_q1b": [{"ok": 1}]}
        with self.assertRaises(data.Missing):
            self.store().query("trend_q1b", author_ids=[AUTHOR], core_author_id=AUTHOR, venue_edition=None, limit=3)
        self.rows["trend_snapshot_ids"] = [{"ids": [SNAPSHOT]}]
        self.assertEqual(
            self.store().query("trend_q1b", author_ids=[AUTHOR], core_author_id=AUTHOR, venue_edition=None, limit=3),
            [{"ok": 1}],
        )

    def test_country_tie_and_shared_paper_notes(self):
        self.snapshot()
        shared = q1_row()["source_papers"][0]
        self.rows = {"trend_q3": [
            q3_row(country_a_name="AE", country_b_name="CN", n_papers=1, source_papers=[shared]),
            q3_row(country_a_name="AE", country_b_name="SG", n_papers=1, source_papers=[shared]),
            q3_row(country_a_name="CN", country_b_name="US", n_papers=1,
                   source_papers=[{"paper_id": "cvf:CVPR2026:Gamma", "title": "Gamma", "cvf_url": "https://example.org/g"}]),
        ]}
        answer = self.ask("Quốc gia nào hợp tác về NeRF?")
        self.assertIn("Các mục cùng số bài được xếp theo mã ID; có thể còn mục khác hòa ở mức này.", answer["notes"])
        self.assertIn("Một bài báo nhiều quốc gia có thể tạo ra nhiều cặp quốc gia trong danh sách trên.", answer["notes"])
        self.assertEqual(answer["violations"], [])


if __name__ == "__main__":
    unittest.main()
