"""Regression checks for exact dev scoring and protection of the held-out split."""
import csv
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from src.collect.common import REPO_ROOT
from src.nlp.evaluate_dev import load_dev, ner_key, predict, re_key, score
from src.nlp.rules import Extractor


class DevEvaluationTest(unittest.TestCase):
    def test_boundary_and_type_errors_remain_fp_and_fn(self):
        row = dict(paper_id="p", text_version_id="v", start_char=0, end_char=10, entity_type="Task")
        expected = {ner_key(row)}
        predicted = {ner_key(dict(row, end_char=11)), ner_key(dict(row, entity_type="Method"))}
        result = score(expected, predicted)
        self.assertEqual((result["tp"], result["fp"], result["fn"]), (0, 2, 1))
        self.assertEqual(result["f1"], 0)
        self.assertEqual(score(expected, expected)["f1"], 1)

    def test_relation_deduplicates_mentions_within_paper(self):
        extractor = Extractor(dict(version="v3", methods=[
            dict(id="method:transformer", name="Transformer", aliases=["Transformer"])]), "blank")
        papers = [dict(paper_id="p", text_version_id="v",
                       normalized_text="We use Transformer. We use Transformer.")]
        mentions, relations = predict(extractor, papers)
        self.assertEqual(len(mentions), 2)
        self.assertEqual(set(relations), {("p", "USES_METHOD", "method:transformer")})
        self.assertEqual(re_key(next(iter(relations.values()))), ("p", "USES_METHOD", "method:transformer"))

    def test_all_five_input_requests_are_dev(self):
        from src.nlp.h7_inputs import prepare
        with patch("src.nlp.evaluate_dev.prepare", wraps=prepare) as requests:
            annotations, papers = load_dev(REPO_ROOT)
        self.assertEqual((len(annotations), len(papers)), (249, 25))
        self.assertEqual(requests.call_count, 5)
        self.assertTrue(all(call.args[-1] == "dev" for call in requests.call_args_list))

    def test_nondev_annotation_rejected_before_opening_corpus(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "data/gold"
            folder.mkdir(parents=True)
            with (folder / "gold_set.csv").open("w", newline="", encoding="utf8") as stream:
                writer = csv.DictWriter(stream, fieldnames=["paper_id", "split"])
                writer.writeheader()
                writer.writerows(dict(paper_id=f"p{i}", split="dev") for i in range(25))
            (folder / "adjudicated.csv").write_text("paper_id,split\nheld-out,test\n", encoding="utf8")
            with patch("src.nlp.evaluate_dev.prepare") as request, self.assertRaises(ValueError):
                load_dev(root)
            request.assert_not_called()
