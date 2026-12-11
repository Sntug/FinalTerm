# C3 A — 30 CVPR hold-out, quy trình rút gọn

Ngày 11/12/2026. Người dùng đã chốt **`fb00a3f15956f52e50769efe34f25a8213ffe73f`**, cho A mở/chấm riêng 30 CVPR; B tự làm 20 ICCV, chỉ trao đổi ca quan trọng. Receipt khóa: `outputs/trend/v5/audit/c2_lock_fb00a3f1_practical.json`. Thuật toán, từ điển, cấu hình và model/prompt của C2 giữ nguyên. Phần dev tại [C2_NLP_V5_DEV.md](C2_NLP_V5_DEV.md) là hồ sơ trước khi mở hold-out, không sửa số liệu lịch sử.

## Phạm vi và nguồn nhãn

Đúng 30 ID từ mẫu C0 đã khóa: CVPR2024/2025/2026, 10 bài/kỳ, mỗi tầng v4 có/chưa có chủ đề 5 bài. Đã đọc title + abstract của 30/30 bài (60 trường), không mở nội dung/nhãn hold-out ICCV. Bộ xuất chỉ giải mã bản ghi được chọn sau khi lọc top-level Paper ID; hash bảng được kiểm từ cùng byte stream. V4 status không xuất vào phiếu đọc.

Đây là **một lượt chấm có hỗ trợ của A**: `source=model_proposal`, `reference_kind=single_assisted_holdout_A`, `official_gold=false`, `confirmed_by=[]`. Không gọi đây là human gold, hai người chấm độc lập hoặc kết quả hòa giải A/B. Mỗi bài có tracking `complete_assisted`, title/abstract reviewed, kể cả bài chỉ có nhãn null.

Đã đóng băng bản nhãn và hash **trước khi đọc response cache/dự đoán**. Sau đó mới replay v4/v5 trên đúng 30 bài này, kiểm text/model/prompt/options từng cache. Chưa sửa nhãn theo dự đoán, chưa sửa NLP dựa trên hold-out. Bộ khóa practical ghi đúng ủy quyền người dùng và báo cáo review B được chuyển qua chat; không tạo xác nhận AB giả để chạy qua cổng human-gold nghiêm cũ.

## Kết quả

165 quyết định = **149 accept + 12 reject + 4 uncertain**. Trong 149 accept: 64 quan hệ có ID trong catalog khóa và 85 quan hệ null ngoài catalog. Null có tên/loại/bằng chứng, chưa tự tạo ID mới. Một số tên null là mô hình/module riêng bài; không coi tất cả là nhãn cần đưa vào trend. JSON giữ null thật, CSV để ô ID rỗng theo định dạng hiện hành.

| Chỉ số trên cùng 64 quan hệ có ID | v4 | v5 khóa fb00a3f1 |
|---|---:|---:|
| Dự đoán tổng, kể cả chưa chắc | 19 | 23 |
| TP / FP / dự đoán chưa chắc | 17 / 1 / 1 | 21 / 1 / 1 |
| Precision, loại ca chưa chắc khỏi mẫu số | 17/18 = 94,4% | 21/22 = 95,5% |
| Precision bảo thủ, coi chưa chắc là lỗi | 17/19 = 89,5% | **21/23 = 91,3%** |
| Recall so reference có ID | 17/64 = 26,6% | **21/64 = 32,8%** |
| F1, không tính ca chưa chắc | 41,5% | 48,8% |
| Bài có ít nhất một quan hệ dự đoán | 15/30 | 18/30 |
| Bài có Task dự đoán | 11/30 | 12/30 |

| Kỳ, 10 bài/kỳ | Có quan hệ v4 → v5 | TP v5 / dự đoán chấm được | Recall v5 theo reference |
|---|---:|---:|---:|
| CVPR2024 | 5 → 8 | 9/9; thêm 1 dự đoán uncertain | 9/23 |
| CVPR2025 | 5 → 5 | 8/8 | 8/24 |
| CVPR2026 | 5 → 5 | 4/5 | 4/17 |

V5 theo quan hệ: Task 11/11 đúng, recall 11/32; Method 9/10 đúng, recall 9/31; Dataset 1/1 đúng, recall 1/1. Dataset chỉ có **một quan hệ có ID** nên không suy thành chất lượng dataset nói chung; 9 benchmark accept khác giữ null ngoài catalog. Precision/recall ở đây là độ khớp với reference có hỗ trợ, không phải chứng minh chất lượng người chấm/toàn corpus >90%. Mẫu cân bằng tầng và chỉ gồm CVPR; chưa có kết quả 20 ICCV của B, chưa có điểm toàn 50 hold-out.

## Điểm quan trọng để ghép với B

