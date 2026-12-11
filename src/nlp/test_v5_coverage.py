"""V5 regression checks: context roles, specific spans and isolated development scope."""
import copy,json,unittest
from pathlib import Path
from src.collect.common import REPO_ROOT
try:
 from .v5_coverage import V5Extractor,extract_relations,canonical_entity_id,predict_paper
except ImportError:
 V5Extractor=extract_relations=canonical_entity_id=predict_paper=None

class V5CoverageTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.dictionary=json.loads((REPO_ROOT/'config/a_trend_dictionary_v5.json').read_text(encoding='utf-8'))
  cls.engine=V5Extractor(cls.dictionary,'blank') if V5Extractor else None
 def setUp(self):self.assertIsNotNone(self.engine,'v5 extractor is not implemented')
 def ids(self,text,field='abstract'):
  return {r['entity_id'] for r in extract_relations(self.engine,text,field)}
 def test_vlm_is_specific_without_deleting_separate_llm_mention(self):
  self.assertNotIn('method:large-language-model',self.ids('We use Multimodal Large Language Models for segmentation.'))
  both=self.ids('We use Multimodal Large Language Models and a separate Large Language Model.')
  self.assertTrue({'method:vision-language-model','method:large-language-model'}<=both)
 def test_specific_task_prevents_substring_generation_and_2d_detection(self):
  self.assertNotIn('task:image-generation',self.ids('We address text-to-image retrieval.'))
  self.assertNotIn('task:image-generation',self.ids('Text-To-Image Person Re-Identification','title'))
  got=self.ids('We address 3D Object Detection.')
  self.assertIn('task:3d-object-detection',got);self.assertNotIn('task:object-detection',got)
 def test_current_design_method_cue_and_comparison_are_distinct(self):
  self.assertIn('method:diffusion-model',self.ids('We introduce a diffusion-based framework for image restoration.'))
  self.assertNotIn('method:diffusion-model',self.ids('Our model performs on par with leading diffusion-based models.'))
 def test_baseline_is_local_not_a_whole_paper_veto(self):
  got=self.ids('Previous methods use Diffusion Models; our approach uses a Transformer.')
  self.assertNotIn('method:diffusion-model',got);self.assertIn('method:transformer',got)
 def test_inspiration_does_not_become_method_use(self):
  self.assertNotIn('method:chain-of-thought',self.ids('Inspired by chain-of-thought prompting, we propose a new decoder.'))
  self.assertIn('method:chain-of-thought',self.ids('Inspired by prior work, we use chain-of-thought prompting to train our model.'))
 def test_benchmarked_method_is_not_used_but_instrument_is(self):
  self.assertNotIn('method:vision-language-model',self.ids('We benchmark popular leading MLLMs on reasoning tasks.'))
  self.assertIn('method:vision-language-model',self.ids('We use MLLMs to benchmark segmentation.'))
 def test_background_current_methods_stays_background(self):
  got=self.ids('Current methods utilize text embeddings from pre-trained vision-language models like CLIP.')
  self.assertNotIn('method:vision-language-model',got);self.assertNotIn('method:clip',got)
 def test_training_dataset_and_evaluation_dataset_are_separated(self):
  got=self.ids('We train on COCO and evaluate our method on NYUD-v2.')
  self.assertNotIn('dataset:coco',got);self.assertIn('dataset:nyu-depth-v2',got)
 def test_training_only_and_dataset_introduction_are_not_evaluation(self):
  self.assertNotIn('dataset:deepfashion',self.ids('We introduce DeepFashion for training our generator.'))
 def test_experiment_list_without_model_pronoun_is_current_evaluation(self):
  self.assertIn('dataset:hico-det',self.ids('Extensive experiments on HICO-DET demonstrate strong performance.'))
 def test_foggy_cityscapes_and_coco_gender_are_not_generic_families(self):
  got=self.ids('We evaluate our method on Foggy Cityscapes and COCO-gender.')
  self.assertNotIn('dataset:cityscapes',got);self.assertNotIn('dataset:coco',got)
 def test_rlvr_case_and_reward_context_are_required(self):
  self.assertIn('method:reinforcement-learning',self.ids('We employ RLVR with verifiable rewards for training.'))
  self.assertNotIn('method:reinforcement-learning',self.ids('We use rlvr for reward training.'))
  self.assertNotIn('method:reinforcement-learning',self.ids('We use RLVR for file naming.'))
 def test_negation_and_hypothetical_are_not_overridden_by_design_cues(self):
  self.assertNotIn('method:diffusion-model',self.ids('We do not use a Diffusion Model.'))
  self.assertNotIn('method:diffusion-model',self.ids('We might introduce a Diffusion Model in future work.'))
 def test_canonical_dataset_policy_preserves_distinct_benchmarks(self):
  self.assertEqual(canonical_entity_id('dataset:imagenet-1k','classification'),'dataset:imagenet')
  self.assertEqual(canonical_entity_id('dataset:coco-2017','object detection'),'dataset:coco')
  for eid in ['dataset:imagenet-21k','dataset:imagenet-c','dataset:coco-gender','dataset:coco-stuff','dataset:kitti-360']:
   self.assertEqual(canonical_entity_id(eid,'object detection'),eid)
 def test_dictionary_input_is_not_mutated_for_v4_compatibility(self):
  before=copy.deepcopy(self.dictionary);V5Extractor(self.dictionary,'blank');self.assertEqual(self.dictionary,before)
 def predict_cached(self,text,surface,label,eid,active):
  from hashlib import sha256
  record=dict(paper_id='cvf:CVPR2025:unit',normalized_text=text,text_version_id='text:unit',normalized_text_sha256=sha256(text.encode()).hexdigest(),field_name='abstract')
  return predict_paper(self.engine,None,record,{'entities':[dict(text=surface,type=label,entity_id=eid,active=active)]})[0]
 def test_cached_unknown_id_can_only_map_through_dictionary_alias(self):
  out=self.predict_cached('Temporal action detection aims to localize actions in videos.','Temporal action detection','Task','',[1])
  self.assertIn('task:temporal-action-detection',{r['entity_id'] for r in out})
 def test_cached_active_role_cannot_override_background_or_specific_span(self):
  out=self.predict_cached('Current methods use vision-language models.','vision-language models','Method','method:vision-language-model',[1]);self.assertNotIn('method:vision-language-model',{r['entity_id'] for r in out})
  out=self.predict_cached('We use Multimodal Large Language Models.','Large Language Models','Method','method:large-language-model',[1]);self.assertNotIn('method:large-language-model',{r['entity_id'] for r in out})
 def test_cached_method_support_requires_current_local_narrative(self):
  text='We introduce a novel pipeline. The architecture relies on Diffusion Models.'
  out=self.predict_cached(text,'Diffusion Models','Method','method:diffusion-model',[2]);self.assertIn('method:diffusion-model',{r['entity_id'] for r in out})
 def test_no_label_is_invented_outside_dictionary(self):
  self.assertFalse(self.ids('We introduce UETrack and an unnamed private benchmark.'))
 def test_authored_claim_is_not_vetoed_by_unrelated_limitation_or_future_target(self):
  self.assertIn('method:knowledge-distillation',self.ids('Given the limitation of not generating frames, we utilize Knowledge Distillation.'))
  self.assertIn('method:transformer',self.ids('We propose a Transformer architecture to predict future gaze.'))
  self.assertNotIn('method:transformer',self.ids('We might propose a Transformer in future work.'))
 def test_benchmark_lists_and_scores_are_evaluation_not_training(self):
  for text,eid in [('Extensive experiments in SurroundOcc benchmarks demonstrate performance gains.','dataset:surroundocc'),
    ('Our method achieves 69.2% AUC on LaSOT.','dataset:lasot'),
    ('On MS-COCO benchmarks, our model outperforms previous methods.','dataset:coco'),
    ('We train on COCO, achieving state-of-the-art results on BRATS.','dataset:brats')]:
   self.assertIn(eid,self.ids(text))
  self.assertNotIn('dataset:coco',self.ids('We train on COCO, achieving state-of-the-art results on BRATS.'))
  self.assertNotIn('dataset:lasot',self.ids('Previous methods achieve 69.2% AUC on LaSOT.'))
 def test_title_training_word_does_not_veto_downstream_task(self):
  self.assertIn('task:person-re-identification',self.ids('Unified Pre-Training for Person Re-Identification','title'))
 def test_standard_surface_aliases_preserve_specific_model_and_task(self):
  self.assertIn('method:self-supervised-learning',self.ids('We propose a self-supervised embedding.'))
  got=self.ids('Multimodal LLM Agents for Domain Adaptive Segmentation','title')
  self.assertIn('method:vision-language-model',got);self.assertNotIn('method:large-language-model',got)
  self.assertIn('task:domain-adaptation',got)
 def test_current_result_tasks_and_current_framework_method_narrative(self):
  self.assertIn('task:open-set-object-detection',self.ids('In our experiments, our method is evaluated on open-set object detection.'))
  text='We propose a new model called DemoNet. DemoNet utilizes 3D Gaussians for rendering.'
  self.assertIn('method:3d-gaussian-splatting',self.ids(text))
  self.assertNotIn('method:3d-gaussian-splatting',self.ids('We propose DemoNet. Previous methods utilize 3D Gaussians.'))
 def test_early_positive_rules_preserve_modality_and_questions(self):
  for text,eid in [('We will use a Transformer in future work.','method:transformer'),
    ('We may evaluate our model on image classification.','task:image-classification'),
    ('We propose a model. It might benefit from Diffusion Models in future work.','method:diffusion-model')]:
   self.assertNotIn(eid,self.ids(text))
  self.assertNotIn('task:image-classification',self.ids('Can Image Classification Work?','title'))
 def test_dataset_rescue_cannot_override_other_authors(self):
  for text in ['Their experiments evaluate on COCO.','We discuss prior work. They evaluate their model on COCO.']:
   self.assertNotIn('dataset:coco',self.ids(text))

if __name__=='__main__':unittest.main()
