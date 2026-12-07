# Báo cáo thử nghiệm NLP v4 (`outputs/trend/v4_experimental`)

> **Trạng thái:** `experimental` — **KHÔNG thay thế snapshot chính thức**.
> Snapshot chính thức (`snapshot:v2:7a1832626cf66eae52dfeeefc71efa108317366a6f46fe6bd2fb487b6803926f`), `config/a_h7_freeze_v1.json`, `config/a_h7_runtime_patch_v1.json`, `config/a_r5_evaluation_v1.json`, `src/nlp/rules.py` và các manifest `H7`/`H8` trên `main` được giữ nguyên hoàn toàn.

## 1. Cách ly cấu hình và đầu ra v4

- Cấu hình thử nghiệm: `config/a_h7_v4_experimental.json` (`replaces_official_snapshot: false`).
- Từ điển v4: `config/a_trend_dictionary_v4.json` (155 thực thể: 61 Task, 56 Method, 38 Dataset).
- Module tách biệt: `src/nlp/v4_experimental.py` (kế thừa `Extractor` từ `src/nlp/rules.py`, không sửa code freeze).
- Thư mục đầu ra riêng: `outputs/trend/v4_experimental/` (tái sử dụng offline 100% bundle SLM đã khóa `outputs/trend/h7_for_B_2026-12-01.zip`, 0 lần gọi SLM mới).

## 2. Sửa luật tách mệnh đề, phủ định, baseline và author cue

Khắc phục các lỗi rò cạnh trong bản nháp đầu:
1. **Giữ từ khóa đối chiếu trong đúng mệnh đề sau nó (`_local_clause`)**: chỉ thêm `match.start()` cho các từ khóa `unlike`, `instead of`, `rather than`, `compared with/to`, `similar to`, `in contrast to`, `as opposed to`, `whereas`, `while`, `although`, `however`, `but`, và chỉ tách dấu phẩy khi phía sau là đầu mệnh đề mới (`we`, `our`, `the proposed`, `this paper/work/study`, hoặc từ khóa đối chiếu) để không tách nhầm cấu trúc liệt kê/đồng vị (`"Previous methods, including NeRF, ..."`).
2. **Mở rộng kiểm tra phủ định toàn mệnh đề trước và sau mention**:
   - Bỏ giới hạn cửa sổ 50 ký tự (`clause_prefix` đầy đủ thay vì `[-50:]`) và bổ sung `nor`, `avoid`, `eliminate`, `free of`, `instead of`, `rather than`.
   - Bổ sung hậu tố phủ định (`clause_suffix`): `-free`, `-less`, `is/are/can/... not/never/no longer/eliminated/removed/avoided/replaced`.
   - Bảo toàn cụm khẳng định theo sau bởi giới từ phủ định (`"3D reconstruction without camera poses"` vẫn giữ `3D reconstruction`).
3. **Veto trên tiêu đề (`field == "title"`)**: áp dụng cả kiểm tra phủ định (`NeRF-Free`, `Without Diffusion Model`) và `beyond`/`survey`/`review` trước khi gán `b5-method-title` / `a4-task-title`.
4. **Giữ strict SLM author cue** (`\b(?:we|our|proposed)\b|\bthis\s+(?:paper|work|study)\b`), bỏ các cue bị động như `applied`/`based on` gây dương tính giả ở câu nền (`Li_RemedyGS`).
5. **Bộ test âm & bất biến (`src/nlp/test_v4_experimental.py`)**: 6 nhóm test kiểm tra rò baseline/contrastive, phủ định xa/đồng vị/hậu tố, tiêu đề phủ định/`Beyond`, câu bị động nền SLM, bảo toàn câu khẳng định và toàn vẹn SHA256 freeze/R5.

## 3. Đo lại chất lượng v4 trên tập dev (25 bài) — gồm cả phần tiêu đề

> **Lưu ý quan trọng:** `data/gold/adjudicated.csv` chỉ gán nhãn phần **abstract** (37 quan hệ RE, 249 mention NER). Vì vậy, điểm dev abstract dưới đây **không phải** độ chính xác toàn graph (chưa có audit/gold chính thức cho các cạnh từ tiêu đề và toàn bộ 1.750 bài).

