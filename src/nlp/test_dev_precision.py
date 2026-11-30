"""Regression tests for precision-oriented hybrid decisions."""
import unittest

from src.nlp.dev_precision import precision_mentions, veto_relations
from src.nlp.dev_slm import parse_predictions
from src.nlp.evaluate_dev import ner_key, predict
from src.nlp.rules import Extractor


class DevPrecisionTest(unittest.TestCase):
    def setUp(self):
        self.ex = Extractor(dict(version="v3", tasks=[
            dict(id="task:object-detection", name="Object Detection", aliases=["object detection"])],
            methods=[dict(id="method:transformer", name="Transformer", aliases=["Transformer"])]), "blank")

    def row(self, text, label, start=0):
        return dict(paper_id="p", text_version_id="v", start_char=start, end_char=start+len(text),
                    evidence_text=text, entity_type=label, entity_id="")

    def test_named_forms_and_task_nouns_without_generic_descriptions(self):
        rows = [self.row("NovaNet", "Method"), self.row("input features", "Method", 30),
                self.row("tiny object detection", "Task", 60), self.row("complex scenes", "Task", 100),
                self.row("ExampleSet", "Dataset", 130)]
        kept, removed = precision_mentions({}, {ner_key(r): r for r in rows}, self.ex)
        self.assertEqual({r["evidence_text"] for r in kept.values()},
                         {"NovaNet", "tiny object detection", "ExampleSet"})
        self.assertEqual(len(removed), 2)

    def test_longest_span_removes_nested_duplicate(self):
        rows = [self.row("object detection", "Task", 6), self.row("small object detection", "Task")]
        kept, removed = precision_mentions({}, {ner_key(r): r for r in rows}, self.ex)
        self.assertEqual(len(kept), 1)
        self.assertEqual(next(iter(kept.values()))["evidence_text"], "small object detection")
        self.assertEqual(removed[0]["filter_reason"], "nested_or_overlapping_shorter_span")

    def test_new_named_model_does_not_inherit_parent_id(self):
        text = "We propose NovaNet (Novel Transformer Network)."
        p = dict(paper_id="p", text_version_id="v", normalized_text_sha256="hash", normalized_text=text)
        ner, re, rejects = parse_predictions(p, {"entities": [{
            "text": "NovaNet (Novel Transformer Network)", "type": "Method",
            "entity_id": "method:transformer", "active": [1]}]}, self.ex)
        self.assertEqual(len(ner), 1)
        self.assertFalse(re)
        self.assertEqual(rejects[0]["reason"], "method_surface_not_approved_alias")

    def test_later_supported_role_survives_earlier_prior_work_veto(self):
        text = "Prior work uses Transformer. Our novel Transformer handles restoration."
        paper = dict(paper_id="p", text_version_id="v", normalized_text_sha256="hash", normalized_text=text)
        t1_ner, t1_re = predict(self.ex, [paper])
        t2_ner, _, _ = parse_predictions(paper, {"entities": [{
            "text": "Transformer", "type": "Method", "entity_id": "method:transformer", "active": [1,2]}]}, self.ex)
        kept, removed = veto_relations(self.ex, [paper], t1_re, t1_ner, t2_ner)
        self.assertEqual(len(kept), 1)
        self.assertEqual(next(iter(kept.values()))["start_char"], text.rindex("Transformer"))
        self.assertEqual(len(removed), 1)

    def test_slm_cannot_override_explicit_negation(self):
        text = "We do not use Transformer."
        paper = dict(paper_id="p", text_version_id="v", normalized_text_sha256="hash", normalized_text=text)
        t1_ner, t1_re = predict(self.ex, [paper])
        t2_ner, _, _ = parse_predictions(paper, {"entities": [{
            "text": "Transformer", "type": "Method", "entity_id": "method:transformer", "active": [1]}]}, self.ex)
        kept, removed = veto_relations(self.ex, [paper], t1_re, t1_ner, t2_ner)
        self.assertFalse(kept)
        self.assertEqual(removed[0]["filter_reason"], "negated_or_mixed_claim")

    def test_described_model_without_author_claim_is_not_an_slm_edge(self):
        text = "Transformer has strong representations."
        paper = dict(paper_id="p", text_version_id="v", normalized_text_sha256="hash", normalized_text=text)
        t1_ner, t1_re = predict(self.ex, [paper])
        t2_ner, _, _ = parse_predictions(paper, {"entities": [{
            "text": "Transformer", "type": "Method", "entity_id": "method:transformer", "active": [1]}]}, self.ex)
        kept, removed = veto_relations(self.ex, [paper], t1_re, t1_ner, t2_ner)
        self.assertFalse(kept)
        self.assertEqual(removed[0]["filter_reason"], "no_author_cue_for_slm_method")


if __name__ == "__main__":
    unittest.main()
