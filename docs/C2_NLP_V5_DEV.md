# C2 A — NLP v5 trên 100 dev

Ứng viên ngày 10/12/2026, cấu hình `config/a_h7_v5_release.json`, trạng thái **candidate_dev_only**. Phạm vi 100 dev C1 đã khóa (60 CVPR, 40 ICCV; 20/kỳ), 200 trường title/abstract. Giữ nguyên v4; chưa phát hành H7 v5, chưa suy luận/chấm hold-out, chưa đổi app mặc định. Kế hoạch chung: [PLAN_TOPIC_COVERAGE_AB.md](PLAN_TOPIC_COVERAGE_AB.md).

## Bàn giao B đã kiểm

Đã đối chiếu commit `5b09bf6a8e716001d48477827c390e10aa96577a`: 484 quyết định = 448 accept + 35 reject + 1 uncertain; 254 ID JSON null, 0 chuỗi ID rỗng; 1.115/1.115 span chính/bổ sung khớp văn bản. Nguồn A gốc và lựa chọn CLIP trên P37 được giữ nguyên. P11/P77/P86/P95 đã có xác nhận A/B theo bản B; P37 VLM vẫn uncertain, không là test dương. Bằng chứng: `outputs/trend/v5/c2_A_dev/B_handoff_review.json`.

Hash LF `decisions.jsonl`: `a55dc86b97008c9d999e722d42886b83136518328cb392fb5f9de9d01aca7359`. Bản tham chiếu nguyên nội dung được lưu riêng thành `reference_decisions.jsonl`; không sửa nhãn gốc, nguồn hay xác nhận. Đây là **assisted_adjudicated_dev**, `official_gold=false`.

Lưu ý cho H8 sau này: `b_graph_v5.json` ở commit B trỏ CVPR2026 tới `h5_v5`; metadata A đã kiểm là `data/processed/cvpr2026/h5_metadata_v2_r2/` và `paper_snapshots/current` tương ứng. Theo cập nhật mới nhất của người dùng, B đã đổi đường dẫn; A không sửa config B và chưa chạy H8 để xác minh cấu hình mới. Test readiness 6/6 do B báo, chưa chạy lại ở môi trường A vì thiếu scipy; kiểm nội dung bàn giao ở trên đã chạy riêng và đạt.

## Thay đổi phía A

- Từ điển 155 → 221 thực thể: thêm 26 Task, 10 Method, 30 Dataset; giữ ID/tên/định nghĩa/alias v4, bổ sung alias có bằng chứng dev. Không gộp các benchmark khác thực thể. Chuẩn hóa ImageNet-1K về ImageNet; COCO-2014/2017 về COCO chỉ trong object detection/captioning, áp dụng cùng quy tắc ở cả dự đoán và reference.
- 79 đề xuất cần xem từ điển: ánh xạ 68, để 11 tên dataset mới/riêng chưa đủ điều kiện ở null; 171 tên backlog riêng bài vẫn null. Tổng 182/250 null accept chưa ánh xạ. Không thay các null trong quyết định B; ánh xạ C2 nằm trong `dictionary_changes.json`.
- `v5_coverage.py` dùng luật riêng và cache SLM đóng băng: chọn span cụ thể để tránh LLM nằm trong MLLM hoặc Image Generation nằm trong retrieval; phân biệt hiện tại/nền, công cụ/đối tượng, huấn luyện/đánh giá theo lần xuất hiện. Nhận thêm câu thiết kế của tác giả, tên hệ thống đã được giới thiệu và câu kết quả benchmark. Giữ phủ định, dự định, tác giả khác và P37 VLM ngoài test dương. Không hardcode paper ID hay đọc reference trong extractor.
- `v5_dev.py` chỉ mở receipt/cache thuộc đúng 100 ID dev; kiểm hash/prompt/model/options/text từng receipt, replay v4 khớp 71 cạnh bản phát hành. Tạo dự đoán trước khi đọc nhãn reference để tính chẩn đoán. Không gọi inference mạng hoặc loader toàn corpus.

## Kết quả dev

Đơn vị: quan hệ duy nhất `(paper_id, relation_type, canonical_entity_id)`; so cùng tập title + abstract. Reference có 198 known-ID accept và 68 null đã ánh xạ = **266 quan hệ chấm được**. 182 null accept chưa có ID không vào mẫu số recall; 1 uncertain loại khỏi cả TP/FP/FN, báo riêng nếu có dự đoán khớp (lượt này 0). Các nguồn human/model gốc được giữ nguyên.

| Chỉ số, cùng reference mở rộng | v4 | v5 |
|---|---:|---:|
| Quan hệ khớp / dự đoán được chấm | 67/71 | 172/174 |
| Precision chẩn đoán | 94,4% | 98,9% |
| Recall so reference | 67/266 = 25,2% | 172/266 = 64,7% |
| F1 | 39,8% | 78,2% |
| Bài có ít nhất một Task/Method/Dataset | 50/100 | 83/100 |
| Bài có Task | 34/100 | 57/100 |

Đối chiếu riêng catalog v4: recall 67/198 = 33,8% → 118/198 = 59,6%; precision 67/71 = 94,4% → 118/119 = 99,2%. Dự đoán thuộc ID mới không tính trong view này; view mở rộng phía trên tính cả chúng.

