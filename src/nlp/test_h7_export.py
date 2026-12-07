"""Cache-to-H7 integration, immutable publishing and fail-closed input checks."""
from contextlib import ExitStack
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from contract_v2.text import sha256
from src.collect.contract import load_records
from src.nlp import h7_export as h7
from src.nlp import slm_shards as shards
from src.nlp.dev_slm import numbered, save
from src.nlp.rules import Extractor
from test_a4_nlp import fixture, write_snapshot


class H7ExportTest(unittest.TestCase):
    def setup_fixture(self, root):
        dictionary = dict(version="v3", tasks=[dict(id="task:object-detection", name="Object Detection", aliases=["object detection"])],
            datasets=[dict(id="dataset:coco", name="COCO", aliases=["COCO"])],
            methods=[dict(id="method:transformer", name="Transformer", aliases=["Transformer"])])
        save(root / shards.DICTIONARY, dictionary)
        self.ex = Extractor(dictionary, "blank")
        self.spec = dict(model="fixture", model_digest="a" * 64, options=dict(temperature=0, seed=1, num_ctx=4096, num_predict=1536),
            retry_policy=dict(num_ctx=8192, num_predict=3072), system="fixture", prefix="TARGET:\n",
            schema=dict(type="object"), cache_key_prefix="fixture:")
        self.protocol = "f" * 64
        self.papers, editions = [], []
        for conf, year in (("CVPR", 2024), ("ICCV", 2025)):
            records = fixture(title="Object Detection", abstract="We use Transformer. We evaluate on COCO. We introduce NovelNet.",
                              conference=conf, year=year, root=root)
            name = f"{conf}{year}"
            folder = f"data/processed/{name}/h5"
            write_snapshot(root, folder, records)
            editions.append(dict(name=name, h5_dir=folder))
            p = records["papers.jsonl"][0]
            text = next(t for t in records["text_versions.jsonl"] if t["text_version_id"] == p["abstract_text_version_id"])
            self.papers.append(dict(text, venue_edition=name))
        save(root / "config/trend_graph.json", dict(project_id="mxh_cv_trend", editions=editions,
            nlp_manifest="data/processed/mxh_cv_trend/nlp/snapshot_manifest.json"))
        save(root / shards.FREEZE, dict(configuration=h7.CONFIGURATION, technical_terms_enabled=False, abstract_only=True))
        save(root / shards.RUNTIME_PATCH, dict(fixture=True))
        self.folder = root / "merged"
        save(self.folder / "bundle.json", dict(version="slm-bundle-v1", scope="all", protocol_sha256=self.protocol,
            merged_shards=[[0, 2], [1, 2]], inputs=shards.bindings(self.papers)))
        for i, paper in enumerate(self.papers):
            prompt = self.spec["prefix"] + numbered(self.ex, paper["normalized_text"])
            key = sha256(json.dumps([self.spec["cache_key_prefix"] + paper["text_version_id"], prompt,
                                    self.spec["model_digest"]], ensure_ascii=False).encode())
            proposal = dict(entities=[dict(text="Transformer", type="Method", entity_id="method:transformer", active=[1]),
                dict(text="COCO", type="Dataset", entity_id="dataset:coco", active=[2]),
                dict(text="NovelNet", type="Method", entity_id="method:invented", active=[3])])
            rec = dict(key=key, model="fixture", model_digest="a" * 64, done_reason="stop",
                metrics=dict(prompt_eval_count=30, eval_count=30), response=json.dumps(proposal),
                params=dict(schema=self.spec["schema"], system=self.spec["system"], options=self.spec["options"], think=False))
            save(self.folder / "cache" / (key + ".json"), rec)
            row = dict(**shards.bindings([paper])[0], protocol_sha256=self.protocol, prompt=prompt,
                request_sha256=sha256((self.spec["system"] + "\n" + prompt).encode()),
                attempts=[dict(cache_key=key, sha256=sha256((self.folder / "cache" / (key + ".json")).read_bytes()), valid=True)],
                status="ok", machine=dict(machine_id=["a-cuda", "b-m1"][i], backend_declared=["CUDA", "Metal"][i], live_model_digest="a" * 64),
                source_commit="fixture", recorded_at="2026-11-30T12:00:00+00:00")
            save(self.folder / "papers" / shards.entry_name(paper["paper_id"]), row)
        self.out = root / "data/processed/mxh_cv_trend/nlp"
        stack = ExitStack()
        stack.enter_context(patch.object(shards, "verify_freeze", return_value=(self.spec, self.protocol)))
        stack.enter_context(patch.object(shards, "inventory", return_value=self.papers))
        stack.enter_context(patch.object(shards.client, "generate", side_effect=AssertionError("No inference during export")))
        return stack

    def test_complete_export_replay_and_h8_reader(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.setup_fixture(root):
                result = h7.run(root, self.folder)
                self.assertEqual((result["papers"], result["machines"]), (2, {"a-cuda": 1, "b-m1": 1}))
                edges = load_records(self.out / "edges.csv")
                self.assertEqual(len(edges), 4)
                self.assertEqual({e["dst"] for e in edges}, {"method:transformer", "dataset:coco"})
                # A task appearing only in the title must not enter the abstract-only output.
                self.assertNotIn("task:object-detection", {e["dst"] for e in edges})
                review = load_records(self.out / "needs_review.csv")
                self.assertEqual(len(review), 2)
                self.assertTrue(all(r["entity_id"] is None and not r["candidate_ids"] for r in review))
                provenance = [json.loads(line) for line in (self.out / "inference_provenance.jsonl").read_text().splitlines()]
                self.assertEqual([r["machine"]["machine_id"] for r in provenance], ["a-cuda", "b-m1"])
                manifest = shards.read(self.out / "snapshot_manifest.json")
                self.assertEqual(len(manifest["files"]), 9)
                self.assertTrue(h7.run(root, self.folder, verify_only=True)["deterministic_replay"])
                self.assertEqual(h7.run(root, self.folder)["snapshot_id"], result["snapshot_id"])

    def test_missing_receipt_or_response_never_publishes(self):
        for kind in ("papers", "cache"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                with self.setup_fixture(root):
                    next((self.folder / kind).glob("*.json")).unlink()
                    with self.assertRaises((ValueError, FileNotFoundError)):
                        h7.run(root, self.folder)
                    self.assertFalse(self.out.exists())

    def test_bad_header_extra_receipt_and_extra_cache_rejected(self):
        for change in ("dev", "duplicate", "incomplete", "binding", "receipt", "cache"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                with self.setup_fixture(root):
                    header = shards.read(self.folder / "bundle.json")
                    if change == "dev": header["scope"] = "dev"
                    elif change == "duplicate": header["merged_shards"] = [[0, 2], [0, 2]]
                    elif change == "incomplete": header["merged_shards"] = [[0, 2]]
                    elif change == "binding": header["inputs"][0]["text_version_id"] = "stale"
                    elif change == "receipt": save(self.folder / "papers/extra.json", {})
                    else: save(self.folder / "cache/extra.json", {})
                    save(self.folder / "bundle.json", header)
                    with self.assertRaises(ValueError): h7.run(root, self.folder)
                    self.assertFalse(self.out.exists())

    def test_failed_or_tampered_cache_rejected_before_publish(self):
        for change in ("failed", "raw", "protocol", "machine"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                with self.setup_fixture(root):
                    path = next((self.folder / "papers").glob("*.json"))
                    row = shards.read(path)
                    if change == "failed": row["status"] = "failed"
                    elif change == "protocol": row["protocol_sha256"] = "wrong"
                    elif change == "machine": row["machine"]["live_model_digest"] = "b" * 64
                    else:
                        cache = self.folder / "cache" / (row["attempts"][-1]["cache_key"] + ".json")
                        cache.write_bytes(cache.read_bytes() + b" ")
                    save(path, row)
                    with self.assertRaises(ValueError): h7.run(root, self.folder)
                    self.assertFalse(self.out.exists())

    def test_output_tamper_blocked_without_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.setup_fixture(root):
                h7.run(root, self.folder)
                path = self.out / "inference_provenance.jsonl"
                changed = path.read_bytes() + b"\n"
                path.write_bytes(changed)
                with self.assertRaisesRegex(ValueError, "replay"): h7.run(root, self.folder, verify_only=True)
                with self.assertRaisesRegex(ValueError, "overwrite"): h7.run(root, self.folder)
                self.assertEqual(path.read_bytes(), changed)

    def test_retry_uses_final_valid_response_and_preserves_both_attempts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.setup_fixture(root):
                paper = self.papers[0]
                path = self.folder / "papers" / shards.entry_name(paper["paper_id"])
                row = shards.read(path)
                first_path = self.folder / "cache" / (row["attempts"][0]["cache_key"] + ".json")
                first = shards.read(first_path)
                final = deepcopy(first)
                first.update(response="{", done_reason="length")
                save(first_path, first)
                row["attempts"][0].update(sha256=sha256(first_path.read_bytes()), valid=False)
                key = sha256(json.dumps([self.spec["cache_key_prefix"] + paper["text_version_id"] + ":retry-long",
                    row["prompt"], self.spec["model_digest"]], ensure_ascii=False).encode())
                final["key"] = key
                final["params"]["options"].update(self.spec["retry_policy"])
                final_path = self.folder / "cache" / (key + ".json")
                save(final_path, final)
                row["attempts"].append(dict(cache_key=key, sha256=sha256(final_path.read_bytes()), valid=True))
                save(path, row)
                self.assertEqual(h7.run(root, self.folder)["edges"], 4)
                provenance = [json.loads(line) for line in (self.out / "inference_provenance.jsonl").read_text().splitlines()]
                self.assertEqual(len(provenance[0]["attempts"]), 2)

    def test_unsupported_postprocess_configuration_blocked(self):
        for key, value in (("configuration", "other"), ("technical_terms_enabled", True), ("abstract_only", False)):
            with self.subTest(key=key), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                with self.setup_fixture(root):
                    freeze = shards.read(root / shards.FREEZE)
                    freeze[key] = value
                    save(root / shards.FREEZE, freeze)
                    with self.assertRaisesRegex(ValueError, "configuration"): h7.run(root, self.folder)
                    self.assertFalse(self.out.exists())

    def test_relation_role_is_not_accepted_edge_and_slm_evidence_prefix(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.setup_fixture(root):
                graph = shards.read(root / "config/trend_graph.json")
                _, original = h7.load_inputs(root, [e["h5_dir"] + "/snapshot_manifest.json" for e in graph["editions"]])
                paper = self.papers[0]
                start = paper["normalized_text"].index("Transformer")
                row = dict(paper_id=paper["paper_id"], text_version_id=paper["text_version_id"], start_char=start,
                    end_char=start + len("Transformer"), evidence_text="Transformer", entity_type="Method",
                    entity_id="method:transformer", relation_type="USES_METHOD", rule_id="slm-dev-entity-role")
                no_edges = h7.tables(original, self.papers, {h7.ner_key(row): row}, {}, self.ex)
                self.assertFalse(no_edges["nodes.csv"])
                self.assertFalse(no_edges["edges.csv"])
                accepted = h7.tables(original, self.papers, {h7.ner_key(row): row}, {h7.re_key(row): row}, self.ex)
                self.assertEqual(accepted["evidence.jsonl"][0]["rule_id"], "slm-method-frozen-hybrid")
                stale = deepcopy(row); stale["evidence_text"] = "wrong"
                with self.assertRaisesRegex(ValueError, "span/text"):
                    h7.tables(original, self.papers, {}, {h7.re_key(stale): stale}, self.ex)


if __name__ == "__main__":
    unittest.main()
