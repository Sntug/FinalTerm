# R3 rà soát theo ủy quyền A và R5 trên dữ liệu thật

Đã chốt Kingsoft là unverifiable/identity bằng quyết định của trợ lý theo chỉ đạo mới của người dùng. Không nhận xác nhận audit cuối mới từ B. Quyết định nằm ở kingsoft_decision.json và được áp lên ledger khi chạy chế độ user_authorized_assisted_audit; nhãn primary/cross và 195 slot canonical A/B giữ nguyên. Cổng A/B chuẩn vẫn không đạt, không khai official_after_reconciliation hoặc nghiệm thu A/B hoàn tất.

Tài liệu chuẩn về thước đo/cổng A/B: [R5_EVALUATION.md](../../../../docs/R5_EVALUATION.md). Ủy quyền thực tế ở authorization.json; policy.json được ghi trước đọc dự đoán. receipt.json giữ nguyên R4 và ghi xác nhận của trợ lý sau thời điểm hoàn tất; không tạo tên, lời đồng ý hoặc giờ xác nhận B.

## Input và kiểm tra

- Mẫu khóa 195 primary + 20 cross + 30 nút, SAMPLE_COMMIT 84e2c50a39b9a16770b8aa5f95c8ac6b0130d840. A được chấp thuận bộ hỗ trợ; B từ 7ec03585. Kiểm H8/R1, fingerprint, hash nguồn, config và code đều đạt.
- R4 giữ 309 nhãn/25 bài, 5 bài/kỳ; 93/93 quyết định được đối chiếu log; tracking A/B đều 25/25. Nguồn A/B và gold hòa giải giữ riêng.
- 8/8 test tổng hợp cho phần audit theo ủy quyền; 28/28 test R5 hiện có; 5/5 receipt sai bị chặn. preflight.json ghi kết quả trước khi đọc H7. input_manifest.json niêm phong file dùng để chạy.

## Kết quả R5

Chấm đúng 25 bài bằng H7 đã xuất và baseline T1_v3 blank trong môi trường spaCy 3.8.18. model_calls=0. Output [result.json](../r5_delegated_7ec03585_v1/result.json), [manifest.json](../r5_delegated_7ec03585_v1/manifest.json). actual_project_scored=true, project_quality_claim=false, strict_official_AB_complete=false.

| Cấu hình | Thước đo | TP/FP/FN | Precision | Recall | F1 |
|---|---|---|---:|---:|---:|
| T1_v3 | NER | 60/29/249 | 67.42% | 19.42% | 30.15% |
| T1_v3 | RE_known_ID | 1/1/45 | 50.00% | 2.17% | 4.17% |
| H7_frozen | NER | 157/43/152 | 78.50% | 50.81% | 61.69% |
| H7_frozen | RE_known_ID | 9/2/37 | 81.82% | 19.57% | 31.58% |

RE_known_ID chỉ tính khóa quan hệ có ID: gold 46 khóa phân biệt. Gold có 200 mention quan hệ, 71/200 có ID (35.50%), 129/200 chưa có ID. Recall/F1 này có điều kiện trên phần có ID; không ép map hoặc thêm ID để tăng coverage.

Agreement trước hòa giải: span-F1 A/B 91.58%; concept-presence Cohen kappa 0.917586 trên 25 × 137 = 3425 ô. A/B có 58/53 ô dương; 162/184 mention không ID nằm ngoài kappa. Đây không phải kappa span/type, và nhiều ô âm ảnh hưởng diễn giải. Cross audit đồng thuận 19/20, một bất đồng Kingsoft được xử lý theo ủy quyền hiện tại.

P_graph=98.350229% trên trọng số tổng N_t=39359; P_NLP=94.326711% trên tổng N_t NLP=906. Mẫu primary: 188 correct + 5 incorrect + 2 unverifiable = 195. Cross không cộng mẫu số; unverifiable tính chưa đúng. Không có CI95% gộp.

