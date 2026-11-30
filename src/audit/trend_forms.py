"""Canonical audit form parsing and immutable-field fingerprints."""
import csv
import io
import json
from src.clean.text import canonical_json, sha256
from .sampling import REVIEW_FIELDS

ADJ_MUTABLE = ("final_status","resolution_notes","adjudicator","reviewed_at","confirmed_by")
ADJ_FIELDS = ("sample_id","edge_id","final_status","resolution_notes","adjudicator","reviewed_at","confirmed_by")
JSON_FIELDS = {"paper_ids","evidence_ids","evidence_json","automatic_issue_ids","properties_json",
               "source_record_ids","selection_reasons"}

def parse_csv(raw, fields):
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig"),newline=""))
    if reader.fieldnames!=list(fields):raise ValueError("Audit form header differs")
    result=[]
    for row in reader:
        if None in row or any(v is None for v in row.values()):raise ValueError("Malformed audit row")
        for name in JSON_FIELDS & row.keys():row[name]=json.loads(row[name])
        if "weight" in row:row["weight"]=int(row["weight"])
        result.append(row)
    if len({r["sample_id"] for r in result})!=len(result):raise ValueError("Duplicate sample ID")
    return result

def fingerprint(rows, mutable=REVIEW_FIELDS):
    fixed=sorted(({k:v for k,v in row.items() if k not in mutable} for row in rows),key=lambda r:r["sample_id"])
    return sha256(canonical_json(fixed).encode())
