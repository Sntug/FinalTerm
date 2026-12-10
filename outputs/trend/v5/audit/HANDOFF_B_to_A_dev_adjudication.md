# B -> A: Assisted Dev Adjudication & Prioritized NLP v5 Fix List

Date: 2026-12-10
Branch: `embed/paper-discovery-v5` (base B commit `0d395fc8`, reconciled against A package `A-to-B-assisted-dev-v1`)
Reference profile: `assisted_adjudicated_dev` (`official_gold=false`, `holdout_opened=false`)

## 1. Provenance & Integrity Summary
- Verified 20/21 files in `handoff_A_for_B_v1/package_manifest.json` against LF SHA-256 (`PLAN_TOPIC_COVERAGE_AB.md` v2.0 matched the plan text delivered directly; all 20 data/manifest files matched byte-for-byte after LF normalization).
- Verified `comparison_summary.json["B_annotations_sha256_lf"]` (`0be0d54e8c7c5de9d290bcf639a0ddcc3750aaf0210c85f58da8500874516ec3`) against `outputs/trend/v5/audit/annotations_B_dev.csv`.
- Verified `0` `paper_id` overlap with `outputs/trend/v5/audit/c0_r2/holdout_ids.csv` and 100/100 locked `dev_ids.csv` / 200/200 `dev_texts.jsonl` match.
- Preserved original `A_source` (`human` for A's 26 individual cases; `model_proposal` for A's 419 batch-adopted rows) and exact `confirmed_by` attribution without forcing `source="human"`.

## 2. Adjudication Outcomes (489 inputs -> 484 records)
- **Merged duplicates (5 pairs):**
  - `AB-dev-079` (B: `task:image-relighting`) + `AB-dev-325` (A: null `"Inverse rendering"`, existing v4 alias `'inverse rendering'`) -> `task:image-relighting` (`confirmed_by=["A", "B"]`).
  - 4 exact case-insensitive same-paper A+B null pairs: P79 `Transferability Measurement`, P83 `3D Semantic Occupancy Prediction`, P92 `Color Matching`, P100 `Model Merging` (`confirmed_by=["A", "B"]`).
