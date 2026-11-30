"""Checks for dev SLM span/ID validation, role isolation and hybrid conflicts."""
import unittest
from src.nlp.dev_slm import parse_predictions, occurrences
from src.nlp.evaluate_dev import combine
from src.nlp.rules import Extractor


class DevSLMTest(unittest.TestCase):
    def setUp(self):
        self.extractor = Extractor(dict(version="v3", methods=[
            dict(id="method:transformer", name="Transformer", aliases=["Transformer"]),
            dict(id="method:adversarial-training", name="Adversarial Training",
                 aliases=["adversarial training"]),
            dict(id="method:segment-anything-model", name="Segment Anything Model", aliases=["SAM"])
        ]), "blank")

    def parse(self, text, entities):
        return parse_predictions(dict(paper_id="p", text_version_id="v",
            normalized_text_sha256="hash", normalized_text=text), {"entities": entities}, self.extractor)

    def item(self, text, active=None, entity_id="method:transformer", label="Method"):
        return dict(text=text, type=label, entity_id=entity_id, active=active or [])

    def test_repeated_mentions_have_separate_roles_and_exact_spans(self):
        text = "Transformer is a baseline. We use Transformer. Transformer is only discussed."
        ner, relations, rejected = self.parse(text, [self.item("Transformer", [2])])
        self.assertEqual(len(ner), 3)
        self.assertEqual(len(relations), 1)
        self.assertFalse(rejected)
        row = next(iter(relations.values()))
        self.assertEqual(row["start_char"], text.index("Transformer", 15))
        for r in ner.values():
            self.assertEqual(text[r["start_char"]:r["end_char"]], r["evidence_text"])

    def test_no_hallucinated_substring_or_out_of_range_occurrence(self):
        ner, re, rejected = self.parse("Transformers exist.", [
            self.item("Transformer", [1]), self.item("Transformers", [2])])
        self.assertEqual(len(ner), 1)
        self.assertFalse(re)
        self.assertEqual(len(rejected), 2)

    def test_invalid_or_wrong_type_id_abstains_without_losing_ner(self):
        ner, relations, rejected = self.parse("NewModel uses Transformer.", [
            self.item("NewModel", [1], "method:invented"),
            self.item("Transformer", [1], label="Task")])
        self.assertEqual(len(ner), 2)
        self.assertTrue(all(not r["entity_id"] for r in ner.values()))
        self.assertFalse(relations)
        self.assertEqual(len(rejected), 2)

    def test_mapping_cannot_bypass_adversarial_sense_gate(self):
        ner, relations, rejected = self.parse("We use adversarial training to align distributions.", [
            self.item("adversarial training", [1], "method:adversarial-training")])
        self.assertEqual(len(ner), 1)
        self.assertFalse(relations)
        self.assertEqual(rejected[0]["reason"], "no_adversarial_input_robustness_context")

    def test_sam_gate_still_applies(self):
        _, relations, rejected = self.parse("We use Sparse Alignment Module (SAM) to segment masks.", [
            self.item("SAM", [1], "method:segment-anything-model")])
        self.assertFalse(relations)
        self.assertTrue(rejected)

    def test_url_mentions_excluded(self):
        ner, _, rejected = self.parse("See https://example.org/Transformer for code.", [
            self.item("Transformer")])
        self.assertFalse(ner)
        self.assertEqual(rejected[0]["reason"], "url")

    def test_conflicting_duplicate_fails_closed(self):
        ner, relations, rejected = self.parse("We use Transformer.", [
            self.item("Transformer"), self.item("Transformer", [1])])
        self.assertEqual(len(ner), 1)
        self.assertFalse(relations)
        self.assertEqual(rejected[0]["reason"], "conflicting_duplicate_abstained")

    def test_hybrid_prefers_t2_overlap_but_keeps_disjoint_t1_and_relation_union(self):
        t1 = ({("p", "v", 2, 8, "Task"): {"source": "t1"},
               ("p", "v", 20, 24, "Method"): {"source": "t1"}}, {("p", "R", "id"): {"source": "t1"}})
        t2 = ({("p", "v", 0, 10, "Method"): {"source": "t2"}}, {})
        ner, relations = combine(t1, t2)
        self.assertEqual(len(ner), 2)
        self.assertNotIn(("p", "v", 2, 8, "Task"), ner)
        self.assertEqual(len(relations), 1)

    def test_anchor_accepts_later_supported_occurrence_only(self):
        from src.nlp.evaluate_dev import ner_key, re_key
        base = dict(paper_id="p", text_version_id="v", entity_type="Method",
                    entity_id="method:transformer", relation_type="USES_METHOD")
        a = dict(base, start_char=0, end_char=10)
        b = dict(base, start_char=40, end_char=50)
        anchor = dict(base, start_char=40, end_char=49)
        ner, rel = combine(({ner_key(anchor): anchor}, {}),
            ({ner_key(a): a, ner_key(b): b}, {re_key(a): a}), anchor_relations=True)
        self.assertEqual(rel[re_key(a)]["start_char"], 40)
        _, empty = combine(({}, {}), ({ner_key(a): a}, {re_key(a): a}), anchor_relations=True)
        self.assertFalse(empty)

    def test_role_uses_numbered_sentence_not_occurrence_number(self):
        text = "Background. Transformer is discussed. We use Transformer."
        ner, relations, rejected = self.parse(text, [self.item("Transformer", [3])])
        self.assertEqual(len(ner), 2)
        self.assertEqual(next(iter(relations.values()))["start_char"], text.rindex("Transformer"))
        self.assertFalse(rejected)

    def test_invalid_sentence_does_not_discard_valid_ner(self):
        ner, relations, rejected = self.parse("Transformer is discussed.", [self.item("Transformer", [8])])
        self.assertEqual(len(ner), 1)
        self.assertFalse(relations)
        self.assertEqual(rejected[0]["reason"], "unsupported_active_sentence")

    def test_dev_runner_rejects_incomplete_set_before_model_call(self):
        from unittest.mock import patch
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from src.collect.common import REPO_ROOT
        from src.nlp.dev_slm import run
        with TemporaryDirectory() as tmp, patch("src.nlp.dev_slm.client.generate") as generate:
            with self.assertRaisesRegex(ValueError, "exactly the locked 25"):
                run(REPO_ROOT, [], self.extractor, Path(tmp))
            generate.assert_not_called()

    def test_truncation_retry_offline_replay_and_tamper_detection(self):
        import csv
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from src.collect.common import REPO_ROOT
        from src.nlp.dev_slm import run, hash_bytes, SYSTEM
        with (REPO_ROOT / "data/gold/gold_set.csv").open(encoding="utf-8-sig") as stream:
            ids = [r["paper_id"] for r in csv.DictReader(stream) if r["split"] == "dev"]
        papers = [dict(paper_id=pid, text_version_id=f"fixture:{i}", normalized_text="Transformer.",
                       normalized_text_sha256=hash_bytes(b"Transformer.")) for i,pid in enumerate(ids)]
        config = dict(host="http://127.0.0.1:11434", model="fixture", model_digests={"fixture":"a"*64},
                      temperature=0, seed=1)
        calls = []
        def fake_generate(prompt, cache_key, *, schema, system, config):
            calls.append(cache_key)
            key = hash_bytes(json.dumps([cache_key,prompt,config["model_digests"][config["model"]]],
                                       ensure_ascii=False).encode())
            record = dict(key=key, model="fixture", model_digest="a"*64,
                params=dict(schema=schema, system=system, think=False, options={k:config[k] for k in
                    ("temperature","seed","num_ctx","num_predict")}),
                response='{"entities":[]}', done_reason="length" if len(calls)==1 else "stop",
                metrics=dict(eval_count=10,prompt_eval_count=10,total_duration=100))
            cache = Path(config["cache_dir"]) / (key+".json")
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_bytes(json.dumps(record).encode())
            return dict(record,cached=False)
        with TemporaryDirectory() as tmp, patch("src.nlp.dev_slm.example", return_value=("Transformer.",{},{})), \
                patch("src.nlp.dev_slm.client.load_config", return_value=config):
            out=Path(tmp)
            with patch("src.nlp.dev_slm.client.generate", side_effect=fake_generate):
                _,_,summary=run(REPO_ROOT,papers,self.extractor,out)
            self.assertEqual(len(calls),26)
            self.assertEqual(summary["retried_papers"],1)
            self.assertEqual(summary["completed"],25)
            with patch("src.nlp.dev_slm.client.generate", side_effect=AssertionError("network during replay")):
                _,_,replayed=run(REPO_ROOT,papers,self.extractor,out,replay_only=True)
                self.assertEqual(summary,replayed)
                first=replayed["papers"][0]["attempts"][0]["cache_key"]
                path=out/"cache"/(first+".json")
                path.write_bytes(path.read_bytes()+b" ")
                with self.assertRaisesRegex(ValueError,"binding mismatch"):
                    run(REPO_ROOT,papers,self.extractor,out,replay_only=True)


if __name__ == "__main__":
    unittest.main()
