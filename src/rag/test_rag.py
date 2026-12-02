import csv
import json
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
        write_csv(self.make_real("comparability.csv"), ["conf", "edition_from", "edition_to", "passed", "reason"],
                  [["CVPR", "CVPR2025", "CVPR2026", "true", ""]])
        with self.assertRaises(data.Missing):
            self.store().table("comparability")
        frame = self.store(columns={"comparability": {"conf": "conference"}}).table("comparability")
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


if __name__ == "__main__":
    unittest.main()