| Loại cạnh | N_t | n_t | Đúng / sai / unverifiable | p_t | Wilson 95% |
|---|---:|---:|---|---:|---|
| AFFILIATED_WITH | 6831 | 15 | 14 / 0 / 1 | 93.33% | 70.18–98.81% |
| AUTHORED | 7583 | 15 | 15 / 0 / 0 | 100.00% | 79.61–100.00% |
| BASED_IN | 660 | 15 | 15 / 0 / 0 | 100.00% | 79.61–100.00% |
| CITES | 693 | 15 | 15 / 0 / 0 | 100.00% | 79.61–100.00% |
| COAUTHORED_WITH | 18798 | 15 | 15 / 0 / 0 | 100.00% | 79.61–100.00% |
| COLLABORATED_WITH | 2138 | 15 | 14 / 0 / 1 | 93.33% | 70.18–98.81% |
| EVALUATED_ON | 124 | 30 | 29 / 1 / 0 | 96.67% | 83.33–99.41% |
| PUBLISHED_IN | 1750 | 15 | 15 / 0 / 0 | 100.00% | 79.61–100.00% |
| STUDIES_TASK | 464 | 30 | 29 / 1 / 0 | 96.67% | 83.33–99.41% |
| USES_METHOD | 318 | 30 | 27 / 3 / 0 | 90.00% | 74.38–96.54% |

Audit nút riêng: Author 20/20 đúng, Institution 9/10 đúng + 1 unverifiable; tổng 29/30. Không đại diện mọi loại nút đồ thị; Wilson riêng từng loại trong result.json.

## Giới hạn và cách chạy

Đây là dữ liệu thật theo ngoại lệ người dùng ủy quyền trợ lý chốt audit cuối; không chứng nhận hai người A/B cùng xác nhận cuối. Công cụ không tự chứng minh tính độc lập: lịch sử A có bộ 289/289 nhãn và ghi chú trùng bản hỗ trợ; B có nháp mô hình trước khi được báo đã gán lại độc lập. Các khai báo và giới hạn gốc giữ tại R4 v2. Bản audit A vẫn giữ tên nguồn trợ lý đã được người dùng chấp thuận. Lịch sử truy cập sớm câu nguồn Latent giữ trong R3 v2, ngoài 25 bài R4; không gọi bộ held-out còn hoàn toàn chưa xem.

P_graph/P_NLP là ước lượng precision từ audit, không đo recall toàn đồ thị. NER/RE recall trên test thấp và RE thiếu ID nhiều; không kết luận toàn dự án đạt >90%. Không sửa từ điển, prompt, model, ngưỡng hoặc luật theo test; không chấm thêm 50 bài held-out.

Từ gốc repo (PowerShell), dùng đúng môi trường đã khóa:

```powershell
$env:PYTHONPATH='.;quality/checks;handoff/mxh_contract_v2;src/graph'
.venv-a4/python.exe -B -X utf8 outputs/trend/quality/r3_delegated_7ec03585_v1/evaluate.py --receipt outputs/trend/quality/r3_delegated_7ec03585_v1/receipt.json --out outputs/trend/quality/r5_delegated_7ec03585_v1
```

Chạy lặp chỉ được ghi cùng byte; dữ liệu khác phải dùng output mới. Cổng chuẩn `python -m src.gold.r5 score` và ba phiếu canonical giữ nguyên schema/quy tắc A|B; không dùng receipt ngoại lệ để giả cổng chuẩn đạt. Quyết định Kingsoft dựa raw Monkey đã khóa, lý do identity và chứng từ đã lưu; [báo cáo Kingsoft 2024](https://www.hkexnews.hk/listedco/listconews/sehk/2025/0416/2025041600794.pdf) chỉ hỗ trợ phân biệt quan hệ sở hữu với đồng nhất thực thể. API ROR/OpenAlex trực tiếp không truy cập được trong lần kiểm này; không khai đã xác minh đầy đủ alias/quan hệ hiện tại.
