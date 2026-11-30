"""Deterministic stratified audit selection and official H8 lock gates."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from src.audit.trend_sampling import select_samples, require_lock, run, load_config, CONFIG
from src.collect.common import REPO_ROOT

class TrendSamplingTest(unittest.TestCase):
    def setUp(self):
        self.cfg=json.loads((REPO_ROOT/CONFIG).read_text("utf8"))
        self.prov=dict(snapshot_id="snapshot:test",snapshot_manifest_sha256="a"*64,
            graph_content_sha256="b"*64,audit_config_sha256="c"*64,sample_mode="dry_run_not_for_quality_claims")
        self.nodes=[dict(id=f"{label}:{i}",label=label,name=f"Name{i}",owner="A",
            properties_json={},source_record_ids=[]) for label in ("Author","Institution") for i in range(40)]
        self.edges=[dict(edge_id=f"{typ}:{i}",type=typ,src="Author:0",dst="Institution:0",weight=99,
            paper_ids=[],evidence_ids=[],owner="A",validation_status="accepted")
            for typ in self.cfg["edge_samples_by_type"] for i in range(40)]
        self.data={"nodes.csv":self.nodes,"edges.csv":self.edges,"evidence.jsonl":[]}

    def test_full_counts_provenance_and_cross_never_adds_primary_units(self):
        edges,nodes,counts=select_samples(self.data,self.cfg,self.prov)
        self.assertEqual((counts["primary_edges"],counts["cross_rows"],counts["nodes"]),(195,20,30))
        primary={r["edge_id"]:r for r in edges if r["review_phase"]=="primary"}
        for row in edges+nodes:
            self.assertEqual(row["snapshot_manifest_sha256"],"a"*64)
            self.assertEqual(row["review_status"],"pending_review")
        for row in edges:
            if row["review_phase"]=="cross":
                self.assertNotEqual(row["assigned_reviewer"],primary[row["edge_id"]]["assigned_reviewer"])
        self.assertEqual(sum(n["label"]=="Author" for n in nodes),20)
        self.assertEqual(sum(n["label"]=="Institution" for n in nodes),10)
        self.assertTrue(all("random" in n["selection_reasons"][0] for n in nodes))

    def test_input_order_does_not_change_sample_and_seed_does(self):
        a=select_samples(self.data,self.cfg,self.prov)
        reverse={k:list(reversed(v)) for k,v in self.data.items()}
        self.assertEqual(a,select_samples(reverse,self.cfg,self.prov))
        cfg=dict(self.cfg,seed=self.cfg["seed"]+1)
        b=select_samples(self.data,cfg,self.prov)
        self.assertNotEqual({r["edge_id"] for r in a[0]},{r["edge_id"] for r in b[0]})

    def test_small_strata_are_censused_and_missing_evidence_is_rejected(self):
        data=deepcopy(self.data);data["edges.csv"]=data["edges.csv"][:2]
        edges,_,counts=select_samples(data,self.cfg,self.prov)
        self.assertEqual(counts["primary_edges"],2)
        data["edges.csv"][0]["evidence_ids"]=["missing"]
        with self.assertRaisesRegex(ValueError,"Missing edge evidence"):select_samples(data,self.cfg,self.prov)

    def test_official_requires_matching_locked_nonfixture_and_three_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/self.cfg["lock_report"];path.parent.mkdir(parents=True)
            manifest=dict(snapshot_id="s",h7=dict(fixture=False))
            report=dict(locked=True,mode="lock",snapshot_id="s",content_sha256="hash",
                h7=dict(fixture=False),conditions={k:dict(passed=True) for k in ("contract","double_load","recount")})
            def write(value):path.write_text(json.dumps(value),encoding="utf8")
            write(report);require_lock(root,self.cfg,manifest,"hash")
            for field,value in [("locked",False),("mode","dryrun"),("snapshot_id","other"),
                                ("content_sha256","wrong"),("h7",dict(fixture=True))]:
                bad=dict(report,**{field:value});write(bad)
                with self.assertRaises(ValueError):require_lock(root,self.cfg,manifest,"hash")
            bad=deepcopy(report);bad["conditions"]["recount"]["passed"]=False;write(bad)
            with self.assertRaises(ValueError):require_lock(root,self.cfg,manifest,"hash")

    def test_output_not_overwritten_and_dryrun_cannot_use_official_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);cfgpath=root/CONFIG;cfgpath.parent.mkdir(parents=True)
            cfgpath.write_text(json.dumps(self.cfg),encoding="utf8")
            with self.assertRaisesRegex(ValueError,"separate output"):
                run(root,dry_run=True)
            out=root/"outputs/trial";out.mkdir(parents=True);(out/"review.csv").write_text("human",encoding="utf8")
            with self.assertRaisesRegex(ValueError,"Never overwrite"):
                run(root,dry_run=True,output_dir="outputs/trial")
            with self.assertRaisesRegex(ValueError,"predeclared"):
                run(root,output_dir="outputs/other")

    def test_config_requires_declared_strata_sizes_and_integer_seed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/CONFIG;path.parent.mkdir(parents=True)
            for change in [dict(seed=True),dict(edge_samples_by_type={"USES_METHOD":30}),
                           dict(node_samples_by_label={"Author":20}),dict(cross_reviews_per_person=0)]:
                path.write_text(json.dumps(dict(self.cfg,**change)),encoding="utf8")
                with self.assertRaises(ValueError):load_config(root,CONFIG)

    def test_same_content_with_different_snapshot_id_still_requires_matching_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/self.cfg["lock_report"];path.parent.mkdir(parents=True)
            report=dict(locked=True,mode="lock",snapshot_id="official",content_sha256="same-content",
                h7=dict(fixture=False),conditions={k:dict(passed=True) for k in ("contract","double_load","recount")})
            path.write_text(json.dumps(report),encoding="utf8")
            manifest=dict(snapshot_id="copied-dryrun",h7=dict(fixture=False))
            with self.assertRaisesRegex(ValueError,"receipt differs"):
                require_lock(root,self.cfg,manifest,"same-content")


if __name__=="__main__":unittest.main()
