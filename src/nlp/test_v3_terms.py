"""V3 mention decisions and the distinction between dictionary support and an H7 edge."""
import unittest

from src.nlp.rules import Extractor


def item(id_, aliases):
    return dict(id=id_, name=aliases[0], aliases=aliases)


class V3TermsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.matcher = Extractor(dict(version="v3", datasets=[item("dataset:imagenet", ["ImageNet"])],
            tasks=[item("task:inpainting", ["inpainting", "video inpainting"]),
                   item("task:optical-flow-estimation", ["optical flow", "optical flow estimation"])],
            methods=[item("method:" + key, aliases) for key, aliases in {
                "segment-anything-model": ["SAM", "Segment Anything Model"],
                "direct-preference-optimization": ["DPO"],
                "adversarial-training": ["adversarial training"],
                "adapter": ["adapter", "adapters"], "flux": ["FLUX", "FLUX.1-dev"],
                "dino": ["DINO", "DINOv2", "DINOv3"], "network-pruning": ["pruning"],
                "model-quantization": ["quantization", "Quantization-Aware Training"]}.items()]), model="blank")

    def check_meaning(self, text, expected):
        mentions = list(self.matcher.mentions(text))
        self.assertEqual(len(mentions), 1, text)
        mention, entity = mentions[0]
        self.assertEqual(text[mention.start_char:mention.end_char], mention.text)
        self.assertEqual(self.matcher.meaning_error(mention, entity) is None, expected, text)

    def test_imagenet_resolution_and_version(self):
        for suffix in ("256×256", "512x512"):
            text = f"We evaluate our model on ImageNet {suffix}."
            candidates = list(self.matcher.candidates(text, "abstract"))
            self.assertEqual([(c.entity_id, c.rule_id) for c in candidates],
                             [("dataset:imagenet", "a4-dataset-evaluate")])
        for suffix in (" 512", " 512x512v2", "-C", " v7"):
            self.check_meaning("We evaluate on ImageNet" + suffix + ".", False)

    def test_acronym_scope(self):
        self.check_meaning("We employ SAM. We train using sharpness-aware minimization.", False)
        self.check_meaning("We employ SAM for segmentation with a segment-anything backbone.", True)
        self.check_meaning("We use Segment Anything Model. We also use sharpness-aware training.", True)
        hits = list(self.matcher.candidates("SAM for segmentation", "title",
                    paper_context="SAM for segmentation. We employ sharpness-aware minimization."))
        self.assertEqual(hits[0].reason, "sharpness_aware_in_document")
        self.check_meaning("We use DPO. We call our algorithm diverse parameters optimization.", False)
        self.check_meaning("We use DPO to align the model with human preferences.", True)

    def test_visual_model_families(self):
        for text, valid in [
            ("We extract features using the DINO backbone.", True), ("We use DINO for object detection.", False),
            ("We use DINO.", False), ("We use DINOv3.", True),
            ("We use FLUX to generate images with our diffusion pipeline.", True),
            ("We propose Flux, an augmentation tool for training a diffusion model.", False),
            ("We use FLUX.1-dev.", True)]:
            with self.subTest(text=text):
                self.check_meaning(text, valid)

    def test_short_method_names(self):
        for text, valid in [
            ("We insert adapters into a frozen visual encoder.", True),
            ("We use an adapter to map coordinates.", False),
            ("We design an adapter during pre-training.", False),
            ("We use pruning to reduce the network weights.", True),
            ("We use token pruning to reduce the network input.", False),
            ("We use quantization to compress model weights.", True),
            ("We train a vector quantization codebook for our model.", False)]:
            with self.subTest(text=text):
                self.check_meaning(text, valid)

    def test_task_or_input(self):
        for text, valid in [
            ("We predict optical flow from events.", True),
            ("We use optical flow as a motion cue.", False),
            ("We guide the video generation process via optical flow.", False),
            ("We propose a new video inpainting technique.", True),
            ("We use a video inpainting model for layer decomposition.", False)]:
            with self.subTest(text=text):
                self.check_meaning(text, valid)


    def test_explicit_v3_claims_reach_pipeline(self):
        for text, rule in [
            ("We insert lightweight adapters into a pretrained visual encoder.", "v3-method-adapter-insertion"),
            ("We predict optical flow from two images.", "v3-task-flow-estimation"),
            ("We use optical flow as a motion cue.", None),
            ("We will insert adapters into a frozen encoder.", None)]:
            with self.subTest(text=text):
                hits = list(self.matcher.candidates(text, "abstract"))
                self.assertEqual([c.rule_id for c in hits], [rule])

    def test_round2_explicit_other_senses(self):
        for text, valid in [
            ("We propose SAM, a novel Sparse Alignment and memory bank.", False),
            ("Our Scene-Aware Feature Matching model is named SAM.", False),
            ("We use SAM to aggregate features.", False),
            ("We evaluate on the ImageNet VID dataset.", False),
            ("We use pruning to reduce image tokens in our model.", False),
            ("We examine pruning of visual tokens inside our early-layer model.", False),
            ("We propose a layer pruning technique to improve memory efficiency.", True),
            ("Our VQ-VAE action tokenizer uses specialized quantization.", False),
            ("The quantization process in autoregressive models encodes discrete tokens.", False),
            ("Quantization compresses networks to lower bits.", True),
            ("We propose adaptive importance-guided quantization for efficient inference.", True)]:
            with self.subTest(text=text):
                self.check_meaning(text, valid)


    def test_h7_extraction_uses_context_before_publishing_edges(self):
        from quality.checks.test_a4_nlp import fixture
        from src.nlp.pipeline import extract
        for text, accepted in [
            ("We use SAM with our segment-anything backbone.", True),
            ("We propose SAM, a novel Sparse Alignment algorithm.", False),
            ("We use quantization to compress model weights.", True),
            ("We use quantization in our VQ-VAE discrete token model.", False),
            ("We use layer pruning to compress the network.", True),
            ("We use token pruning to reduce the network input.", False),
            ("We evaluate our model on ImageNet VID.", False),
            ("We evaluate our model on ImageNet 256×256.", True)]:
            with self.subTest(text=text):
                data, _ = extract(fixture(title="Synthetic context check", abstract=text),
                                  self.matcher, "mxh_cv_trend")
                self.assertEqual(bool(data["edges.csv"]), accepted)

    def test_qat_title_and_unknown_sam_name(self):
        title = "Quantization-Aware Training for Efficient Inference"
        hits = list(self.matcher.candidates(title, "title"))
        self.assertEqual([(c.entity_id, c.rule_id) for c in hits],
                         [("method:model-quantization", "b5-method-title")])
        self.check_meaning("We propose SAM, a Spatial Aggregation Module.", False)
        self.check_meaning("We use SAM with our segment-anything backbone.", True)

    def test_sam_segment_verbs_and_parenthesized_definition(self):
        for text, valid in [
            ("We use SAM to segment objects.", True),
            ("SAM segments objects in our images.", True),
            ("We employ SAM for segmenting images.", True),
            ("Our Spatial Aggregation Module (SAM) performs segmentation.", False),
            ("We use a Segment Anything Model (SAM) to segment objects.", True)]:
            with self.subTest(text=text):
                mentions = list(self.matcher.mentions(text))
                self.assertTrue(mentions)
                for mention, entity in mentions:
                    self.assertEqual(self.matcher.meaning_error(mention, entity) is None, valid)
        from quality.checks.test_a4_nlp import fixture
        from src.nlp.pipeline import extract
        for text, accepted in [
            ("We use SAM to segment images.", True),
            ("We use a Spatial Aggregation Module (SAM) for segmentation.", False)]:
            with self.subTest(pipeline=text):
                data, _ = extract(fixture(title="Synthetic sense check", abstract=text),
                                  self.matcher, "mxh_cv_trend")
                self.assertEqual(bool(data["edges.csv"]), accepted)

    def test_adversarial_training_requires_input_robustness(self):
        for text, valid in [
            ("We use adversarial training with adversarially perturbed inputs.", True),
            ("We use adversarial training to improve adversarial robustness.", True),
            ("We use adversarial training with adversarial examples.", True),
            ("We use adversarial training for matching source and target distributions.", False),
            ("We use adversarial training to improve generated image quality.", False),
            ("We use adversarial training to optimize pruning and fairness metrics.", False)]:
            with self.subTest(text=text):
                mentions = [(m, e) for m, e in self.matcher.mentions(text)
                            if e["id"] == "method:adversarial-training"]
                self.assertEqual(len(mentions), 1)
                mention, entity = mentions[0]
                self.assertEqual(self.matcher.meaning_error(mention, entity) is None, valid)
        from quality.checks.test_a4_nlp import fixture
        from src.nlp.pipeline import extract
        for text, accepted in [
            ("We use adversarial training with adversarial examples.", True),
            ("We use adversarial training for matching source and target distributions.", False)]:
            with self.subTest(pipeline=text):
                data, _ = extract(fixture(title="Synthetic training check", abstract=text),
                                  self.matcher, "mxh_cv_trend")
                self.assertEqual(bool(data["edges.csv"]), accepted)
