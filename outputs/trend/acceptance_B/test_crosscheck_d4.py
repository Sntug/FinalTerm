import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from crosscheck_c3_d4 import evaluate_author, evaluate_institution


def author_node(aid="author:openalex:A1", name="Ada Lovelace", oa="https://openalex.org/A1"):
    return {"id": aid, "name": name, "properties_json": json.dumps({"openalex_id": oa})}


def author_work(oa="https://openalex.org/A1", name="Ada Lovelace", inst_ids=("https://openalex.org/I1",)):
    return {"authorships": [{"author": {"id": oa, "display_name": name},
                             "institutions": [{"id": i} for i in inst_ids]}]}


def inst_node(iid="institution:openalex:I1", name="MIT"):
    return {"id": iid, "name": name}


class D4ClassificationTest(unittest.TestCase):
    def test_author_exact_match_is_pass(self):
        status, note, found = evaluate_author(
            "author:openalex:A1", author_node(), "Ada Lovelace", {"paper_id": "p1"},
            {"raw_path": "raw.json.gz"}, author_work(), {"institution:openalex:I1"})
        self.assertEqual(status, "PASS")
        self.assertEqual(len(found), 1)
        self.assertIn("paper p1", note)

    def test_author_missing_affiliation_is_warn_not_pass(self):
        status, note, _ = evaluate_author(
            "author:openalex:A1", author_node(), "Ada Lovelace", {"paper_id": "p1"},
            {"raw_path": "raw.json.gz"}, author_work(inst_ids=("https://openalex.org/I1", "https://openalex.org/I2")),
            {"institution:openalex:I1"})
        self.assertEqual(status, "WARN")
        self.assertNotEqual(status, "PASS")
        self.assertIn("missing affiliation", note)

    def test_author_extra_affiliation_is_fail(self):
        status, note, _ = evaluate_author(
            "author:openalex:A1", author_node(), "Ada Lovelace", {"paper_id": "p1"},
            {"raw_path": "raw.json.gz"}, author_work(inst_ids=("https://openalex.org/I1",)),
            {"institution:openalex:I1", "institution:openalex:I99"})
        self.assertEqual(status, "FAIL")
        self.assertIn("extra affiliation", note)

    def test_author_display_name_differs_is_warn(self):
        status, note, _ = evaluate_author(
            "author:openalex:A1", author_node(), "Ada Lovelace", {"paper_id": "p1"},
            {"raw_path": "raw.json.gz"}, author_work(name="A. Lovelace"),
            {"institution:openalex:I1"})
        self.assertEqual(status, "WARN")
        self.assertIn("display_name", note)

    def test_institution_exact_match_is_pass(self):
        status, note = evaluate_institution(
            "institution:openalex:I1", inst_node(), "MIT",
            ({"display_name": "MIT", "country_code": "US", "ror": "https://ror.org/1"}, "raw.json.gz"),
            "country:US")
        self.assertEqual(status, "PASS")
        self.assertIn("country country:US", note)

    def test_institution_missing_based_in_when_raw_has_country_is_warn_not_pass(self):
        status, note = evaluate_institution(
            "institution:openalex:I1", inst_node(), "MIT",
            ({"display_name": "MIT", "country_code": "US", "ror": "https://ror.org/1"}, "raw.json.gz"),
            None)
        self.assertEqual(status, "WARN")
        self.assertNotEqual(status, "PASS")
        self.assertIn("missing BASED_IN", note)

    def test_institution_conflicting_based_in_is_fail(self):
        status, note = evaluate_institution(
            "institution:openalex:I1", inst_node(), "MIT",
            ({"display_name": "MIT", "country_code": "US", "ror": "https://ror.org/1"}, "raw.json.gz"),
            "country:FR")
        self.assertEqual(status, "FAIL")
        self.assertIn("BASED_IN country:FR vs raw country:US", note)

    def test_institution_fabricated_based_in_when_raw_empty_is_fail(self):
        status, note = evaluate_institution(
            "institution:openalex:I1", inst_node(), "MIT",
            ({"display_name": "MIT", "country_code": "", "ror": None}, "raw.json.gz"),
            "country:US")
        self.assertEqual(status, "FAIL")
        self.assertIn("extra BASED_IN", note)

    def test_institution_both_missing_country_is_pass(self):
        status, _ = evaluate_institution(
            "institution:openalex:I1", inst_node(), "MIT",
            ({"display_name": "MIT", "country_code": "", "ror": None}, "raw.json.gz"),
            None)
        self.assertEqual(status, "PASS")

    def test_institution_display_name_differs_is_warn(self):
        status, note = evaluate_institution(
            "institution:openalex:I1", inst_node(), "MIT",
            ({"display_name": "Massachusetts Institute of Technology", "country_code": "US", "ror": "https://ror.org/1"}, "raw.json.gz"),
            "country:US")
        self.assertEqual(status, "WARN")
        self.assertIn("display_name", note)


if __name__ == "__main__":
    unittest.main()