1. **P29 — Localizing Generative Choices in Diffusion Models:** v5 gán `USES_METHOD → diffusion-model` từ title, A giữ reject vì diffusion là đối tượng phân tích/điều khiển. Đây là FP duy nhất theo reference A; giữ nguyên cả nhãn lẫn dự đoán để B xem quy tắc target/instrument nếu cần. Nếu diễn giải khác thì ghi quyết định riêng, không âm thầm thay reference đã khóa.
2. **P1/P18 — 3D point-cloud semantic segmentation:** catalog Semantic Segmentation định nghĩa pixels, còn hai bài dùng point clouds. A giữ thực thể cụ thể null và mapping sang `task:semantic-segmentation` ở uncertain. Một dự đoán P1 trúng vùng chưa chắc; đã tính bảo thủ là lỗi trong 21/23. Chỉ cần một quyết định phạm vi chung, không duyệt lại từng dòng.
3. **Độ bao phủ còn thấp:** v5 còn 43 FN trên reference có ID; 85 accept chưa có ID, trong đó nhiều tên riêng. C2 cải thiện trên CVPR2024 nhưng chưa tăng số bài có quan hệ ở hai kỳ còn lại. Không dùng 98,9% precision dev hoặc 83/100 coverage dev để tuyên bố đã xử lý xong 644/1.750 bài chưa có nhãn. Chờ B nộp 20 ICCV rồi ghép một bảng; chưa chỉnh luật để tăng điểm hold-out hiện tại.

Hai ca uncertain còn lại (P9 ControlNet, P14 GAN) giữ trong hồ sơ A; lượt này không có dự đoán khớp hai ca đó, nên không làm tăng điểm bằng cách bỏ chúng. Không yêu cầu B duyệt lại toàn bộ 165 dòng. `important_cases_for_B.csv` chỉ có ba dòng P29/P1/P18; đây là file chuẩn bị trao đổi, chưa gửi qua dịch vụ nhắn tin.

## File và cách chạy

Đầu ra `outputs/trend/v5/c3_holdout_A/`:

- `annotations_A_holdout.jsonl` / `.csv`, `review_status_A_holdout.jsonl`: bản A riêng, 165 nhãn/bằng chứng và 30 tracking.
- `annotations_frozen_before_predictions.json`: hash bản nhãn trước replay; không ghi đè sau khi xem dự đoán.
- `reading_A_decisions.html`: phiếu dễ đọc theo từng bài, nhãn/ID/null/bằng chứng/lý do; không trộn nhãn B.
- `texts_A_holdout.jsonl`, `holdout_inventory_A.csv`, `reading_A_holdout.html`, `scope_manifest.json`: văn bản và binding nguồn, đúng 30 bài A.
- `comparison_summary_A.json`, `comparison_diagnostics_A.jsonl`, `predictions_v4_holdout_A.jsonl`, `predictions_v5_holdout_A.jsonl`: kết quả so sánh và từng TP/FP/FN/chưa chắc.
- `cache_receipts_A_holdout.jsonl`, `rule_audit_A_holdout.jsonl`, `coverage_A_holdout.json`: provenance và chi tiết theo kỳ.
- `important_cases_for_B.csv`, `verification_A.json`, `package_manifest.json`: ca cần trao đổi, kiểm và checksum bàn giao.

Python 3.12 với môi trường NLP A hiện có; chạy từ root checkout:

```powershell
$env:PYTHONPATH = '.;quality/checks;handoff/mxh_contract_v2'
$env:PYTHONIOENCODING = 'utf-8'
python -m unittest quality.checks.test_holdout_a_scope src.nlp.test_v5_coverage src.nlp.test_v5_dev src.nlp.test_v4_experimental quality.checks.test_topic_coverage -q
python -m src.gold.topic_coverage_holdout_a
python -m src.gold.topic_coverage_holdout_a_score
```

Lệnh đầu kiểm scope bằng dữ liệu tổng hợp, không mở ICCV hold-out. Lệnh xuất chỉ dành cho bộ A đã được phép mở; từ chối thiếu/nhân đôi ID, sai kỳ/split/tầng và file đầu ra khác nội dung. Scorer yêu cầu bản nhãn đã khóa, kiểm hash trước/sau replay; archive cache lấy từ `outputs/trend/h7_for_B_2026-12-01.zip` đã theo dõi trong Git, chỉ đọc receipt/response của 30 ID được phép. Không giải nén toàn archive.

Đã kiểm 70/70 test liên quan; 165/165 span nhãn và 42/42 span dự đoán (19 v4 + 23 v5) hợp lệ; 30/30 cache hợp lệ; hash C2 và nhãn A không đổi. Chưa chạy inference mạng, chuyển release, NLP toàn 1.750 bài hoặc H8/H9/app. B tiếp tục 20 ICCV độc lập; A đã đủ hồ sơ để ghép kết quả khi B trả, không cần thêm vòng duyệt nhãn thường lệ.
