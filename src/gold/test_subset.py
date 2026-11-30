"""Lock a 25-paper test subset using only H4 identifiers, never text or model output."""
import argparse
import csv
import io
import json
from pathlib import Path

from src.collect.common import REPO_ROOT
from src.clean.text import sha256

EDITIONS = ("CVPR2024", "CVPR2025", "CVPR2026", "ICCV2023", "ICCV2025")
FIELDS = ("venue_edition", "split", "selection_rank", "paper_id")


def select(rows):
    if {r["venue_edition"] for r in rows} != set(EDITIONS):
        raise ValueError("Expected the five H4 editions")
    if len({r["paper_id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate H4 paper IDs")
    chosen = []
    for edition in EDITIONS:
        group = [r for r in rows if r["venue_edition"] == edition]
        if len(group) != 20 or sum(r["split"] == "dev" for r in group) != 5:
            raise ValueError("Expected 5 dev and 15 test per edition")
        test = [r for r in group if r["split"] == "test"]
        if len(test) != 15 or any(int(r["selection_rank"]) < 1 for r in group):
            raise ValueError("Invalid test inventory or rank")
        chosen.extend({k:r[k] for k in FIELDS}
                      for r in sorted(test, key=lambda r:(int(r["selection_rank"]), r["paper_id"]))[:5])
    return chosen


def build(root, check=False):
    source = root/"data/gold/gold_set.csv"
    raw = source.read_bytes()
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    selected = select(rows)
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader();writer.writerows(selected)
    data = stream.getvalue().encode("utf8")
    code = Path(__file__).read_bytes().replace(b"\r\n",b"\n")
    manifest = dict(version="test-subset-25-v1",status="locked_metadata_selection",
        source="data/gold/gold_set.csv",source_sha256=sha256(raw),
        output="data/gold/test_subset_25.csv",output_sha256=sha256(data),
        code_sha256_lf=sha256(code),papers=25,per_edition=5,remaining_test_papers=50,
        rule="Within split=test per venue_edition, sort by integer selection_rank then paper_id; take first five.",
        before_stage="R0b: full-corpus cache merge and postprocessing",
        selection_inputs=list(FIELDS),text_or_model_output_read=False,
        unchanged_H4=True,remaining_test_policy="Still held out; never candidate discovery or few-shot.")
    manifest_data=(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n").encode("utf8")
    outputs={root/"data/gold/test_subset_25.csv":data,root/"data/gold/test_subset_25_manifest.json":manifest_data}
    if check or any(p.exists() for p in outputs):
        if any(not p.exists() or p.read_bytes()!=body for p,body in outputs.items()):
            raise ValueError("Locked subset/manifest differs; never overwrite a locked selection")
    else:
        for p,body in outputs.items():p.write_bytes(body)
    return manifest


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    print(json.dumps(build(REPO_ROOT,args.check),ensure_ascii=False,indent=2))
