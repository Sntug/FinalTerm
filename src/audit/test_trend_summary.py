"""Audit scoring weights, adjudication and Git-pinned anti-shrinking gates."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from src.audit.trend_sampling import select_samples, PROVENANCE, CONFIG
from src.audit.trend_forms import ADJ_FIELDS, ADJ_MUTABLE, fingerprint
from src.audit.sampling import csv_bytes, EDGE_FIELDS, NODE_FIELDS
from src.audit.trend_summary import aggregate, verify, baseline, wilson, POLICY
from src.collect.common import REPO_ROOT
from src.clean.text import sha256

class AggregateTest(unittest.TestCase):
    def grade(self,sid,status="correct",reviewer="A",**extra):
        return dict(sample_id=sid,review_status=status,error_group="" if status=="correct" else "other",
            review_notes="" if status=="correct" else "Evidence mismatch",reviewer_name=reviewer,
            reviewed_at="2027-01-01T10:00:00+00:00",assigned_reviewer=reviewer,**extra)

    def fixture(self):
        edges=[self.grade("e1",edge_id="e1",type="AUTHORED",review_phase="primary",weight=1),
               self.grade("e2","incorrect",edge_id="e2",type="STUDIES_TASK",review_phase="primary",weight=999),
               self.grade("cross","incorrect","B",edge_id="e2",type="STUDIES_TASK",review_phase="cross",weight=999)]
        nodes=[self.grade("node")]
        decisions=[dict(sample_id=e,edge_id=e,final_status="pending_review",resolution_notes="",
                        adjudicator="",reviewed_at="",confirmed_by="") for e in ("e1","e2")]
        strata={"AUTHORED":dict(population=90,sampled=1),"STUDIES_TASK":dict(population=10,sampled=1)}
        return edges,nodes,decisions,strata

    def test_population_weights_not_sample_counts_or_edge_weight(self):
        out=aggregate(*self.fixture())
        self.assertAlmostEqual(out["P_graph"],.9)
        self.assertEqual(out["P_NLP"],0)
        self.assertEqual(out["primary_unique_edges"],2)
        self.assertEqual(out["cross_review_rows"],1)
        self.assertFalse(out["graph_point_estimate_exceeds_90"])
        self.assertIsNone(out["aggregate_ci95"])

    def test_disagreement_blocks_then_final_label_used_once(self):
        edges,nodes,decisions,strata=self.fixture()
        edges[-1].update(review_status="correct",error_group="",review_notes="")
        with self.assertRaisesRegex(ValueError,"Unresolved"):aggregate(edges,nodes,decisions,strata)
        decisions[-1].update(final_status="correct",resolution_notes="Both reread the source",
            adjudicator="A and B",reviewed_at="2027-01-01T11:00:00+00:00",confirmed_by="A|B")
        result=aggregate(edges,nodes,decisions,strata)
        self.assertEqual(result["P_graph"],1)
        self.assertEqual(result["by_type"]["STUDIES_TASK"]["correct"],1)
        self.assertEqual(result["cross_disagreements_resolved"],1)

    def test_unverifiable_is_not_correct_and_pending_never_drops_from_denominator(self):
        edges,nodes,decisions,strata=self.fixture()
        edges[1].update(review_status="unverifiable")
        edges[2].update(review_status="unverifiable")
        self.assertEqual(aggregate(edges,nodes,decisions,strata)["P_graph"],.9)
        nodes[0]["review_status"]="pending_review"
        with self.assertRaisesRegex(ValueError,"must be graded"):aggregate(edges,nodes,decisions,strata)

    def test_unsigned_or_early_adjudication_rejected(self):
        edges,nodes,decisions,strata=self.fixture()
        decisions[-1].update(final_status="correct",resolution_notes="reason",adjudicator="name",
                            reviewed_at="2027-01-01T11:00:00+00:00",confirmed_by="A")
        with self.assertRaisesRegex(ValueError,"A\\|B"):aggregate(edges,nodes,decisions,strata)
        decisions[-1].update(confirmed_by="A|B",reviewed_at="2026-01-01T11:00:00+00:00")
        with self.assertRaisesRegex(ValueError,"predates"):aggregate(edges,nodes,decisions,strata)

    def test_known_wilson_and_empty_stratum(self):
        self.assertIsNone(wilson(0,0))
        self.assertAlmostEqual(wilson(10,10)[0],.7224672,places=6)
        self.assertAlmostEqual(wilson(0,10)[1],.2775328,places=6)

class CommittedSampleTest(unittest.TestCase):
    def setup_repo(self,root):
        def write(path,body):
            p=root/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(body)
        cfgraw=(REPO_ROOT/CONFIG).read_bytes();self.cfg=json.loads(cfgraw)
        write(CONFIG,cfgraw);write(POLICY,(REPO_ROOT/POLICY).read_bytes());write(".gitattributes",b"* -text\n")
        policy=json.loads((REPO_ROOT/POLICY).read_text("utf8"))
        for name in policy["aggregation_code_sha256_lf"]:write(name,(REPO_ROOT/name).read_bytes())
        self.folder=root/self.cfg["output_dir"]
        self.graph=dict(snapshot_id="snapshot:fixture",project_id="mxh_cv_trend",h7=dict(fixture=False))
        graphraw=json.dumps(self.graph).encode();write(self.cfg["snapshot_manifest"],graphraw)
        report=dict(locked=True,mode="lock",snapshot_id=self.graph["snapshot_id"],content_sha256="b"*64,
            h7=dict(fixture=False),conditions={k:dict(passed=True) for k in ("contract","double_load","recount")})
        report_raw=json.dumps(report).encode();write(self.cfg["lock_report"],report_raw)
        nodes=[dict(id=f"{label}:{i}",label=label,name="Name",owner="A",properties_json={},source_record_ids=[])
               for label in ("Author","Institution") for i in range(35)]
        edges=[dict(edge_id=f"{typ}:{i}",type=typ,src="Author:0",dst="Institution:0",weight=1,
                paper_ids=[],evidence_ids=[],owner="A",validation_status="accepted")
               for typ in self.cfg["edge_samples_by_type"] for i in range(35)]
        self.data={"nodes.csv":nodes,"edges.csv":edges,"evidence.jsonl":[]}
        prov=dict(snapshot_id=self.graph["snapshot_id"],snapshot_manifest_sha256=sha256(graphraw),
                  graph_content_sha256="b"*64,audit_config_sha256=sha256(cfgraw),sample_mode="official_after_R1")
        e,n,counts=select_samples(self.data,self.cfg,prov)
        adj=[dict(sample_id=r["sample_id"],edge_id=r["edge_id"],final_status="pending_review",resolution_notes="",
                  adjudicator="",reviewed_at="",confirmed_by="") for r in e if r["review_phase"]=="primary"]
        payloads={"edge_sample.csv":csv_bytes(EDGE_FIELDS+PROVENANCE,e),
                  "node_sample.csv":csv_bytes(NODE_FIELDS+PROVENANCE,n),
                  "edge_adjudication.csv":csv_bytes(ADJ_FIELDS,adj)}
        self.meta=dict(**prov,config=CONFIG,config_declared=self.cfg,seed=self.cfg["seed"],
            source_manifest=self.cfg["snapshot_manifest"],lock_report=self.cfg["lock_report"],
            lock_report_sha256=sha256(report_raw),code_sha256_lf={},**counts,
            edge_form_fingerprint=fingerprint(e),node_form_fingerprint=fingerprint(n),
            adjudication_form_fingerprint=fingerprint(adj,ADJ_MUTABLE),
            files={name:sha256(body) for name,body in payloads.items()})
        for name,body in payloads.items():write(self.cfg["output_dir"]+"/"+name,body)
        self.write_manifest()
        subprocess.run(["git","init","-q"],cwd=root,check=True)
        self.ref=self.commit(root)
        self.edges=e;self.nodes=n

    def write_manifest(self):
        (self.folder/"sample_manifest.json").write_bytes(json.dumps(self.meta).encode())

    def commit(self,root):
        subprocess.run(["git","add","."],cwd=root,check=True)
        subprocess.run(["git","-c","user.name=Fixture","-c","user.email=fixture@example.invalid",
                        "commit","--no-gpg-sign","-qm","fixture"],cwd=root,check=True)
        return subprocess.check_output(["git","rev-parse","HEAD"],cwd=root,text=True).strip()

    def verify(self,root,ref=None):
        with patch("src.audit.trend_summary.read_manifest",return_value=(self.graph,self.data)), \
             patch("src.audit.trend_summary.read_snapshot",return_value=(self.graph,[],[])), \
             patch("src.audit.trend_summary.content_hash",return_value="b"*64):
            return verify(root,self.cfg["output_dir"],ref or self.ref)

    def test_pristine_commit_and_removal_or_fixed_field_tamper(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.setup_repo(root)
            self.verify(root)
            file=self.folder/"edge_sample.csv";original=file.read_bytes()
            file.write_bytes(csv_bytes(EDGE_FIELDS+PROVENANCE,self.edges[:-1]))
            with self.assertRaisesRegex(ValueError,"membership"):self.verify(root)
            file.write_bytes(original)
            tampered=deepcopy(self.edges);tampered[0]["weight"]=7
            file.write_bytes(csv_bytes(EDGE_FIELDS+PROVENANCE,tampered))
            with self.assertRaisesRegex(ValueError,"immutable"):self.verify(root)

    def test_config_or_manifest_changed_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.setup_repo(root)
            original=(root/CONFIG).read_bytes();(root/CONFIG).write_bytes(original+b" ")
            with self.assertRaisesRegex(ValueError,"config changed"):self.verify(root)
            (root/CONFIG).write_bytes(original)
            self.meta["primary_edges"]-=1;self.write_manifest()
            with self.assertRaisesRegex(ValueError,"manifest differs"):self.verify(root)

    def test_recommitting_a_shrunk_sample_still_fails_regeneration(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.setup_repo(root)
            file=self.folder/"edge_sample.csv"
            shrunk=[r for r in self.edges if r["sample_id"]!=self.edges[0]["sample_id"]]
            # Remove its cross row too if present, and its adjudication slot.
            shrunk=[r for r in shrunk if r["edge_id"]!=self.edges[0]["edge_id"]]
            file.write_bytes(csv_bytes(EDGE_FIELDS+PROVENANCE,shrunk))
            self.meta["files"]["edge_sample.csv"]=sha256(file.read_bytes())
            self.meta["edge_form_fingerprint"]=fingerprint(shrunk)
            self.write_manifest();ref=self.commit(root)
            with self.assertRaisesRegex(ValueError,"full-size"):self.verify(root,ref)

    def test_graded_commit_and_dryrun_cannot_be_baseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.setup_repo(root)
            graded=deepcopy(self.edges);graded[0]["review_status"]="correct"
            file=self.folder/"edge_sample.csv";file.write_bytes(csv_bytes(EDGE_FIELDS+PROVENANCE,graded))
            self.meta["files"]["edge_sample.csv"]=sha256(file.read_bytes())
            self.write_manifest();ref=self.commit(root)
            with self.assertRaisesRegex(ValueError,"ungraded"):self.verify(root,ref)
            self.meta["sample_mode"]="dry_run_not_for_quality_claims";self.write_manifest();ref=self.commit(root)
            with self.assertRaisesRegex(ValueError,"Dry-run"):self.verify(root,ref)

    def test_aggregation_code_changed_after_pin_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.setup_repo(root)
            path=root/"src/audit/trend_summary.py";path.write_bytes(path.read_bytes()+b"\n")
            with self.assertRaisesRegex(ValueError,"Aggregation code changed"):
                self.verify(root)

if __name__=="__main__":unittest.main()
