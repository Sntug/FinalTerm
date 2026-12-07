# Kiểm định chất lượng bản NLP v4 (`mxh_cv_trend_v4`)

## 1. Sửa lỗi đã biết trước khi đóng gói release

1. **Veto cạnh phương pháp suy từ tiêu đề (`b5-method-title`)**:
   - Chặn các trường hợp tiêu đề nhắc tới phương pháp như đối tượng bị tấn công/phòng vệ/watermark/bản quyền/unlearning (`Attacking Diffusion Models...`, `RemedyGS`, `GuardSplat`, `StolenLoRA`, `CGI-DM`, ...) hoặc đối tượng khảo sát/đo lường/benchmark (`From Alexnet to Transformers`, `MMReason`, `nnWNet`, `Towards Understanding Cross-Attention...`).
   - Kiểm tra gắn đầu cụm cục bộ cho giới từ công cụ (`_is_locally_introduced_by_instrument`): chỉ giữ khi giới từ công cụ (`via`, `with`, `using`, `by`, `through`, ...) gắn trực tiếp với mention mà không có giới từ ranh giới (`for`, `against`, `to`, `on`, `in`, ...) xen giữa — chặn ca `"Robust Watermarking with Security Guarantees for Diffusion Models"` trong khi vẫn giữ `"Measuring ... with Affine Optimal Transport"` và `"Robust Image Restoration with Diffusion Models"`.
2. **Khôi phục cạnh `EVALUATED_ON` bị veto nhầm**: Tách luật baseline riêng cho `Dataset` để `traditional`, `vanilla`, `compared to state-of-the-art methods` không làm rơi câu đánh giá chuẩn (`Li`, `Gao`, `Hu`, `Qian`, ...).
3. **Lọc `3D Gaussians` ở vai trò output**: Trong `v4_veto_relations`, chặn `"3D Gaussians"` khi đứng sau `for generating` / `representation of` (sửa 1 FP abstract trên `Xiang_...`).
4. **Sửa FP `GoodSAM` (`task:instance-segmentation`) bằng luật tổng quát**: Tách dấu `--` / `—` trong `_CLAUSE_SPLIT_RE` và chặn mệnh đề quan hệ mô tả năng lực của mô hình khác không có author cue (`non_author_capability_clause`), không hardcode paper ID.

## 2. Đối chiếu cùng phạm vi v3 vs v4

### Trên 25 bài dev đã khóa (`data/gold/adjudicated.csv`, gold chỉ gán nhãn abstract)

| Phiên bản & Phạm vi | TP | FP | FN | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **v3 chính thức (abstract)** | 11 | 0 | 26 | **100,0%** | 29,7% | 0,458 |
| **v4 release (chỉ cạnh abstract)** | **13** | **0** | **24** | **100,0%** | **35,1%** | **0,520** |
| v4 release (abstract + title vs gold abstract-only) | 18 | 1\* | 19 | 94,7% | 48,6% | 0,643 |

\* 1 cạnh ngoài gold abstract (`Patashnik`: `... with Text-to-Image Diffusion Models` → `method:diffusion-model`) có cơ sở từ tiêu đề và nội dung bài (chỉ thiếu trong gold vì gold chỉ chấm abstract).

### Trên toàn bộ 1.750 bài (350 bài × 5 kỳ)

- **v3**: `906` cạnh, `681 / 1.750` bài có chủ đề (`38,9%`), `1.069` bài trống (`CVPR2024`: 138, `CVPR2025`: 143, `CVPR2026`: 116, `ICCV2023`: 153, `ICCV2025`: 131).
- **v4**: `1.693` cạnh, `1.106 / 1.750` bài có chủ đề (`63,2%`), `644` bài trống (`CVPR2024`: 216, `CVPR2025`: 222, `CVPR2026`: 209, `ICCV2023`: 236, `ICCV2025`: 223).
- **Chênh lệch**: giữ chung `899` cạnh, thêm `794` cạnh mới, bỏ `7` cạnh cũ từ v3 (đều là rò baseline/contrastive hoặc cạnh SLM cũ thiếu author cue).
- **Lưu ý R5/RAG**: các số liệu đánh giá R5 và RAG lịch sử trong báo cáo cũ vẫn giữ nhãn phiên bản `v3`.

## 3. Audit mẫu phân tầng 60 cạnh mới (`seed=42`, mỗi kỳ 12 cạnh)

File dữ liệu chi tiết: `outputs/trend/v4/audit/new_edges_sample_60.csv` và `outputs/trend/v4/audit/new_edges_audit_60.csv` (báo cáo JSON: `outputs/trend/v4/audit/v4_quality_report.json`).

| Nhóm cạnh mới | Mẫu ($n$) | TP | FP | Borderline | Strict Precision | Wilson 95% CI | Non-FP Rate |
| --- | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| `b5-method-title` | 30 | 29 | 0 | 1 | **96,7%** | [83,3%, 99,4%] | 100,0% |
| `a4-task-title` | 15 | 15 | 0 | 0 | **100,0%** | [79,6%, 100,0%] | 100,0% |
| `abstract_or_slm` | 15 | 15 | 0 | 0 | **100,0%** | [79,6%, 100,0%] | 100,0% |
| **Tổng cộng** | **60** | **59** | **0** | **1** | **98,3%** | **[91,1%, 99,7%]** | **100,0%** |

- **Xử lý ca `GoodSAM` (`task:instance-segmentation`)**: đã bị loại bằng luật tổng quát `non_author_capability_clause` trên mệnh đề kẹp `-- ... --` mô tả năng lực của SAM.
- **Chốt ca `Lee` (`BORDERLINE`)**: `Lee_Diffusion_Guided_Adaptive_Augmentation_for_Generalization_in_Visual_Reinforcement_Learning` (`method:reinforcement-learning`) được giữ nguyên thay vì hardcode paper ID hoặc cấm chung cụm `in ... Reinforcement Learning` (vốn có thể làm rơi các bài RL thực thụ), và ghi nhận rõ là trường hợp ranh giới môi trường/tác nhân RL trong thực nghiệm.