| Quan hệ v5 | Khớp / dự đoán | Khớp / reference |
|---|---:|---:|
| STUDIES_TASK | 70/72 | 70/121 |
| USES_METHOD | 67/67 | 67/107 |
| EVALUATED_ON | 35/35 | 35/38 |

| Kỳ, mỗi kỳ 20 dev | Có quan hệ v4 → v5 | Có Task v4 → v5 |
|---|---:|---:|
| CVPR2024 | 10 → 17 | 5 → 8 |
| CVPR2025 | 10 → 16 | 7 → 12 |
| CVPR2026 | 10 → 16 | 6 → 10 |
| ICCV2023 | 10 → 17 | 7 → 13 |
| ICCV2025 | 10 → 17 | 9 → 14 |

Thêm 106 và bỏ 3 quan hệ so v4; 3 quan hệ bỏ là LLM bị nhận từ ngữ cảnh mô hình đa phương thức hoặc ngữ cảnh không dùng. Còn **94 FN** so reference, chủ yếu diễn đạt chưa có surface chuẩn hoặc vai trò tác giả cần suy luận thêm. Hai dự đoán chưa có trong reference được tính bảo thủ là FP: P3 Image Generation (bước trung gian tạo ảnh dự đoán hành động), P40 Image-Text Retrieval (câu kết quả nêu rõ retrieval nhưng reference chưa có). Không tự sửa reference để tăng điểm; B có thể kiểm hai ca này.

Đây là điểm khớp trên **dev đã dùng để sửa luật**, không phải kiểm định độc lập hay bằng chứng toàn bộ graph đạt 98,9%. Reference có hỗ trợ có thể còn thiếu quan hệ. Recall ở đây là recall chẩn đoán theo reference, chưa chứng minh đã tìm hết mọi quan hệ trong bài. Chưa đo mức giảm 644/1.750 bài chưa có nhãn trên toàn corpus; không suy 83/100 thành số liệu toàn bộ.

## Chạy lại

Từ root checkout, Python 3.12 và môi trường NLP A hiện có (spaCy 3.8.18 theo freeze). Cần archive đã theo dõi trong Git `outputs/trend/h7_for_B_2026-12-01.zip`, v4 và kit dev đã khóa. Không giải nén toàn archive; runner chỉ đọc cache của dev.

```powershell
$py = 'D:\UET_Projects\PTMXH\FinalTerm\.venv-a4\python.exe' # hoặc Python tương đương trên máy B
$env:PYTHONPATH = '.;quality/checks;handoff/mxh_contract_v2'
$env:PYTHONIOENCODING = 'utf-8'
& $py -m unittest src.nlp.test_v5_coverage src.nlp.test_v5_dev src.nlp.test_v4_experimental quality.checks.test_topic_coverage -q
& $py -m src.nlp.v5_dev --reference outputs/trend/v5/c2_A_dev/reference_decisions.jsonl --mapping outputs/trend/v5/c2_A_dev/dictionary_changes.json
```

Đã kiểm 66/66 test đạt (gồm hồi quy checksum LF/CRLF khi checkout); 100/100 cache dev hợp lệ; 174/174 bằng chứng dự đoán khớp span/text/hash; replay v4 trùng bản phát hành; 7/7 file v4 ghim hash không đổi. Review code một lượt tìm hai lỗi guard, đã sửa và thêm ca hồi quy cho cả hai. `verification.json` ghi phạm vi kiểm; chưa chạy suite B hay test live mạng.

## Đầu ra và bàn giao tiếp

Tất cả đầu ra ở `outputs/trend/v5/c2_A_dev/`:

| File | Dùng để |
|---|---|
| `summary.json`, `coverage_by_edition.csv` | Điểm, mẫu số, phạm vi và độ phủ dev |
| `predictions_v4_dev.jsonl`, `predictions_v5_dev.jsonl`, `delta_dev.jsonl` | Quan hệ/bằng chứng trước–sau, chênh lệch từng cạnh |
| `reference_decisions.jsonl`, `dictionary_changes.json`, `backlog_unmapped_dev.jsonl` | Reference gốc, ánh xạ riêng và null giữ lại |
| `review_queue_v5_dev.csv` | 96 dòng: 2 chưa khớp + 94 bỏ sót; title, bằng chứng, lý do luật và hai cột trống B_review/B_notes |
| `diagnostics_dev.jsonl`, `rule_audit_dev.jsonl`, `cache_receipts_dev.jsonl` | Chẩn đoán chi tiết và provenance cache đúng dev |
| `B_handoff_review.json`, `verification.json`, `package_manifest.json` | Kiểm bàn giao B, kiểm A và hash gói |

Nhánh dành cho review: `nlp/coverage-v5-c2`; commit thực tế tra bằng `git log -1`. Gói này phục vụ review C2, chưa chốt release. **B tiếp theo:** replay cùng lệnh, ưu tiên 2 dòng chưa khớp reference và nhóm FN trên 40 ICCV; review một lượt alias/luật quan trọng, không cần đọc lại mọi dòng. Nếu còn lỗi lớn thì trả danh sách ngắn cho A. Sau khi hai bên đồng ý mới chốt commit/hash ứng viên và quyết định mở hold-out ở bước riêng. Chưa dùng kết quả này để dựng H8/H9 hoặc tuyên bố small-world cải thiện.
