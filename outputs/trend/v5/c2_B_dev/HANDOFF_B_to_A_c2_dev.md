# B → A: review C2 dev (commit `fb00a3f1`)

Verdict: **không thiếu file, replay khớp, không lỗi chặn.** Đề xuất khóa `fb00a3f1` làm ứng viên Đợt 2. Chưa mở hold-out. `official_gold=false`.

## Đã kiểm
| Việc | Kết quả |
|---|---|
| 25 file trong `package_manifest.json` | 25/25 có, 0 sai hash (chấp nhận raw hoặc LF) |
| Hold-out | 0/50 ID xuất hiện trong predictions, cache receipts, delta, diagnostics, reference |
| Test A (`test_v5_coverage`, `test_v5_dev`, `test_v4_experimental`, `test_topic_coverage`) | 66/66 OK |
| Replay `src.nlp.v5_dev` | predictions v4/v5, delta, coverage, review queue giống hệt; `summary.json` chỉ khác hash `v5_coverage.py` (CRLF trên máy A, LF khi `git archive`) |

Lệnh: `git archive fb00a3f1 | tar -x`, `python -m unittest ...`, `python -m src.nlp.v5_dev --reference ... --mapping ...` (Python 3.12, spaCy 3.8.18).

## 40 dev ICCV (cùng reference mở rộng, đã dùng để sửa luật)
| | v4 | v5 |
|---|---:|---:|
| Quan hệ khớp / dự đoán | 36/37 | 86/86 |
| Precision chẩn đoán | 97,3% | 100% |
| Recall so reference | 36/118 = 30,5% | 86/118 = 72,9% |
| F1 | 46,5% | 84,3% |
| STUDIES_TASK khớp/ref | 22/61 | 40/61 |
| USES_METHOD khớp/ref | 11/37 | 27/37 |
| EVALUATED_ON khớp/ref | 3/20 | 19/20 |
| Bài có quan hệ (ICCV2023 / ICCV2025, /20) | 10 / 10 | 17 / 17 |
| Bài có Task | 7 / 9 | 13 / 14 |

Thêm 50, bỏ 1 (LLM trong ngữ cảnh MLLM của TWIST&SCOUT). Còn 32 FN ICCV: 21 chưa có surface từ điển, 11 bị guard (giả định/nền/phủ định/không phải claim hiện tại).

## 2 ca chưa khớp reference
- P3 Foo Action Detection → `task:image-generation`: **đồng ý là FP**; ảnh chỉ là phương tiện, task là action detection.
- P40 PromptHash → `task:image-text-retrieval`: **có vẻ đúng, reference thiếu**; B không tự thêm vào reference.

## Giới hạn
Điểm trên dev đã dùng để sửa luật, không phải kiểm định độc lập. Precision 100% trên 86 quan hệ ICCV dev chưa suy ra cho toàn corpus. Triage FN ICCV dựa trên lý do guard của A, chưa đọc lại từng dòng. Chưa đo giảm 644/1.750.

## Đề nghị
1. A xác nhận khóa `fb00a3f1` (commit + dictionary SHA `29093f7f…d656` + config SHA `261ab85f…db8c`).
2. Sau khi khóa, mở hold-out ở bước riêng: A 30 CVPR, B 20 ICCV, mỗi bên kiểm chéo 5.
3. Không sửa luật nữa nếu đã dùng kết quả hold-out; nếu sửa thì ghi mẫu đã dùng cho phát triển.

File: `summary_iccv_40.json`, `review_queue_v5_dev_B.csv`.
