"""Prepare prediction-free, independent annotation kits for the locked 25-test subset."""
import argparse
import csv
import gzip
import io
import json
from pathlib import Path
import zipfile

from src.clean.normalize import clean_text
from src.clean.text import text_record
from src.collect.common import REPO_ROOT, json_bytes, publish, record_bytes, within
from src.collect.cvf import parse_detail
from src.nlp.h7_inputs import manifest_table
from src.nlp.slm_shards import DICTIONARY, FREEZE, SPEC, verify_freeze
from .__main__ import LOCKS
from .test_subset import build as verify_subset
from .verify_test_labels import FIELDS, TRACK_FIELDS, digest

OUTPUT = "outputs/trend/test_annotation_25"


def selected_abstracts(root, selected):
    """Filter by locked IDs before reading raw HTML; never open another test paper."""
    graph = json.loads((root / "config/trend_graph.json").read_text("utf8"))
    result, bindings = {}, []
    for edition in graph["editions"]:
        name = edition["name"]
        wanted = {r["paper_id"] for r in selected if r["venue_edition"] == name}
        manifest_path = edition["h5_dir"] + "/snapshot_manifest.json"
        manifest_raw = within(root, manifest_path).read_bytes()
        manifest = json.loads(manifest_raw)
        registry = {r["paper_id"]: r for r in manifest_table(root, manifest, "paper_registry.csv")}
        sources = {r["source_record_id"]: r for r in manifest_table(root, manifest, "source_records.jsonl")}
        provenance = {r["paper_id"]: r for r in manifest_table(root, manifest, "field_provenance.csv") if r["field_name"] == "abstract"}
        lock = json.loads((root / "config" / LOCKS[name]).read_text("utf8"))
        locked = {r["paper_id"]: r for r in lock["papers"]}
        if set(registry) != set(locked) or len(wanted) != 5:
            raise ValueError("Incomplete metadata or test selection: " + name)
        for pid in sorted(wanted):
            reg, binding = registry[pid], provenance[pid]
            src = sources[binding["source_record_id"]]
            if (reg["status"] != "cvf_verified" or reg["scope"] != "core" or reg["track"] != "main"
                    or binding["validation_status"] not in ("auto_verified", "verified")
                    or src["paper_id"] != pid or src["source_kind"] != "paper_detail" or src["source"] != "CVF"
                    or src["url"] != locked[pid]["cvf_url"] or binding["field_path"] != "html:div#abstract.text"):
                raise ValueError("Unsupported selected abstract provenance")
            raw_path = within(root, src["raw_path"])
            compressed = raw_path.read_bytes()
            raw = gzip.decompress(compressed)
            if digest(raw) != src["content_sha256"]:
                raise ValueError("Selected raw CVF hash mismatch")
            detail = parse_detail(raw, src["url"], lock["conference"], lock["conference_year"])
            text, parser = detail["abstract"], detail["parser_version"]
            if not text:
                raise ValueError("Missing selected abstract")
            if binding["selection_rule"] == "a3-html-nfc-ws-1":
                text, parser = clean_text(text), "a3-metadata-1.0.0"
            elif binding["selection_rule"] != "cvf-representative-1":
                raise ValueError("Unsupported selected text rule")
            row = text_record(pid, src["source_record_id"], binding["field_path"], text, parser, src["fetched_at"])
            row.update(split="test", venue_edition=name, source_url=src["url"], metadata_snapshot_id=manifest["snapshot_id"])
            result[pid] = row
            bindings.append(dict(paper_id=pid, source_record_id=src["source_record_id"], source_url=src["url"],
                raw_path=src["raw_path"], raw_file_sha256=digest(compressed), content_sha256=src["content_sha256"],
                metadata_manifest=manifest_path, metadata_manifest_sha256=digest(manifest_raw),
                metadata_snapshot_id=manifest["snapshot_id"], selection_rule=binding["selection_rule"]))
    if len(result) != 25 or set(result) != {r["paper_id"] for r in selected}:
        raise ValueError("Selected test abstracts are incomplete or duplicated")
    return [result[r["paper_id"]] for r in selected], sorted(bindings, key=lambda r:r["paper_id"])