| Cấu hình | Phạm vi đối chiếu | TP | FP | FN | Precision | Recall | F1 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `T1_v4` (luật từ điển) | 25 abstract dev vs `adjudicated.csv` | 3 | 0 | 34 | 100,0% | 8,1% | 0,150 |
| `T1_v4 + T2_prec` (SLM strict cue) | 25 abstract dev vs `adjudicated.csv` | 14 | 0 | 23 | 100,0% | 37,8% | 0,549 |
| `T1_v4 + T2_prec + Title` | 25 bài dev vs **abstract-only** gold | 18 | 3* | 19 | 85,7% | 48,6% | 0,621 |
| `T1_v4 + T2_prec` (NER) | 25 abstract dev vs `adjudicated.csv` | 153 | 46 | 96 | 76,9% | 61,4% | 0,683 |

\* Chi tiết **16 cạnh sinh từ tiêu đề** trên 25 bài dev được ghi trong `outputs/trend/v4_experimental/dev_title_edges.csv` (`13` cạnh trùng gold abstract; `7` cạnh mới chưa có ở nhánh abstract). Ba cạnh chưa có trong `adjudicated.csv` gồm:
- `Patashnik` (`... with Text-to-Image Diffusion Models` → `USES_METHOD method:diffusion-model`): có cơ sở dùng Diffusion Models trong bài.
- `Bouniot` (`From Alexnet to Transformers: Measuring...` → `USES_METHOD method:transformer`): đối tượng được đo/khảo sát, không phải phương pháp đề xuất.
- `Li_RemedyGS` (`Defend 3D Gaussian Splatting Against...` → `USES_METHOD method:3d-gaussian-splatting`): đối tượng bị tấn công/được bảo vệ, **không** phải phương pháp phòng thủ (`FP` thật nếu không tách mục tiêu bị bảo vệ khỏi phương pháp đề xuất).

Điều này cho thấy trước khi xem xét nâng cấp snapshot chính thức, **bắt buộc phải chạy audit mẫu cạnh toàn graph (bao gồm cạnh `b5-method-title` / `a4-task-title`)** thay vì ngoại suy từ độ chính xác abstract.

## 4. Kết quả xuất thử nghiệm toàn tập 1.750 bài & phân nhóm 634 bài trống

Sau khi siết lại luật mệnh đề/phủ định/cue so với bản nháp 1.154 bài ban đầu (loại bỏ 38 bài / 163 cạnh rò từ bản nháp):
- **Tổng bài:** `1.750` (`350` bài × 5 kỳ)
- **Số bài có ít nhất 1 cạnh:** `1.116 / 1.750` (`63,8%`), tổng `1.682` cạnh, `140` chủ đề (`ICCV2023`: 235, `CVPR2024`: 217, `CVPR2025`: 221, `ICCV2025`: 229, `CVPR2026`: 214)
- **Số bài chưa có chủ đề:** `634 / 1.750` (`36,2%`)

### Quy tắc phân nhóm xác định cho 634 bài trống

Mỗi bài chưa có cạnh trong `outputs/trend/v4_experimental/nlp/edges.csv` được phân vào **đúng 1 nhóm** theo thứ tự ưu tiên tuyệt đối trên tập ứng viên `V4Extractor.candidates` (trên cả `title` + `abstract`):

1. **`G1_no_dictionary_mention` — `244` bài**: Có đúng `0` candidate khớp từ điển `v4` ở cả `title` và `abstract` (nhiều bài có thực thể mới ngoài từ điển nằm trong `needs_review.csv`).
2. **`G2_explicit_veto_only` — `94` bài**: Có `>= 1` candidate khớp từ điển, nhưng **100%** bị chặn bởi veto ngữ cảnh/ngữ nghĩa tường minh (`prior_work_or_baseline` 45, `training_or_mixed_roles` 9, `application_example` 8, `ambiguous_alias_case` 5, `hypothetical_or_question` 5, `negated_or_mixed_claim` 3, `unmapped_dataset_version_or_subset` 3, và các kiểm tra ý nghĩa v3/v4) và không có candidate nào bị rớt chỉ vì thiếu cue.
3. **`G3_missing_author_or_eval_cue` — `296` bài**: Có `>= 1` candidate khớp từ điển bị chặn chỉ vì thiếu cue tác giả/đánh giá hiện hành (`no_current_method_claim` 208, `no_current_task_claim` 86, `no_current_evaluation_claim` 2), và nhánh SLM với strict author cue không khôi phục cạnh nào.

Kiểm tổng: `244 + 94 + 296 = 634` bài (khớp 100% danh sách từng `paper_id` trong `outputs/trend/v4_experimental/unmatched_papers.csv` và thống kê theo kỳ trong `outputs/trend/v4_experimental/unmatched_summary.json`).
