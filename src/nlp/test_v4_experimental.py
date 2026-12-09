"""Unit tests for isolated experimental NLP v4 clause vetoes, author cues, and official freeze invariance."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from src.collect.common import REPO_ROOT
from . import dev_precision as dp
from .rules import Extractor
from .v4_experimental import (
    V4Extractor,
    _load_repaired_sidecar,
    dedupe_proposals,
    flexible_occurrences,
    is_degeneration_loop,
    replay_v4,
    v4_parse_predictions,
    v4_veto_relations,
)


def mini_dict():
    return {
        "version": "v4",
        "tasks": [
            {"id": "task:3d-reconstruction", "name": "3D Reconstruction", "aliases": ["3D reconstruction", "3D scene reconstruction"]},
            {"id": "task:novel-view-synthesis", "name": "Novel View Synthesis", "aliases": ["novel view synthesis"]},
            {"id": "task:image-generation", "name": "Image Generation", "aliases": ["image generation"]},
            {"id": "task:instance-segmentation", "name": "Instance Segmentation", "aliases": ["instance segmentation"]},
            {"id": "task:semantic-segmentation", "name": "Semantic Segmentation", "aliases": ["semantic segmentation"]},
        ],
        "methods": [
            {"id": "method:diffusion-model", "name": "Diffusion Model", "aliases": ["Diffusion Model", "diffusion model", "diffusion models"]},
            {"id": "method:nerf", "name": "NeRF", "aliases": ["NeRF", "Neural Radiance Fields"]},
            {"id": "method:vision-transformer", "name": "Vision Transformer", "aliases": ["Vision Transformer", "Vision Transformers", "ViT"]},
            {"id": "method:3d-gaussian-splatting", "name": "3D Gaussian Splatting", "aliases": ["3D Gaussian Splatting", "3D Gaussian splatting", "3DGS", "3D Gaussians"]},
            {"id": "method:generative-adversarial-network", "name": "Generative Adversarial Network", "aliases": ["GAN", "GANs"]},
            {"id": "method:optimal-transport", "name": "Optimal Transport", "aliases": ["Optimal Transport"]},
            {"id": "method:contrastive-learning", "name": "Contrastive Learning", "aliases": ["Contrastive Learning"]},
            {"id": "method:multiple-instance-learning", "name": "Multiple Instance Learning", "aliases": ["Multiple Instance Learning"]},
            {"id": "method:transformer", "name": "Transformer", "aliases": ["Transformer", "Transformers"]},
            {"id": "method:large-language-model", "name": "Large Language Model", "aliases": ["Multi-Modal LLMs", "Multimodal LLMs", "MLLMs"]},
        ],
        "datasets": [
            {"id": "dataset:imagenet", "name": "ImageNet", "aliases": ["ImageNet"]},
            {"id": "dataset:cifar-10", "name": "CIFAR-10", "aliases": ["CIFAR-10"]},
        ],
    }


def make_paper(pid, text):
    return {
        "paper_id": pid,
        "text_version_id": pid + ":v1",
        "normalized_text": text,
    }


class V4ExperimentalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ext = V4Extractor(mini_dict(), "blank")

    def candidates_by_id(self, text, field="abstract"):
        return {c.entity_id: c for c in self.ext.candidates(text, field, text)}

    def test_negative_baseline_and_contrastive_leaks(self):
        cases = [
            ("We propose FooNet instead of Diffusion Model.", "method:diffusion-model"),
            ("Unlike NeRF, our method reconstructs 3D scenes quickly.", "method:nerf"),
            ("Compared with Vision Transformer, our architecture is faster.", "method:vision-transformer"),
            ("Rather than using Diffusion Model, we design a linear decoder.", "method:diffusion-model"),
            ("Similar to Vision Transformers, this paper identifies artifacts in Vision Mamba.", "method:vision-transformer"),
            ("Previous methods, including NeRF, suffer from slow rendering.", "method:nerf"),
            ("In contrast to 3D Gaussian Splatting, our method uses meshes.", "method:3d-gaussian-splatting"),
        ]
        for text, eid in cases:
            with self.subTest(text=text):
                cands = self.candidates_by_id(text)
                self.assertIn(eid, cands)
                self.assertIsNone(cands[eid].rule_id, f"Expected veto for {eid} in: {text}")
                self.assertIn(cands[eid].reason, ("prior_work_or_baseline", "negated_or_mixed_claim"))

    def test_negative_negation_leaks(self):
        cases = [
            ("We do not rely on any heavy iterative optimization or multi-stage Diffusion Model.", "method:diffusion-model"),
            ("We do not use, nor depend on, Diffusion Model.", "method:diffusion-model"),
            ("Diffusion Model is not used in our pipeline.", "method:diffusion-model"),
            ("Diffusion Model (DM) is not used in our pipeline.", "method:diffusion-model"),
            ("NeRF is never required in our framework.", "method:nerf"),
            ("Vision Transformer cannot be applied here.", "method:vision-transformer"),
            ("A NeRF-free framework for novel view synthesis.", "method:nerf"),
        ]
        for text, eid in cases:
            with self.subTest(text=text):
                cands = self.candidates_by_id(text)
                self.assertIn(eid, cands)
                self.assertIsNone(cands[eid].rule_id, f"Expected veto for {eid} in: {text}")
                self.assertEqual(cands[eid].reason, "negated_or_mixed_claim")

    def test_title_negation_and_beyond_vetoes(self):
        title_cases = [
            ("NeRF-Free Dynamic View Synthesis", "method:nerf", "negated_or_mixed_claim"),
            ("Scene Generation Without Diffusion Model", "method:diffusion-model", "negated_or_mixed_claim"),
            ("Beyond NeRF: Fast View Synthesis", "method:nerf", "prior_work_or_baseline"),
        ]
        for title, eid, expected_reason in title_cases:
            with self.subTest(title=title):
                cands = self.candidates_by_id(title, field="title")
                self.assertIn(eid, cands)
                self.assertIsNone(cands[eid].rule_id)
                self.assertEqual(cands[eid].reason, expected_reason)

    def test_positive_preservations(self):
        pos_cases = [
            ("We propose a 3D reconstruction method without camera poses.", "task:3d-reconstruction", "a4-task-current"),
            ("Unlike prior works, our method uses Diffusion Model for image generation.", "method:diffusion-model", "b5-method-use"),
            ("We evaluate our model on ImageNet.", "dataset:imagenet", "a4-dataset-evaluate"),
            ("Diffusion Model for Controllable Image Generation", "method:diffusion-model", "b5-method-title"),
        ]
        for text, eid, expected_rule in pos_cases:
            field = "title" if expected_rule.endswith("-title") else "abstract"
            with self.subTest(text=text):
                cands = self.candidates_by_id(text, field=field)
                self.assertIn(eid, cands)
                self.assertEqual(cands[eid].rule_id, expected_rule)
                self.assertIsNone(cands[eid].reason)

    def test_strict_slm_author_cue_rejects_background_passive(self):
        text = (
            "As a mainstream technique for 3D reconstruction, 3D Gaussian splatting (3DGS) "
            "has been applied in a wide range of applications and services."
        )
        paper = make_paper("p:bg", text)
        start = text.index("3D Gaussian splatting")
        end = start + len("3D Gaussian splatting")
        t1_m = {
            ("p:bg", "p:bg:v1", start, end, "Method"): {
                "paper_id": "p:bg",
                "text_version_id": "p:bg:v1",
                "start_char": start,
                "end_char": end,
                "evidence_text": "3D Gaussian splatting",
                "entity_type": "Method",
                "entity_id": "method:3d-gaussian-splatting",
            }
        }
        t2_m = {
            ("p:bg", "p:bg:v1", start, end, "Method"): {
                **t1_m[("p:bg", "p:bg:v1", start, end, "Method")],
                "relation_type": "USES_METHOD",
                "rule_id": "slm-dev-entity-role",
            }
        }
        kept, removed = v4_veto_relations(self.ext, [paper], {}, t1_m, t2_m)
        self.assertEqual(kept, {})
        self.assertEqual(len(removed), 1)
        self.assertEqual(removed[0]["filter_reason"], "no_author_cue_for_slm_method")

    def test_title_method_target_or_subject_vetoes(self):
        cases = [
            ("RemedyGS: Defend 3D Gaussian Splatting Against Computation Cost Attacks", "method:3d-gaussian-splatting"),
            ("From Alexnet to Transformers: Measuring the Non-linearity of Deep Neural Networks with Affine Optimal Transport", "method:transformer"),
            ("GuardSplat: Efficient and Robust Watermarking for 3D Gaussian Splatting", "method:3d-gaussian-splatting"),
            ("MMReason: An Open-Ended Multi-Modal Multi-Step Reasoning Benchmark for MLLMs Toward AGI", "method:large-language-model"),
            ("Cracking Instance Jigsaw Puzzles: An Alternative to Multiple Instance Learning for Whole Slide Image Analysis", "method:multiple-instance-learning"),
            ("nnWNet: Rethinking the Use of Transformers in Biomedical Image Segmentation", "method:transformer"),
            ("Towards Understanding Cross-Attention in Diffusion Models", "method:diffusion-model"),
            ("Attacking Diffusion Models with Adversarial Prompts", "method:diffusion-model"),
            ("Robust Watermarking with Security Guarantees for Diffusion Models", "method:diffusion-model"),
        ]
        for title, eid in cases:
            with self.subTest(title=title, eid=eid):
                cands = self.candidates_by_id(title, field="title")
                self.assertIn(eid, cands)
                self.assertIsNone(cands[eid].rule_id, f"Expected veto for {eid} in: {title}")
                self.assertIn(cands[eid].reason, ("title_method_as_target_or_subject", "prior_work_or_baseline"))

    def test_title_method_instrumental_and_positive_preservations(self):
        cases = [
            ("From Alexnet to Transformers: Measuring the Non-linearity of Deep Neural Networks with Affine Optimal Transport", "method:optimal-transport", "b5-method-title"),
            ("GaussianDreamer: Fast Generation from Text to 3D Gaussians by Bridging 2D and 3D Diffusion Models", "method:diffusion-model", "b5-method-title"),
            ("CL-MVSNet: Unsupervised Multi-View Stereo with Dual-Level Contrastive Learning", "method:contrastive-learning", "b5-method-title"),
            ("Easy2Hard: From Partially to Fully Unmatched Modalities as Negative Samples in Contrastive Learning", "method:contrastive-learning", "b5-method-title"),
            ("Chain-of-Frames: Advancing Video Understanding in Multimodal LLMs via Frame-Aware Reasoning", "method:large-language-model", "b5-method-title"),
        ]
        for title, eid, expected_rule in cases:
            with self.subTest(title=title, eid=eid):
                cands = self.candidates_by_id(title, field="title")
                self.assertIn(eid, cands)
                self.assertEqual(cands[eid].rule_id, expected_rule)
                self.assertIsNone(cands[eid].reason)

    def test_dataset_evaluation_preserved_with_outperforms_baseline(self):
        text = "Extensive experiments on ImageNet and CIFAR-10 demonstrate that our method consistently outperforms traditional ensemble attacks."
        cands = self.candidates_by_id(text, field="abstract")
        self.assertEqual(cands["dataset:imagenet"].rule_id, "a4-dataset-experiments")
        self.assertEqual(cands["dataset:cifar-10"].rule_id, "a4-dataset-experiments")

    def test_output_representation_3d_gaussians_veto(self):
        text = "We introduce Gaussian Atlas, a representation of 3D Gaussians with dense 2D grids, which enables the fine-tuning of 2D diffusion models for generating 3D Gaussians."
        paper = make_paper("p:xiang", text)
        start = text.rfind("3D Gaussians")
        end = start + len("3D Gaussians")
        t1_m = {
            ("p:xiang", "p:xiang:v1", start, end, "Method"): {
                "paper_id": "p:xiang",
                "text_version_id": "p:xiang:v1",
                "start_char": start,
                "end_char": end,
                "evidence_text": "3D Gaussians",
                "entity_type": "Method",
                "entity_id": "method:3d-gaussian-splatting",
            }
        }
        t2_m = {
            ("p:xiang", "p:xiang:v1", start, end, "Method"): {
                **t1_m[("p:xiang", "p:xiang:v1", start, end, "Method")],
                "relation_type": "USES_METHOD",
                "rule_id": "slm-dev-entity-role",
            }
        }
        kept, removed = v4_veto_relations(self.ext, [paper], {}, t1_m, t2_m)
        self.assertEqual(kept, {})
        self.assertEqual(len(removed), 1)
        self.assertIn("output_representation_not_method", removed[0]["filter_reason"])

    def test_parenthetical_non_author_capability_task_veto(self):
        text = (
            "This paper tackles how to transfer knowledge from SAM -- "
            "which reveals impressive zero-shot instance segmentation capacity -- "
            "to learn a compact panoramic semantic segmentation model."
        )
        cands = self.candidates_by_id(text, field="abstract")
        self.assertIn("task:instance-segmentation", cands)
        self.assertIsNone(cands["task:instance-segmentation"].rule_id)
        self.assertEqual(cands["task:instance-segmentation"].reason, "non_author_capability_clause")

    def test_official_freeze_and_r5_bindings_unchanged(self):
        r5 = json.loads((REPO_ROOT / "config/a_r5_evaluation_v1.json").read_text("utf-8"))
        for key in ("freeze", "protocol", "runtime_patch", "h7_manifest", "h8_manifest", "R1"):
            ref = r5["sources"][key]
            raw = (REPO_ROOT / ref["path"]).read_bytes()
            # a_r5_evaluation_v1 records normalized LF hash for freeze/code or exact bytes for outputs; check both cleanly
            lf_sha = hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()
            raw_sha = hashlib.sha256(raw).hexdigest()
            self.assertIn(ref["sha256"], (raw_sha, lf_sha), f"Official locked binding changed for {ref['path']}")
        for item in r5["baseline_code"]:
            raw = (REPO_ROOT / item["path"]).read_bytes().replace(b"\r\n", b"\n")
            self.assertEqual(hashlib.sha256(raw).hexdigest(), item["sha256"], f"Baseline file changed: {item['path']}")

    def test_release_evaluation_tracks_exported_v4_sources(self):
        comp = json.loads((REPO_ROOT / "outputs/trend/v4/audit/v3_vs_v4_comparison.json").read_text("utf-8"))
        manifest = json.loads((REPO_ROOT / "data/processed/mxh_cv_trend_v4/nlp/snapshot_manifest.json").read_text("utf-8"))
        edges_entry = next(f for f in manifest["files"] if f["path"].endswith("/edges.csv"))
        edges_sha = hashlib.sha256((REPO_ROOT / edges_entry["path"]).read_bytes()).hexdigest()
        self.assertEqual(edges_entry["sha256"], edges_sha)
        v4_abs = comp["dev_25_papers"]["v4_abstract_vs_abstract_gold"]
        v3_abs = comp["dev_25_papers"]["v3_abstract_vs_abstract_gold"]
        self.assertEqual((v4_abs["tp"], v4_abs["fp"]), (13, 0))
        self.assertEqual((v3_abs["tp"], v3_abs["fp"]), (11, 0))

    def test_loop_detection_and_dedupe_proposals(self):
        loop = {"entities": [{"text": "SAM", "type": "Method", "entity_id": "", "active": []}] * 60}
        self.assertTrue(is_degeneration_loop(loop))
        self.assertFalse(is_degeneration_loop({"entities": loop["entities"][:59]}))
        deduped = dedupe_proposals(loop)
        self.assertEqual(len(deduped["entities"]), 1)

    def test_flexible_occurrences_case_and_dash_fallback(self):
        text = "We study text–to–image generation using 2d modalities and ViT."
        self.assertEqual([m[0] for m in flexible_occurrences(text, "Text-to-Image")], ["text–to–image"])
        self.assertEqual([m[0] for m in flexible_occurrences(text, " 2D Modalities ")], ["2d modalities"])
        # Word boundaries must prevent partial substring matches
        self.assertEqual(flexible_occurrences(text, "Vi"), [])

    def test_v4_parse_predictions_active_recovery_and_duplicate_merge(self):
        text = (
            "3D reconstruction has attracted wide attention. "
            "We propose a novel Diffusion Model for image generation."
        )
        paper = {
            "paper_id": "cvf:CVPR2026:test_paper",
            "text_version_id": "text:v2:test",
            "normalized_text_sha256": "abc123",
            "normalized_text": text,
        }
        proposals = {
            "entities": [
                # Case mismatch + off-by-one active=[1], unique neighbor [2] has author cue ("We propose") -> recovered
                {"text": "diffusion model", "type": "Method", "entity_id": "method:diffusion-model", "active": [1]},
                # Background sentence [1] has no author cue; off-by-one active=[2] with neighbor [1] must NOT recover
                {"text": "3D reconstruction", "type": "Task", "entity_id": "task:3d-reconstruction", "active": [2]},
                # Duplicate mention with empty active must NOT wipe relation_type of the active copy
                {"text": "Diffusion Model", "type": "Method", "entity_id": "", "active": []},
            ]
        }
        mentions, relations, rejected = v4_parse_predictions(paper, proposals, self.ext)
        self.assertIn(("cvf:CVPR2026:test_paper", "USES_METHOD", "method:diffusion-model"), relations)
        self.assertNotIn(("cvf:CVPR2026:test_paper", "STUDIES_TASK", "task:3d-reconstruction"), relations)
        self.assertFalse(any(r["reason"] == "conflicting_duplicate_abstained" for r in rejected))

        # Off-by-one to a background-only neighbor (no author cue) must be rejected
        bg_paper = dict(paper, normalized_text="Prior work uses Diffusion Model. We propose something else.")
        bg_props = {"entities": [{"text": "Diffusion Model", "type": "Method", "entity_id": "method:diffusion-model", "active": [2]}]}
        _, bg_rel, bg_rej = v4_parse_predictions(bg_paper, bg_props, self.ext)
        self.assertEqual(bg_rel, {})
        self.assertTrue(any(r["reason"] == "unsupported_active_sentence" for r in bg_rej))

        # Genuinely conflicting valid non-empty entity_ids at same span must still abstain
        conflict_props = {
            "entities": [
                {"text": "image generation", "type": "Task", "entity_id": "task:image-generation", "active": [1]},
                {"text": "image generation", "type": "Task", "entity_id": "task:novel-view-synthesis", "active": [1]},
            ]
        }
        c_paper = dict(paper, normalized_text="We study image generation.")
        _, c_rel, c_rej = v4_parse_predictions(c_paper, conflict_props, self.ext)
        self.assertEqual(c_rel, {})
        self.assertTrue(any(r["reason"] == "conflicting_duplicate_abstained" for r in c_rej))

    def test_repaired_sidecar_validation_and_replay(self):
        text = "We introduce Segment Anything for semantic segmentation."
        paper = {
            "paper_id": "cvf:ICCV2023:test_sam",
            "text_version_id": "text:v2:sam",
            "normalized_text_sha256": "deadbeef",
            "normalized_text": text,
        }
        spec = {
            "model_digest": "digest123",
            "schema": {
                "type": "object",
                "required": ["entities"],
                "additionalProperties": False,
                "properties": {
                    "entities": {
                        "type": "array",
                        "maxItems": 60,
                        "items": {
                            "type": "object",
                            "required": ["text", "type", "entity_id", "active"],
                            "additionalProperties": False,
                            "properties": {
                                "text": {"type": "string"},
                                "type": {"type": "string", "enum": ["Task", "Method", "Dataset"]},
                                "entity_id": {"type": "string"},
                                "active": {"type": "array", "items": {"type": "integer"}, "maxItems": 40},
                            },
                        },
                    }
                },
            },
        }
        with tempfile.TemporaryDirectory() as tmp:
            from .slm_shards import entry_name
            repaired_dir = Path(tmp)
            valid_sidecar = {
                "paper_id": paper["paper_id"],
                "text_version_id": paper["text_version_id"],
                "normalized_text_sha256": paper["normalized_text_sha256"],
                "model_digest": "digest123",
                "done_reason": "stop",
                "response": json.dumps({
                    "entities": [{"text": "semantic segmentation", "type": "Task",
                                  "entity_id": "task:semantic-segmentation", "active": [1]}]
                }),
            }
            (repaired_dir / entry_name(paper["paper_id"])).write_text(json.dumps(valid_sidecar), "utf-8")
            loaded = _load_repaired_sidecar(repaired_dir, paper, spec)
            self.assertIsNotNone(loaded)
            _, relations, _ = replay_v4([paper], self.ext, lambda _: loaded, spec["schema"], {})
            self.assertIn((paper["paper_id"], "STUDIES_TASK", "task:semantic-segmentation"), relations)

            # Corrupt/mismatched digest sidecar must be ignored cleanly
            bad_sidecar = dict(valid_sidecar, model_digest="wrong")
            (repaired_dir / entry_name(paper["paper_id"])).write_text(json.dumps(bad_sidecar), "utf-8")
            self.assertIsNone(_load_repaired_sidecar(repaired_dir, paper, spec))

    def test_v4_veto_blocks_outperform_method_baseline(self):
        from .evaluate_dev import predict
        from .v4_experimental import v4_predict_round1
        text = "We introduce GES, significantly outperforming 3D Gaussian Splatting in efficiency."
        paper = {
            "paper_id": "cvf:CVPR2024:test_outperform",
            "text_version_id": "text:v2:outperform",
            "normalized_text_sha256": "abc",
            "normalized_text": text,
        }
        proposals = {"entities": [{"text": "3D Gaussian Splatting", "type": "Method",
                                   "entity_id": "method:3d-gaussian-splatting", "active": [1]}]}
        t2, _, _ = v4_parse_predictions(paper, proposals, self.ext)
        _, relations, log = v4_predict_round1(predict(self.ext, [paper]), t2, [paper], self.ext)
        self.assertEqual(relations, {})
        self.assertTrue(any("comparison_only_mention" in v["filter_reason"] for v in log["vetoed"]))


if __name__ == "__main__":
    unittest.main()