def archive(files):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as out:
        for name, body in sorted(files.items()):
            entry = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o100644 << 16
            out.writestr(entry, body)
    return stream.getvalue()


def prepare(root):
    root = Path(root).resolve()
    _, protocol_hash = verify_freeze(root)
    subset = verify_subset(root, check=True)
    selection_raw = (root / subset["output"]).read_bytes()
    selected = list(csv.DictReader(io.StringIO(selection_raw.decode("utf-8-sig"))))
    papers, source_bindings = selected_abstracts(root, selected)
    template = (root / "src/gold/annotation_form.html").read_text("utf8")
    common = {"abstracts.jsonl": record_bytes("abstracts.jsonl", [], papers),
        "test_subset_25.csv": selection_raw,
        "test_subset_25_manifest.json": (root / "data/gold/test_subset_25_manifest.json").read_bytes(),
        "dictionary_v3.json": (root / DICTIONARY).read_bytes(),
        "source_bindings.json": json_bytes(source_bindings),
        "GUIDE.md": (root / "docs/TEST_ANNOTATION.md").read_bytes().replace(b"\r\n", b"\n"),
        "verify_labels.py": (root / "src/gold/verify_test_labels.py").read_bytes().replace(b"\r\n", b"\n")}
    kit_id = digest(json_bytes(dict(files={n:digest(b) for n,b in common.items()},
        form_sha256_lf=digest(template.replace("\r\n", "\n").encode()), freeze_sha256=digest((root / FREEZE).read_bytes()),
        inference_sha256=protocol_hash)))
    dictionary = json.loads(common["dictionary_v3.json"])
    entities = [dict(e, label=label) for group,label in (("tasks","Task"),("methods","Method"),("datasets","Dataset")) for e in dictionary[group]]
    packages = {}
    for actor in ("A", "B"):
        data = dict(kit_id=kit_id, annotator=actor, papers=papers, entities=entities,
                    annotation_fields=FIELDS, tracking_fields=TRACK_FIELDS)
        embedded = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
        files = {**common, "label.html": template.replace("__KIT_DATA__", embedded).encode("utf8")}
        tracking = [dict(annotator=actor, split="test", **{k:p[k] for k in (
            "venue_edition", "paper_id", "text_version_id", "normalized_text_sha256")},
            status="not_started", annotation_count="", reviewed_at="", notes="") for p in papers]
        forms = {f"annotations_{actor}.csv": record_bytes("annotations.csv", FIELDS, []),
                 f"test_tracking_{actor}.csv": record_bytes("tracking.csv", TRACK_FIELDS, tracking)}
        manifest = dict(version="test-annotation-kit-v1", kit_id=kit_id, annotator=actor, papers=25,
            per_edition=5, annotation_rows=0, all_tracking_not_started=True,
            readonly_files={n:digest(b) for n,b in files.items()},
            initial_forms={n:digest(b) for n,b in forms.items()},
            source_subset_sha256=digest(selection_raw), dictionary_sha256=digest(common["dictionary_v3.json"]),
            freeze_sha256=digest((root / FREEZE).read_bytes()), inference_sha256=digest((root / SPEC).read_bytes()),
            model_predictions_read=False, model_calls=0, frozen_rules_changed=False,
            source="Selected raw CVF abstracts only; selection applied before raw reads.")
        files.update(forms)
        files["package_manifest.json"] = json_bytes(manifest)
        packages[actor] = files
    return packages


def run(root=REPO_ROOT):
    root = Path(root).resolve()
    packages = prepare(root)
    contents = {}
    for actor, files in packages.items():
        for name, body in files.items():
            contents[within(root, OUTPUT + "/" + actor + "/" + name)] = body
        contents[within(root, OUTPUT + f"/test_annotation_{actor}_25.zip")] = archive(files)
    publish(contents)
    return dict(papers=25, blank_annotation_rows=0, model_calls=0,
                archives=[OUTPUT + f"/test_annotation_{a}_25.zip" for a in ("A", "B")])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    print(json.dumps(run(), ensure_ascii=False, indent=2))
