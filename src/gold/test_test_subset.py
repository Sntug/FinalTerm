"""Metadata-only test subset selection and immutability checks."""
import csv
import tempfile
import unittest
from pathlib import Path
from src.gold.test_subset import EDITIONS, select, build


class TestSubsetTest(unittest.TestCase):
    def rows(self):
        return [dict(venue_edition=e,split="dev" if i<5 else "test",selection_rank=str(20-i),
                     paper_id=f"{e}:{i:02d}") for e in EDITIONS for i in range(20)]

    def test_sort_within_test_and_never_take_dev(self):
        rows=self.rows()
        selected=select(list(reversed(rows)))
        self.assertEqual(len(selected),25)
        for e in EDITIONS:
            group=[r for r in selected if r["venue_edition"]==e]
            self.assertEqual([r["selection_rank"] for r in group],["1","2","3","4","5"])
            self.assertTrue(all(r["split"]=="test" for r in group))
        self.assertEqual(selected,select(rows))

    def test_tie_is_broken_by_id(self):
        rows=self.rows()
        for r in rows:r["selection_rank"]="1"
        self.assertEqual(select(rows)[0]["paper_id"],"CVPR2024:05")

    def test_invalid_source_rejected(self):
        rows=self.rows()
        with self.assertRaises(ValueError):select(rows[:-1])
        rows[-1]["paper_id"]=rows[0]["paper_id"]
        with self.assertRaises(ValueError):select(rows)

    def test_only_gold_metadata_is_read_and_locked_files_never_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);folder=root/"data/gold";folder.mkdir(parents=True)
            source=folder/"gold_set.csv"
            with source.open("w",encoding="utf8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=list(self.rows()[0]))
                writer.writeheader();writer.writerows(self.rows())
            original=source.read_bytes()
            result=build(root);self.assertFalse(result["text_or_model_output_read"])
            build(root,check=True)
            self.assertEqual(source.read_bytes(),original)
            selected=folder/"test_subset_25.csv";selected.write_bytes(selected.read_bytes()+b"\n")
            with self.assertRaises(ValueError):build(root)
            self.assertTrue(selected.read_bytes().endswith(b"\n\n"))


if __name__=="__main__":unittest.main()