- **Accepted total: 448** (`198` known-ID + `250` unmapped nulls: `233` A-only, `11` shared/merged A+B, `6` B-only; `decisions.jsonl` normalizes all `254` empty `final_entity_id` values to JSON `null`).
- **Rejected total: 35** (`1` agreed rejection on P93 Contrastive Learning; `1` P1 opposite decision retracted by B on P34 Transformer; `16` retracted B-only known-ID FPs; `13` Priority 4 negative guards; `2` P3 A negative rejects `SCOUT` and `UKBOB`; `2` retracted B-only duplicate nulls `Geo-Localization` on P93 and `Multi-Step Visual Reasoning` on P98).
- **Deferred uncertain: 1** (`AB-dev-033`, P37 `method:vision-language-model` — per A's assisted review, evidence lies in `"Current methods..."` background clause; kept `uncertain` in `remaining_dev_issues.csv`, excluded from positive tests, and prior P37 `method:clip` decision preserved).
- **A assisted-review ack applied (`confirmed_by=["A", "B"]`, `official_gold=false`):**
  1. `AB-dev-079+AB-dev-325` (P95): accepted merge of A null `"Inverse rendering"` -> `task:image-relighting`.
  2. `AB-dev-015` (P11): accepted `task:image-fusion`.
  3. `AB-dev-069` (P77): accepted `task:object-detection`.
  4. `AB-dev-076` (P86): accepted `task:novel-view-synthesis`.
  5. `AB-dev-033` (P37): held `uncertain` in `remaining_dev_issues.csv` (1 row remaining).

## 3. Prioritized NLP v5 Fix List for A (`config/a_trend_dictionary_v5.json`, `src/nlp/v5_coverage.py`)

### P1 — High-Impact Negative Guards (False-Positive Traps)
1. **Longest-span / specific-entity precedence (stop substring collisions):**
   - Block `method:large-language-model` matching `"LLM"` / `"Large Language Model"` inside `"Multimodal Large Language Models"` / `"Multimodal LLM"` when `method:vision-language-model` applies (dev: P21, P44, P59, P81).
   - Block `task:image-generation` matching `"text-to-image"` inside `"text-to-image retrieval"` or `"Text-To-Image Person Re-Identification"` (dev: P40, P74).
   - Block `task:object-detection` redundant extraction from `"3D Object Detection"` (`task:3d-object-detection` already captures it; dev: P4).
   - Keep agreed dataset variant boundaries strict: never match `"COCO"` inside `"COCO-gender"` (dev: P85 `AB-dev-348`) or `"Cityscapes"` inside `"Foggy Cityscapes"` background examples (dev: P12).
2. **Baseline / comparison / inspiration / evaluation-target context guards:**
   - Reject prior-work / limitation / baseline comparisons (e.g., `"rely on Transformer's attention"`, `"alternative to Transformer"`, `"constrained by... CNNs"`, `"Traditional methods, including CNN-based..."`, `"compared against... RNN and Transformer"`, `"performs on par with leading diffusion-based..."`, `"instead of conventional contrastive learning"`, `"inspired by chain-of-thought prompting"`).
   - Reject audited/benchmarked targets as `USES_METHOD` (e.g., `"benchmark popular leading MLLMs"` on P98, auditing `"VLMs"`/`"CLIP variants"` on P85).
   - Reject motivation/application-domain boilerplate as `STUDIES_TASK` (e.g., `"autonomous driving community"`, `"applications like autonomous driving"`, `"crucial for autonomous vehicles"` on P9, P64, P95).
   - Reject self-generated training-only datasets as `EVALUATED_ON` unless explicitly evaluated as a benchmark (dev: P81 `SCOUT`, P82 `UKBOB`).

### P2 — Missed Aliases for Existing v4 Dictionary Entities (Observed in Dev & `findings_iccv.csv`)
- `dataset:nyu-depth-v2`: add `"NYUD-v2"` (P6).
- `task:visual-localization`: add `"geo-localization"`, `"geolocalization"` (P93; aligns `AB-dev-317` + `AB-dev-078`).
- `method:diffusion-model`: add `"diffusion-based"` / `"diffusion-based model"` (P33, P45, P66 ICCV).
- `method:reinforcement-learning`: add `"RLVR"` (case-sensitive, P58).
- `method:chain-of-thought`: add `"reasoning chain"`, `"reasoning chains"` (P59).
- `method:attention-mechanism`: add `"slot attention"`, `"audio attention"`, `"attention sharing"` (P53, P66, P73).
- `method:graph-neural-network`: add `"Graph Transformer"` / `"Edge-Augmented Graph Transformer"` (P64).
- `method:convolutional-neural-network`: add `"purely convolutional"` / `"convolutional architecture"` (P83).

### P3 — Recurring / Standard New Candidate Entities for v5 Dictionary (`dictionary_action="propose_v5_entity"`, 79 dev mentions; separate from 171 paper-specific backlog nulls)
- **Top Task clusters to evaluate for v5:** `3D Occupancy Prediction` (grouped with `3D Semantic Occupancy Prediction`, `3D Occupancy Perception`, `Monocular semantic scene completion` across P9, P60, P83, P89), `Image-Text Retrieval` / `Image-Text Matching` (P62, P93), `Image-to-Image Translation` (P26, P71), `Temporal Action Detection` (P3), `Reasoning Segmentation` (P59), `Model Merging` (P100), `Transferability Measurement` (P79), `Open-set object detection` / `Incremental object detection` (P77).
- **Top Method additions:** `Autoregressive model` / `Visual Auto-Regressive Modeling (VAR)` (P24, P86), `Hypernetwork` (P92), `Kolmogorov-Arnold Networks` (P92), `Wavelet Transform` (P70), `Fourier transform` (P100), `Energy-Based Model` (P17), `Expectation Maximization` (P6), `Sharpness-aware Minimization` (P31).
- **Top Named Dataset additions:** `Cityscapes-DVPS`, `SemKITTI-DVPS`, `Occ-ScanNet`, `DeepFashion`, `COCO-gender`, `EPIC-Sounds`, `PASCAL-Context`, `HICO-DET`, `Ego-Exo4D`, `NUS-WIDE`, `LaSOT`, `BRATS`, `BTCV`, `CUHK-PEDES`, `ICFG-PEDES`, `RSTPReid`, `CholecT45`, `VidHOI`, `CAD120`, `ReasonSeg`, `SurroundOcc`, `Building3D`, `KITTI360Pose`, `Gen1`.
- **Keep in backlog null (`171` rows, do NOT promote to global trend entities):** paper-specific framework acronyms (`DualAD`, `GART`, `FlashAvatar`, `DiffPose`, `COTR`, `VerbDiff`, `DPSeg`, `UETrack`, `HBridge`, `AniMimic`, `PhyCritic`, `DLWM`, `VL-Match`, `3DMOTFormer`, `DeepDPS`, `WaveIPT`, `ACoLP`, `ALOcc`, `GT-Loc`, `Diorama`, `Hipandas`, `STEP-DETR`, `FREE-Merging`) and unnamed single-paper datasets.

## 4. Deliverable Checksums (CRLF->LF SHA-256)
- `outputs/trend/v5/audit/adjudicated_dev.csv`: `d6ff588118cee07b62d1fce3c3bb0f2e7ebf89dafd71c45d6991ca5d405f9522`
- `outputs/trend/v5/audit/decisions.jsonl`: `a55dc86b97008c9d999e722d42886b83136518328cb392fb5f9de9d01aca7359`
- `outputs/trend/v5/audit/remaining_dev_issues.csv`: `a367d5d3762754fda2a820aa6df4b538bd3d2c4ed09421547fdbaf937e173555`
- `outputs/trend/v5/audit/findings_iccv.csv` (already pushed in `0d395fc8`): `df8468a90eafb57fe810366f00343fa16d6725a0312af981a82b6a1124057e97`
