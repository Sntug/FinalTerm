# SPEC — CV Trend Radar: Đồ thị tri thức và ứng dụng phân tích xu hướng nghiên cứu Thị giác máy tính

| Mục | Giá trị |
|---|---|
| Phiên bản | 0.4.4 (chờ A duyệt) |
| Ngày | 07/12/2026 (v0.3: 20/11, v0.3.2: 23/11, v0.4: 30/11, v0.4.1: 30/11, v0.4.2: 02/12, v0.4.3: 04/12, v0.4.4: 06/12) |
| Tác giả | B (Sntug), có tiếp nhận các đề xuất góp ý cho v0.2 |
| Người duyệt | A (TienHung229), giảng viên |
| Mô hình | Agile/Scrum rút gọn cho nhóm 2 người; kế hoạch triển khai ở `docs/PLAN_trend_app.md` |
| Ký hiệu | ✅ đã chốt · 🟡 chờ A chốt · ❓ cần xác nhận · ♻️ dùng lại từ Đề tài 30 · **[Lõi]** bắt buộc để nghiệm thu · **[Mở rộng]** làm khi lõi đã đạt |

**Mục tiêu demo.** Người xem chọn một chủ đề và thấy tỷ trọng bài thuộc chủ đề đó thay đổi qua các kỳ **của cùng một hội nghị**. Từ đó mở danh sách nhóm và tổ chức đang làm chủ đề, rồi lần theo đường đi trên đồ thị đến bài báo gốc và câu bằng chứng. Theo chiều ngược lại, người xem chọn một nhóm nổi bật và thấy nhóm đó đang nghiên cứu những gì.

**Phạm vi kết luận.** Mọi kết quả chỉ áp dụng cho mẫu bài main track CVPR/ICCV ở các kỳ đã thu. "Nổi bật" được định nghĩa bằng chỉ số tính trên mạng mẫu, không phải danh tiếng ngoài đời.

---

## 0. Ánh xạ thang điểm → sản phẩm

| Tiêu chí của đề | Điểm | Sản phẩm để giảng viên kiểm tra | Mục |
|---|---:|---|---|
| Thu thập, lựa chọn dữ liệu làm giàu | 0,5 | Danh sách kỳ, nguồn, quy tắc chọn mẫu, bảng số bài và độ phủ từng kỳ | §2, §4.1 |
| Nhận dạng thực thể | 0,5 | NER hai tầng (từ điển + luật ♻️, SLM), ví dụ đúng/sai, P/R/F1 trên tập kiểm tra giữ riêng | §4.2 |
| Nhận dạng quan hệ | 0,5 | Ba quan hệ NLP có câu bằng chứng, SLM xác minh ca mơ hồ | §4.3 |
| Đánh giá chất lượng đồ thị | 0,5 | Tập gold tách trước, P/R/F1, κ, audit mẫu cạnh ♻️, kiểm tra toàn vẹn | §4.4 |
| Thế giới nhỏ | 0,5 | Ba số khoảng cách (LCC, mọi cặp có đường đi, tỷ lệ cặp liên thông), so mạng tham chiếu | §5.1 |
| Xếp hạng node | 0,5 | PageRank có trọng số cho tác giả và tổ chức | §5.2 |
| Cộng đồng và hạt nhân | 0,5 | Louvain, modularity, main core (k-core), hạt nhân từng cộng đồng | §5.3 |
| SLM ≤ 9 tỷ tham số | 1,0 | Model card, cấu hình thực chạy, ví dụ đầu vào/đầu ra, đánh giá | §6.1 |
| Đồ thị tri thức + RAG (ưu tiên GraphRAG) | 0,5 | Schema Neo4j, truy xuất đường đi thật, ngữ cảnh đưa vào SLM, câu trả lời có nguồn | §6.2 |
| Ứng dụng multi-hop + biểu diễn đồ thị | 3,0 | Xu hướng cùng hội nghị, truy vấn hai chiều chủ đề ↔ nhóm, đồ thị con tương tác, embedding đồ thị | §6.3–§7 |
| Slide / trình bày / báo cáo / trả lời câu hỏi | 4 × 0,5 | Slide, báo cáo chuẩn arXiv, demo 5 phút, bộ câu hỏi dự kiến | §8 |

### 0.1 Yêu cầu bắt buộc của đề bài (bổ sung 30/11)

Đề yêu cầu: (1) mạng xã hội xây bằng kỹ thuật xử lý ngôn ngữ tự nhiên trên bài báo khoa học; (2) tối thiểu 2.000 nút, 5.000 cạnh, 10 loại quan hệ chi tiết; (3) độ chính xác > 90%; (4) ưu tiên mạng chất lượng, nút và cạnh có nghĩa rõ; (5) lưu trong Neo4j, ElasticSearch, OpenSearch, ArangoDB, Dgraph hoặc hệ tương đương, và đánh giá được khả năng chạy các thuật toán của bài cuối kỳ. Mục này chỉ bổ sung: không đổi quyết định, đầu ra hay mốc của các mục H đã xong hoặc đang chạy, không đổi cấu hình NLP đã khóa.

**Nguồn ngưỡng.** Các ngưỡng 2.000 nút, 5.000 cạnh, 10 loại quan hệ và > 90%: yêu cầu của môn học do người dùng cung cấp ngày 30/11. Dòng đầu của `final_term_requirements.md` hiện có các ngưỡng này ("mạng tối thiểu 2000 nghìn nút, 5000 cạnh và 10 loại quan hệ chi tiết giữa các cạnh, độ chính xác trên 90%"). Theo `git log`, dòng đó do A (Tiến Hùng) thêm trong commit `3768d33c` ngày 30/11/2026 21:42 (+07); bản của 20/11 chưa có. Nguồn gốc ngoài repo (tài liệu của giảng viên) vẫn chưa được đính kèm; ngưỡng "nghìn nút" trong câu gốc đọc theo nghĩa 2.000 nút.

**Bảng đối chiếu (cập nhật 02/12).** Các hàng 1b, 2a, 2b, 2c, 5a trước đây ghi "Bản thử đạt" theo bản thử H8; nay là số đếm lại trên H8 khóa (R1): `outputs/trend/snapshot_check.json` có `locked: true`, snapshot `7a183262…03926f`, content_sha256 `95073a7c…761af6`, phần NLP là H7 thật (1.750 bài, 906 cạnh NLP); ba điều kiện contract, nạp hai lần và đếm lại đều đạt (`checked_at` 2026-12-01T11:11:01Z).

| # | Yêu cầu | Hiện trạng | Trạng thái | Bằng chứng | Cách khắc phục rẻ nhất |
|---|---|---|---|---|---|
| 1a | Dữ liệu là bài báo khoa học | 1.750 bài main track CVPR/ICCV, 5 kỳ; nguồn CVF Open Access, OpenAlex, arXiv | Đạt | §2.1, §4.1; `outputs/trend/snapshot_check.json` | Không cần |
| 1b | Mạng dựa trên kỹ thuật NLP | NER hai tầng (từ điển + SLM) và RE tạo STUDIES_TASK, USES_METHOD, EVALUATED_ON có câu bằng chứng. Mạng đồng tác giả đến từ metadata; cạnh NLP chỉ 2,3% số cạnh H8 khóa (906/39.359) | Đạt về thiết kế, dễ bị hỏi | §4.2–4.3; bảng kiểm dưới | Báo cáo tách tầng NLP (Paper–Topic, có bằng chứng) khỏi tầng xã hội (tác giả, tổ chức); nói rõ NLP là thứ nối tầng xã hội với chủ đề (Q1, Q1b, M8–M9). Không đổi dữ liệu |
| 2a | ≥ 2.000 nút | 9.141 nút trên H8 khóa (8 nhãn) | Đạt; đã triển khai; nghiệm thu đạt (chạy thật 06/12, `outputs/trend/acceptance_B/h8_db_check.json`) | Neo4j, `snapshot_check.json` mục `recount` | Không cần |
| 2b | ≥ 5.000 cạnh | 39.359 cạnh trên H8 khóa; bỏ hai loại suy diễn vẫn còn 18.423 | Đạt; đã triển khai; nghiệm thu đạt (chạy thật 06/12, `outputs/trend/acceptance_B/h8_db_check.json`) | Như trên | Không cần |
| 2c | ≥ 10 loại quan hệ chi tiết | Đúng 10 loại trên H8 khóa, mỗi loại có định nghĩa và hướng trong contract v2; loại ít cạnh nhất là EVALUATED_ON (124) | Đạt (sát ngưỡng); đã triển khai; nghiệm thu đạt (chạy thật 06/12, `outputs/trend/acceptance_B/h8_db_check.json`) | §4.3; Neo4j `db.relationshipTypes()`; `snapshot_check.json` mục `recount` | Không cần: cả ba loại NLP đều có cạnh sau H7 thật. Bảng dự phòng dưới chỉ để tham khảo |
| 3 | Độ chính xác > 90% | Đã định nghĩa P_graph, P_NLP (§4.4) và chấm R5 trên 25/75 bài gold test, theo phạm vi ủy quyền (`user_authorized_assisted_audit`). NER micro F1 = 61,69%, RE precision (ID đã biết) = 81,82%, chưa đạt mục tiêu nội bộ 0,80 và 0,85. Audit 195 cạnh chính: P_graph = 98,35%, P_NLP = 94,33%. RE chỉ ánh xạ được 71/200 lượt nhắc (35,50%) | Ước lượng điểm đạt (P_graph, P_NLP > 90%); NER/RE chưa đạt mục tiêu nội bộ; nghiệm thu A/B chặt chưa hoàn tất | `outputs/trend/quality/r5_delegated_7ec03585_v1/result.json`; `docs/R5_EVALUATION.md` | Giữ nguyên số đã đo, không chỉnh luật hay ngưỡng theo test. `strict_official_AB_complete = false`, `project_quality_claim = false`. P_graph, P_NLP là ước lượng điểm, có Wilson 95% riêng từng loại cạnh, không có khoảng gộp; không có nghĩa đã chứng minh độ chính xác thật > 90% với độ tin cậy 95%, và chưa có xác nhận của giảng viên về cách diễn giải. Hoàn tất nghiệm thu A/B chặt là việc còn lại |
| 4a | Nút có nghĩa cụ thể | Topic lấy từ từ điển v3 đã duyệt; Author/Institution theo OpenAlex ID. Audit nút H8 (R5, phạm vi ủy quyền): 29/30 đúng, gồm Author 20/20 và Institution 9/10, 1 nút không kiểm chứng được (tính là chưa đúng). Audit nút A8 cũ (700 bài, mẫu chọn theo rủi ro trùng tên): 20/50 đúng | Đạt một phần (mẫu 30 nút, chỉ Author và Institution) | `outputs/trend/quality/r5_delegated_7ec03585_v1/result.json` mục `graph_audit.node_identity_audit`; `outputs/a8/audit/a6_human_summary.json` | Báo rủi ro danh tính (tách hoặc gộp tên) trong giới hạn; audit chỉ phủ hai nhãn nút |
| 4b | Cạnh có nghĩa rõ | Cạnh NLP có `evidence_text` và offset; cạnh suy diễn truy được `paper_ids` | Đạt | §4.3 | Không cần |
| 5a | Lưu trong CSDL đồ thị | Neo4j Community 2026.10.1; H8 khóa nạp hai lần cùng content hash `95073a7c…761af6`; đếm lại khớp manifest | Đạt; đã triển khai; nghiệm thu đạt (chạy thật 06/12, `outputs/trend/acceptance_B/h8_db_check.json`, và sau khi khởi động lại Neo4j: `h8_db_check_after_restart.json`) | `snapshot_check.json` mục `conditions` | Không cần |
| 5b | Đánh giá khả năng chạy thuật toán | Đã có §4.5 và số đo thời gian trên H8 (máy Apple M1, 16 GB, Neo4j Kernel 2026.10.1, 02/12/2026): SNA 28,494 s, embedding 15,74 s, Q1, Q1b, Q3 mỗi lần tối đa 0,022 s trên 15 ca đo; đầu ra chạy lại giống từng byte với kết quả chính thức | Đạt (phần Lõi, đã đo) | `outputs/trend/sna/runtime_h8.json`; §4.5 | Phần [Mở rộng] (GDS Community) chưa làm |

**Nguồn số.** Số đồ thị là **số đo** trên Neo4j `bolt://127.0.0.1:17687` (truy vấn chỉ đọc ngày 02/12, lọc `project_id = 'mxh_cv_trend'` vì cùng CSDL còn project `mxh_cv_700` của giai đoạn 1), khớp `recount.neo4j` trong `outputs/trend/snapshot_check.json` của H8 khóa (`locked: true`), đủ 5 kỳ; phần NLP là H7 thật (commit `aab001dd`, 906 cạnh, cấu hình đã khóa `h7-nlp-v1`). Số khái niệm v3 đo trên `outputs/trend/pre_h7_review/v3/a_trend_dictionary_v3.draft.json`.

**Bảng kiểm số nút, cạnh, loại quan hệ.** Cột "H8 khóa" là số đếm lại trên Neo4j sau khi khóa (R1, mục `recount.neo4j` của `snapshot_check.json`, khớp manifest); tỷ lệ trong ngoặc tính trên 39.359 cạnh.

| Nhãn nút | Bản thử | H8 khóa | Loại cạnh | Nhóm | Bản thử | Tỷ lệ | H8 khóa |
|---|---:|---:|---|---|---:|---:|---:|
| Author | 6.555 | 6.555 | AUTHORED | Metadata | 7.583 | 19,4% | 7.583 (19,3%) |
| Paper | 1.750 | 1.750 | AFFILIATED_WITH | Metadata | 6.831 | 17,4% | 6.831 (17,4%) |
| Institution | 660 | 660 | PUBLISHED_IN | Metadata | 1.750 | 4,5% | 1.750 (4,4%) |
| Country | 50 | 50 | CITES | Metadata | 693 | 1,8% | 693 (1,8%) |
| VenueEdition | 5 | 5 | BASED_IN | Metadata | 660 | 1,7% | 660 (1,7%) |
| Task | 14 | 49 | COAUTHORED_WITH | Suy diễn | 18.798 | 48,0% | 18.798 (47,8%) |
| Method | 30 | 49 | COLLABORATED_WITH | Suy diễn | 2.138 | 5,5% | 2.138 (5,4%) |
| Dataset | 16 | 23 | STUDIES_TASK | NLP | 204 | 0,5% | 464 (1,2%) |
| | | | USES_METHOD | NLP | 441 | 1,1% | 318 (0,8%) |
| | | | EVALUATED_ON | NLP | 51 | 0,1% | 124 (0,3%) |
| **Tổng (8 nhãn)** | **9.080** | **9.141** | **Tổng (10 loại)** | | **39.149** | | **39.359** |

- Theo nhóm: metadata 17.517 cạnh (44,7%), suy diễn 20.936 (53,5%), NLP 696 (1,8%).
- H8 khóa theo nhóm: metadata 17.517 cạnh (44,5%), suy diễn 20.936 (53,2%), NLP 906 (2,3%). Số cạnh NLP thật (906) nằm trong khoảng ước lượng 430–1.470 ở dưới.
- Sau H7 thật: Task/Method/Dataset lấy từ từ điển v3, tối đa 137 khái niệm (49 Task, 53 Method, 35 Dataset), chỉ khái niệm có cạnh mới thành nút. Ước khoảng 9.020 + (≤ 137) ≈ 9.100 nút.
- Cạnh NLP: cấu hình khóa ra 12 cạnh trên 25 bài dev (0,48 cạnh/bài), tức khoảng 840 cạnh trên 1.750 bài. Khoảng Poisson 95% cho 12 sự kiện là [6,2; 21,0], tương ứng 430–1.470 cạnh. Tổng cạnh ước khoảng 38.453 + 840 ≈ 39.300.

**Loại quan hệ dự phòng.** Không thêm loại nào (§1.3): mười loại hiện có đều có trong Neo4j và đều có nghĩa. Mọi loại mới đều phải đổi contract (thư mục của A), dựng lại H8 và kiểm lại.

| Ứng viên | Dữ liệu có sẵn | Đánh giá |
|---|---|---|
| CO_OCCURS_WITH (Topic–Topic cùng bài) | Cạnh NLP | Rất thưa (khoảng 0,5 cạnh NLP mỗi bài), ít giá trị |
| WORKS_ON (Author–Topic) | AUTHORED + cạnh NLP | Lặp lại đường đi 2 bước đã có, làm loãng mạng; chỉ tính ở phân tích (Q1b, M8 đã làm) |
| SAME_AFFILIATION (Author–Author) | AFFILIATED_WITH | Trùng COLLABORATED_WITH và AFFILIATED_WITH, làm loãng mạng |
| Venue + EDITION_OF (VenueEdition → CVPR/ICCV) | `venue_id` | Có nghĩa nhưng chỉ 5 cạnh, thêm nhãn mới. Phương án ít tốn nhất nếu H7 làm một loại NLP ra 0 cạnh (A sửa contract, B dựng lại H8) |
| SIMILAR_TO (Topic–Topic từ H12) | `similar_topics.csv` | Đầu ra mô hình, không phải dữ kiện; không đưa vào đồ thị gốc |

---

## 1. Dữ liệu nền và câu hỏi sản phẩm

### 1.1 Dữ liệu nền (snapshot A8, đã kiểm lại với repo ngày 20/11/2026)

| Chỉ số (700 bài) | Giá trị | Hệ quả thiết kế |
|---|---|---|
| Đồ thị | 4.182 node, 16.979 cạnh, 8 nhãn, 10 quan hệ | Dùng lại schema |
| Mạng đồng tác giả | 2.950 tác giả, 7.771 cạnh, 416 thành phần liên thông | Mạng phân mảnh, phải báo cáo khoảng cách theo §5.1 |
| LCC | 502 tác giả (17%) | Không được kết luận thế giới nhỏ chỉ từ LCC |
| Hệ số gom cụm | 0,92 | Bị thổi phồng vì mỗi bài tạo một clique |
| Louvain trên LCC | 19 cộng đồng, Q = 0,87 | Dùng lại được |
| CITES trong tập lõi | 97 cạnh | Không xếp hạng bài theo trích dẫn |
| Affiliation theo bài | `authorships.csv` có (paper_id, author_id, institution_id); cạnh AFFILIATED_WITH có `paper_ids` | Truy vấn affiliation đúng theo từng bài là khả thi |

Mọi kết quả của bản mở rộng phải tính lại trên snapshot mới.

### 1.2 Câu hỏi sản phẩm

| Câu hỏi | Người dùng nhận được |
|---|---|
| Chủ đề nào phổ biến, tăng, giảm, mới nổi? | x/n, tỷ trọng từng kỳ, chênh lệch theo điểm phần trăm, mức độ chắc chắn |
| Nhóm nổi bật đang làm gì? | Nhóm, cách xếp hạng, hạt nhân, chủ đề chính trong kỳ, bài minh họa |
| Ai đang nghiên cứu chủ đề k? | Nhóm và tổ chức, số bài riêng biệt, đường đi và bằng chứng |

### 1.3 Không làm

Dự báo tương lai; fine-tune SLM; deploy có tài khoản người dùng; thu toàn bộ kỷ yếu; sửa các lỗi danh tính đã biết của A8 (chỉ đo và báo cáo); thêm nhãn hoặc quan hệ ngoài contract.

---

## 2. Kỳ hội nghị và cách so sánh

### 2.1 Các kỳ

| Kỳ | Trạng thái | Người thu |
|---|---|---|
| ICCV 2023 | ✅ ♻️ 350 bài | B |
| CVPR 2024 | ✅ ♻️ 350 bài | A |
| CVPR 2025 | ⬜ 350 bài | A |
| CVPR 2026 | ⬜ 350 bài | A |
| ICCV 2025 | ⬜ 350 bài | B |

Tổng mục tiêu: 1.750 bài, 5 kỳ, **2 hội nghị**, 4 năm.

### 2.2 Ba phép so sánh (thay cho Early/Late của v0.2)

| Phép so sánh | Kỳ | Trả lời câu hỏi | Vai trò |
|---|---|---|---|
| **Chuỗi CVPR** | 2024 → 2025 → 2026 | Chủ đề tăng/giảm; bảng chính là cặp 2025→2026, 2024 cho biết mức tăng kéo dài hay mới xuất hiện | **[Lõi]** bảng xếp hạng chính |
| **Cặp ICCV** | 2023 → 2025 | Thay đổi giữa hai kỳ ICCV | **[Lõi]** bảng phụ |
| **Hai hội nghị cùng năm** | CVPR 2025 vs ICCV 2025 | Chủ đề nào phổ biến hơn ở hội nghị nào | **[Lõi]** quan sát riêng, không dùng để gắn nhãn xu hướng |

**Lý do bỏ Early/Late làm cơ sở kết luận:** CVPR chiếm 1/2 số kỳ ở Early nhưng 2/3 ở Late. Một chủ đề vốn phổ biến ở CVPR sẽ trông như đang tăng dù tỷ trọng trong từng hội nghị đứng yên. Early/Late chỉ còn dùng để mô tả quy mô.

**Hạ phạm vi khi thiếu dữ liệu.** Nếu đến ngày đóng dữ liệu có kỳ chưa đủ hoặc chưa xác minh, app xuất số thực thu và chỉ trình bày các cặp so sánh được. Nếu chỉ còn ICCV 2023 và CVPR 2024, app chỉ hiển thị phân bố theo kỳ và không nghiệm thu câu hỏi tăng/giảm. **Vì vậy CVPR 2025 được ưu tiên thu đầu tiên** (tạo ngay một cặp với CVPR 2024).

### 2.3 Chọn mẫu

1. Lấy danh sách main track từng kỳ; loại workshop và trùng URL chuẩn trước khi chọn.
2. Dùng thuật toán của A: sắp theo SHA-256 của `seed + newline + canonical_url`, seed `20261103`, lấy 350 bài đầu.
3. Đối chiếu hai mẫu cũ, nhất là pilot ICCV 2023, với cùng quy tắc. Nếu khác, ghi rõ sai khác.
4. Lưu danh sách đầu vào, thứ tự chọn, lý do loại, số bài dùng thực tế. **Không thay bài thiếu abstract bằng bài khác.**

---

## 3. Quyết định kỹ thuật

| ID | Quyết định | Trạng thái |
|---|---|---|
| D1–D2 | 5 kỳ và quy tắc chọn mẫu §2; đóng băng danh sách bài mỗi kỳ trước khi tính metrics | 🟡 |
| D3 | Một từ điển Task/Method/Dataset `v3` cho mọi kỳ, mở rộng theo §4.2 | 🟡 |
| D4 | Danh tính tác giả: OpenAlex Author ID; lưu alias, nguồn, ca cần duyệt; kiểm tay các tác giả/tổ chức xuất hiện trong demo | 🟡 |
| D5 | Giữ 8 nhãn, 10 quan hệ. A kiểm tra khả năng dùng cấu hình project/venue mới (`mxh_cv_trend`, `venue:CVPR:2025:main`) mà không đổi schema; nếu phải đổi contract thì cần ví dụ nhập/xuất, test snapshot cũ, cả A và B duyệt | 🟡 |
| D6 | Biểu diễn đồ thị gồm hai phần: (a) đồ thị con tương tác có nhãn và hướng cạnh **[Lõi]**; (b) embedding FastRP/Node2Vec dùng để gợi ý top-5 **chủ đề** tương tự **[Lõi, bản tối thiểu]**; gợi ý nhóm tương tự là **[Mở rộng]**. Ghi chú 30/11: H12 dùng FastRP tự cài bằng numpy/scipy (`src/embed`), xem §4.5 | 🟡 ❓ |
| D7–D8 | Streamlit + Plotly + pyvis + NetworkX + Neo4j. Cypher lấy đường đi thật; CSV/JSON giữ metrics tính sẵn; cả hai dùng chung một snapshot. Ghi chú 30/11: Neo4j đang chạy là bản Community, không có GDS; thuật toán đồ thị chạy bằng NetworkX/SciPy (§4.5) | 🟡 |
| D9 | Qwen3-8B (8,2 tỷ tham số) qua Ollama, tag `qwen3:8b` (Q4_K_M), **tắt thinking** (`think: false`); dự phòng `qwen3:4b` (Qwen3-4B, 4,0 tỷ), cùng họ nên dùng chung prompt. Pilot chỉ đo RAM, token/giây, % JSON hợp lệ để xác nhận, không chọn lại model | ✅ (23/11) |
| D10–D11 | GraphRAG local là luồng chính **[Lõi]**. Global search bằng tóm tắt cộng đồng **[Mở rộng ưu tiên 1]**. Vector index **[Mở rộng]** | 🟡 |

**Vì sao giữ embedding tối thiểu ở phần lõi (khác đề xuất v0.3 bản góp ý).** Tiêu chí 3 điểm ghi "multi-hop trên đồ thị **và biểu diễn đồ thị**". Cụm từ này có thể hiểu là trực quan hóa, cũng có thể hiểu là học biểu diễn (graph embedding). Bản tối thiểu (FastRP trên đồ thị Paper–Topic–Author, top-k chủ đề tương tự, một hình UMAP) tốn khoảng 1 ngày công và tránh được rủi ro mất điểm nếu giảng viên hiểu theo nghĩa thứ hai. Đánh giá link prediction/AUC và độ trôi Procrustes vẫn là phần mở rộng.

---

## 4. Phần I — Thu thập, làm giàu và kiểm tra đồ thị (2 điểm)

### 4.1 Nguồn và thống kê

| Nguồn | Dữ liệu |
|---|---|
| CVF Open Access ♻️ | Tiêu đề, tác giả, kỳ, URL, abstract |
| OpenAlex ♻️ | Author ID, tổ chức, quốc gia, tham chiếu |
| arXiv ♻️ | Abstract khi CVF thiếu, chỉ dùng khi đã xác minh đúng bài |

Mỗi kỳ xuất: số bài chọn, accepted, có văn bản phân tích được, khớp OpenAlex, có affiliation, có từng loại nhãn. Đối chiếu độ phủ giữa các kỳ **trước** khi diễn giải xu hướng.

### 4.2 Nhận dạng thực thể

| Tầng | Mô hình | Vai trò |
|---|---|---|
| T1 ♻️ | Từ điển + luật + bộ lọc ngữ cảnh spaCy (A4/B5) | Baseline |
| T2 | SLM trích thực thể từ abstract theo JSON schema, few-shot | Tìm khái niệm mới, tăng recall |
| T3 | Chuẩn hóa alias về ID từ điển `v3`; khái niệm chưa có vào hàng chờ duyệt | Đồng nhất ID qua các kỳ |

**Quy trình (thứ tự bắt buộc):**

1. **Chọn tập gold trước** (§4.4) và loại các bài gold khỏi mọi bước khai thác ứng viên.
2. SLM đề xuất ứng viên từ các bài **ngoài tập kiểm tra**.
3. A và B duyệt ứng viên có ≥ 5 lần xuất hiện; mỗi khái niệm có định nghĩa, alias, ví dụ.
4. Chọn cấu hình (T1, T2 hay kết hợp) trên **tập phát triển**.
5. Đóng băng từ điển `v3`, prompt, code và cách kết hợp; lưu sha256.
6. Chạy một cấu hình duy nhất trên mọi bài đủ điều kiện; lưu đầu ra SLM, lỗi, quyết định duyệt.
7. Sau cùng mới chấm trên **tập kiểm tra giữ riêng**.

### 4.3 Nhận dạng quan hệ

| Nguồn | Quan hệ | Quy tắc |
|---|---|---|
| Văn bản | STUDIES_TASK, USES_METHOD, EVALUATED_ON | Luật ngữ cảnh ♻️ tách việc thực sự nghiên cứu/sử dụng/đánh giá khỏi chỉ nhắc, phủ định, giả định; SLM phân loại ca mơ hồ. Mỗi cạnh có `derivation="nlp"`, `weight=1`, `text_version_id`, `start_char`, `end_char`, `evidence_text`; kiểm `text[start_char:end_char] == evidence_text` |
| Metadata | AUTHORED, AFFILIATED_WITH, BASED_IN, PUBLISHED_IN, CITES | Kiểm nguồn và hai đầu cạnh; giữ liên hệ tác giả–bài–tổ chức theo từng bài |
| Suy diễn | COAUTHORED_WITH, COLLABORATED_WITH | Trọng số = số bài lõi chung riêng biệt; truy ngược được tập `paper_ids` |

### 4.4 Đánh giá chất lượng

**Tập gold:** 20 abstract mỗi kỳ được giữ lại, chọn theo seed **trước khi mở rộng từ điển**: 5/kỳ làm tập phát triển, 15/kỳ làm tập kiểm tra giữ riêng. Đủ 5 kỳ: 100 bài (25 dev + 75 test); nếu chỉ còn 4 kỳ: 80 bài (20 dev + 60 test). A và B gán nhãn độc lập rồi mới hòa giải; ghi log bất đồng. Phần test chỉ được mở để gán nhãn sau khi từ điển, prompt và cấu hình đã đóng băng; không dùng làm few-shot hay pilot.

**Tập con gold test, chốt 30/11 (R0).** Chỉ chấm 25/75 bài test: 5 bài mỗi kỳ trong các bài `split=test` của `data/gold/gold_set.csv`, chọn theo `selection_rank` nhỏ nhất, hòa thì xét `paper_id`. Lưu danh sách 25 bài và sha256 thành file riêng trước khi xem nhãn hoặc đầu ra test. Giữ nguyên H4 và `gold_set.csv`; 50 bài còn lại vẫn là test giữ riêng, không mở. Báo cáo ghi rõ chỉ chấm 25/75 bài.

| Kiểm tra | Chỉ số nghiệm thu |
|---|---|
| NER | P/R/F1 theo loại và số mẫu, so khớp (span, loại); so baseline T1 với cấu hình đã chọn. Mục tiêu nội bộ F1 ≥ 0,80. Dev (cấu hình khóa `h7-nlp-v1`, 25 bài): P = 0,836, R = 0,614, F1 = 0,708 |
| RE | P/R/F1 trên bộ (paper ID, loại cạnh, entity ID). Mục tiêu nội bộ precision ≥ 0,85. Dev: P = 12/12 (Wilson 95% [0,76; 1,00]), R = 12/37 |
| Đồng thuận | κ cho quyết định phân loại trên danh sách ứng viên cố định; span-F1 giữa hai người báo riêng |
| Cạnh trong đồ thị | ≈ 10 cạnh/loại (hoặc tất cả nếu ít hơn), ghi đúng/tổng từng loại; tỷ lệ đúng toàn đồ thị = trung bình có trọng số theo số cạnh thực, kèm cỡ mẫu và độ bất định |
| Cạnh trong đồ thị, bổ sung 30/11 | Mẫu tối thiểu nâng lên, chốt ở R0 (PLAN Sprint 3b): 15 cạnh mỗi loại metadata/suy diễn, 30 cạnh mỗi loại NLP (hoặc tất cả nếu ít hơn), thêm 20 dòng chấm chéo; khoảng 215 dòng. Ghi đúng/tổng và Wilson 95% từng loại. Cần A viết thêm code trong `src/audit` (`sampling.py` hiện chỉ có một tham số `edges_per_type` và chọn nút theo rủi ro): cỡ mẫu riêng cho nhóm metadata/suy diễn và nhóm NLP; tổng hợp theo số cạnh thật của H8; dòng chấm chéo không tính hai lần. Chỉ kết luận khi đã chấm đủ mẫu và hòa giải bất đồng; không giảm mẫu sau khi đã thấy lỗi |
| Nút trong đồ thị, bổ sung 30/11 | 30 nút chọn ngẫu nhiên phân tầng: 20 Author, 10 Institution; kiểm danh tính theo nguồn. Đây không phải mẫu đại diện cho mọi loại nút. Báo riêng với mẫu chọn theo rủi ro trùng tên của A8 |
| **Độ chính xác đồ thị (yêu cầu đề bài > 90%)** | P_graph = Σ_t (N_t/N) · p_t, N_t là số cạnh thật của loại t trên H8, p_t là tỷ lệ đúng trong mẫu loại t. So ước lượng điểm với 0,90 theo cách nhóm diễn giải yêu cầu đề bài, chưa có xác nhận của giảng viên; P_graph > 0,90 không có nghĩa đã chứng minh độ chính xác thật > 90% với độ tin cậy 95%. Wilson 95% chỉ báo theo từng loại cạnh. Σ_t (N_t/N) · L_t (L_t là cận dưới Wilson loại t) nếu báo thì chỉ là chỉ số tham khảo, không phải cận dưới 95% chung. Khoảng tin cậy chung cần phương pháp CI cho mẫu phân tầng, hiện không làm |
| Toàn vẹn | Không cạnh treo, offset hợp lệ, nạp hai lần cùng content hash, contract verify pass |

**Cách chấm audit.** Cạnh metadata kiểm theo nguồn (CVF, OpenAlex, PDF). Cạnh suy diễn kiểm bằng cách dựng lại từ `paper_ids`. Cạnh NLP kiểm `evidence_text` có thực sự diễn đạt quan hệ đó không. "Không kiểm được" tính là sai.

**Báo cáo trung thực.** Khoảng 98% cạnh là metadata và suy diễn (audit A8: 99/100 đúng), nên P_graph > 0,90 chủ yếu phản ánh phần metadata. Vì vậy luôn báo cạnh nhau, không gộp: P_graph; độ chính xác tầng NLP P_NLP (trung bình có trọng số của ba loại NLP); RE và NER trên tập con 25/75 bài test; chất lượng nút (30 nút ngẫu nhiên). NER gần như chắc không đạt 0,90 (dev F1 0,708, đã là số lạc quan vì chọn cấu hình trên dev). Lý do: cấu hình ưu tiên precision nên recall thấp, từ điển chỉ 137 khái niệm, chỉ dùng abstract. Với 15–30 mẫu mỗi tầng, cận dưới Wilson từng tầng tối đa 0,80–0,89, nên không hứa cận dưới > 0,90.

Nếu không đạt mục tiêu nội bộ: công bố kết quả, ví dụ lỗi và ảnh hưởng lên nhãn xu hướng. Không chỉnh cấu hình sau khi đã xem kết quả tập kiểm tra. Không đổi cấu hình NLP đã khóa (`config/a_slm_inference_v1.json`, `config/a_h7_freeze_v1.json`), luật hậu xử lý hay từ điển v3 để tăng chỉ số. Các điều chỉnh dưới đây chỉ là đề xuất kèm cái giá, **không áp**:

| Điều chỉnh | Lợi | Cái giá |
|---|---|---|
| Bật `technical_terms_enabled` hoặc nới luật RE | Tăng recall NER/RE | Mở khóa `a_h7_freeze_v1.json`, chạy lại SLM 1.750 bài (khoảng 9–13 giờ mỗi shard), chấm lại dev; vỡ nguyên tắc không chỉnh sau khi xem kết quả; trễ hạn 03/12 |
| Lọc cạnh NLP theo độ tin cậy | P_NLP cao hơn | Đổi luật hậu xử lý đã khóa; ít cạnh hơn, x/n của chỉ số xu hướng càng nhỏ |
| Chấm NER ở mức khái niệm theo bài thay vì span | Số cao hơn | Là đổi thước đo sau khi đã biết kết quả dev; chỉ chấp nhận nếu báo cả hai cách và nói rõ |

**Số đã có (30/11).**

| Chỉ số | Giá trị | Wilson 95% | Ghi chú |
|---|---|---|---|
| NER dev, cấu hình khóa | P = 153/183 = 0,836; R = 0,614; F1 = 0,708 | P: [0,776; 0,883] | 25 bài dev, đã dùng để chọn cấu hình nên lạc quan |
| RE dev, cấu hình khóa | P = 12/12; R = 12/37 = 0,324 | P: [0,758; 1,000] | Chỉ 12 cạnh |
| Audit cạnh A8 (snapshot cũ, 700 bài) | 99/100 đúng, 1 sai AFFILIATED_WITH | [0,946; 0,998] | 10 cạnh/loại, mẫu không trọng số. Áp tỷ lệ đúng từng loại lên số cạnh bản thử được 0,983, chỉ để định hướng |
| Audit nút A8 | 20/50 đúng | — | Mẫu chọn theo rủi ro (42/50 là ca trùng tên khác ID), không phải mẫu ngẫu nhiên |
| Gold test | Tập con 25/75 bài test: gói gán ở `outputs/trend/test_annotation_25/` (bản trong repo là bộ trắng); nhãn hòa giải R4 gồm 309 nhãn trên 25 bài ở `outputs/trend/quality/r4_reconciliation_07f7485f_v2/`; R5 trên tập này: NER F1 61,69 % | — | R4/R5; 50 bài test còn lại chưa gán nhãn. Hai lượt A/B là tự khai độc lập, công cụ không chứng nhận; R5 chấm theo phạm vi ủy quyền, `strict_official_AB_complete=false` |

### 4.5 Lưu trữ và khả năng chạy thuật toán

**Hệ đang dùng.** Neo4j Community 2026.10.1, bolt `127.0.0.1:17687`, không có plugin GDS hay APOC (đo ngày 30/11). Snapshot H8 nạp hai lần cùng content hash; số nút theo nhãn và số cạnh theo loại đếm lại trên Neo4j khớp manifest.

**Vì sao chọn Neo4j.** Đồ thị có thuộc tính, cạnh có hướng và có thuộc tính (bằng chứng, `paper_ids`, trọng số), nên truy vấn multi-hop theo mẫu đường đi viết thẳng bằng Cypher. Đề tài 30 đã có loader và contract v2 cho Neo4j ♻️. Bản Community miễn phí, chạy local. ElasticSearch và OpenSearch là máy tìm kiếm văn bản, không duyệt đồ thị gốc. ArangoDB (AQL) dùng được nhưng phải viết lại loader. Dgraph thiên về API GraphQL, ít công cụ phân tích mạng.

| Thuật toán | Chạy ở đâu | Mã |
|---|---|---|
| Truy vấn multi-hop Q1, Q1b, Q3; đường ngắn nhất Q5 [Mở rộng] | Cypher trên Neo4j (`shortestPath` có sẵn ở bản Community) | `queries/trend_*.cypher` |
| Đếm lại nút/cạnh khi khóa H8 | Cypher | `src/graph` |
| PageRank có trọng số, Louvain, k-core, hệ số gom cụm | NetworkX trên cùng snapshot (kiểm content hash) | `src/analysis` |
| Khoảng cách, mạng tham chiếu đổi cạnh | SciPy (`csgraph.dijkstra`), NetworkX | `src/analysis/sna.py` |
| FastRP | numpy/scipy, theo Chen và cộng sự (CIKM 2019) | `src/embed` |

**Đánh giá khả năng chạy [Lõi].** Trên H8, ghi thời gian chạy từng truy vấn Q1/Q1b/Q3 và từng bước SNA/embedding, cùng số nút/cạnh đầu vào. Kết quả đã đo trên H8 (02/12/2026) và lưu ở `outputs/trend/sna/runtime_h8.json`; số liệu này đưa vào báo cáo. **[Mở rộng]:** cài GDS Community (kiểm tương thích phiên bản trước) để chạy PageRank/Louvain trong Neo4j và đối chiếu với NetworkX.

---

## 5. Phần II — Phân tích mạng xã hội (1,5 điểm)

### 5.1 Thế giới nhỏ

Đề yêu cầu "trung bình khoảng cách ngắn nhất **toàn mạng**", trong khi mạng rời rạc thì khoảng cách giữa hai thành phần là vô hạn. Vì vậy báo cáo đủ ba số trên mạng đồng tác giả vô hướng (khoảng cách tính theo số cạnh, giữ cả tác giả đứng riêng):

1. `L_LCC`: trung bình khoảng cách trong LCC.
2. `L_reach`: trung bình trên **mọi cặp có đường đi**. Với thành phần i có nᵢ node, Lᵢ có trọng số nᵢ(nᵢ−1)/2; thành phần đơn lẻ đóng góp 0 cặp.
3. `R`: tỷ lệ cặp có đường đi trên tổng số cặp N(N−1)/2.

Kèm số node, cạnh, số thành phần, tỷ lệ LCC, đường kính LCC, histogram khoảng cách.

**Mạng tham chiếu [Lõi]:** trên LCC, so L và C với 20 mạng ngẫu nhiên liên thông cùng dãy bậc (đổi cạnh giữ bậc và giữ liên thông), ghi số lần đổi thành công và phân bố kết quả. Báo σ = (C/C_rand)/(L/L_rand) khi xác định được.

**[Mở rộng]:** hoán đổi trên mạng hai phía tác giả–bài (giữ số tác giả mỗi bài và số bài mỗi tác giả) rồi chiếu lại, để tách riêng hiệu ứng clique; ω; so với mạng tổ chức.

Kết luận luôn đi kèm phạm vi (LCC hay toàn mạng). "Chưa đủ bằng chứng" là một kết luận hợp lệ.

### 5.2 Xếp hạng

PageRank có trọng số (số bài chung) trên mạng đồng tác giả và mạng tổ chức **[Lõi]**: top 20 kèm phạm vi tính. So với degree/betweenness bằng Spearman **[Mở rộng]**. Mạng CITES chỉ báo số cạnh và tỷ lệ bài có trích dẫn nội bộ trước khi diễn giải.

### 5.3 Cộng đồng, hạt nhân và nhóm nổi bật

1. Louvain trên mạng đồng tác giả, seed/trọng số/snapshot cố định; báo Q, kích thước nhóm; hiển thị riêng thành phần nhỏ/đơn lẻ.
2. k-core trên đồ thị đơn vô hướng → k_max và main core.
3. Hạt nhân mỗi cộng đồng: tác giả có PageRank nội bộ cao nhất (hòa thì xét theo ID).
4. **Nhóm nổi bật trong một kỳ:** xếp nhóm theo số bài riêng biệt có tác giả thuộc nhóm; hòa thì xét số tác giả hoạt động, rồi ID. Dùng một bảng thành viên cộng đồng chung cho mọi kỳ trong cùng snapshot.
5. **Mối quan tâm của nhóm:** mẫu số = số bài riêng biệt đủ văn bản của nhóm trong kỳ; tử số = số bài có chủ đề k. Mỗi cặp (nhóm, chủ đề) đếm mỗi bài một lần.
6. Ghi chú: cộng đồng suy từ đồng tác giả có thể khác với lab chính thức.

**[Mở rộng]:** Leiden, NMI giữa các seed.

**Trạng thái trang SNA (06/12).** Trang Mạng lưới (3): đã triển khai; nghiệm thu đạt (chạy thật): toàn snapshot khớp `summary.json` (6.555 tác giả, 18.798 cạnh, 37 cộng đồng, Q = 0,93, k_max 20, main core 21), lọc CVPR2026 + C065 và lọc rỗng đúng. Trang Nhóm (2b): đã triển khai; nghiệm thu đạt. Bằng chứng: `outputs/trend/acceptance_B/REPORT.md` mục 2, 3. Trang 1 và 2a: chờ A.

---

## 6. Phần III — Ứng dụng đồ thị tri thức (4,5 điểm)

### 6.1 SLM

| Mục | Nội dung |
|---|---|
| Mô hình | Qwen3-8B, 8,2 tỷ tham số ([model card](https://huggingface.co/Qwen/Qwen3-8B)), Ollama `qwen3:8b`, tắt thinking; dự phòng Qwen3-4B, 4,0 tỷ ([model card](https://huggingface.co/Qwen/Qwen3-4B)), Ollama `qwen3:4b` |
| Dùng chung | Mỗi người cài Ollama và `ollama pull qwen3:8b` trên máy mình; so model digest (`ollama list`) với digest ghi trong `outputs/trend/slm_pilot/`. Kết quả SLM lưu cache theo sha256 và commit vào repo, nên người kia chạy lại pipeline từ cache mà không cần gọi model |
| Pilot | Khoảng 20 bài trên máy demo: model digest, RAM, token/giây, tỷ lệ JSON hợp lệ, ví dụ xử lý |
| Nhiệm vụ | (1) đề xuất thực thể, (2) xác minh quan hệ mơ hồ, (3) hiểu câu hỏi và sinh câu trả lời có nguồn, (4) tóm tắt cộng đồng [Mở rộng] |
| Tái lập | `temperature = 0`; cache theo sha256(văn bản + prompt + model digest) |

### 6.2 GraphRAG

**Local [Lõi]:** câu hỏi → SLM xác định ý định, thực thể, kỳ, loại chủ đề → liên kết tên/alias với node → chạy **mẫu Cypher có tham số** (Q1, Q1b, Q3) hoặc đọc **bảng xu hướng** → trả metrics, đường đi, bài nguồn → SLM diễn giải bằng ngôn ngữ của câu hỏi.

- Ý định "xu hướng" (ví dụ "Chủ đề nào tăng mạnh nhất ở CVPR?") đọc bảng M1/M2/M4 theo hội nghị và cặp kỳ, mặc định là cặp mới nhất qua cổng so sánh.
- Hội thoại giữ ngữ cảnh (hội nghị, cặp kỳ, chủ đề). Câu hỏi tiếp theo "Nhóm nào đang làm chủ đề đó?" dùng lại ngữ cảnh → bảng nhóm (M8) → Q1b → bài nguồn.
- Q1b nhận danh sách `author_id` của nhóm làm tham số Cypher, lấy từ bảng thành viên cộng đồng; không ghi cộng đồng vào Neo4j vì snapshot đã khóa.
- Cặp câu trên là tiêu chí nghiệm thu demo: kết quả phải khớp với trang Xu hướng, trang Nhóm và danh sách paper ID.

- Số liệu trong câu trả lời **chỉ** lấy từ kết quả truy vấn hoặc bảng metrics cùng snapshot, không để SLM tự sinh.
- Tên mơ hồ → cho người dùng chọn thực thể. Thiếu dữ liệu → nói rõ phần nào chưa xác định.
- Hậu kiểm: mọi ID trong câu trả lời phải tồn tại; kỳ và số đếm khớp kết quả truy vấn.

**Global [Mở rộng ưu tiên 1]:** map–reduce trên tóm tắt cộng đồng và bảng xu hướng cho câu hỏi tổng quát.

**Nghiệm thu [Lõi]:** bộ ≥ 20 câu (1-hop, multi-hop, tổng hợp, ca rỗng; có ít nhất một cặp câu Việt/Anh cho cùng kết quả), đáp án đối chiếu bằng Cypher và kiểm tay bài nguồn. Báo số đúng/tổng theo nhóm câu, tỷ lệ dẫn đúng nguồn, thời gian trả lời.
**[Mở rộng]:** 30 câu, so ba cấu hình SLM đơn / vector RAG / GraphRAG.

**Trạng thái (06/12).**

| Hạng mục | Đã triển khai | Nghiệm thu đạt (chạy thật 06/12) | Bằng chứng |
|---|---|---|---|
| Trang Hỏi đáp, phần dữ liệu (xu hướng, nhóm, tổ chức, ngoài phạm vi) | Có | Đạt (không có SLM). B-3 đã sửa: câu "nhóm làm chủ đề" nêu 3 nhóm đầu và báo "(+2 nhóm khác, tổng 5 nhóm)" | `outputs/trend/acceptance_B/REPORT.md` mục 2, 3, 5 |
| Đường truy vấn Cypher live | Có | Đạt tại `c3f138d` (06/12): tắt Neo4j thì mất phần đồ thị, bật lại có số như cũ. B-2 tại `c3f138d` (`3/3/1` s) báo mất kết nối sau 1,6–2 s (trang 2b) và 5,4 s (Hỏi đáp); sau PR #44 (`c7930b3d`), `app/lib/data.py` dùng `connection_timeout=3`, `connection_acquisition_timeout=5`, `max_transaction_retry_time=5` s | `outputs/trend/acceptance_B/REPORT.md` mục 2, 5, 7 |
| SLM diễn giải trên UI | Có | Chưa nghiệm thu: Ollama không chạy | `outputs/trend/acceptance_B/REPORT.md` mục 2 (B-5) |
| Bộ 20 câu, chấm tay | Phiếu đã có giá trị: câu trả lời 17/20, bài nguồn 9/15 (5 câu `n/a`), đoạn diễn giải SLM 11/15 | Chưa nghiệm thu: phiếu chưa ký; A06, B07, B08 khác nhau giữa `manual_review.csv` và `manual_review_filled.csv`; chờ B xác nhận và A đối chiếu | `outputs/trend/rag_manual_B/manual_review_filled.csv`, `slm_explanation_review.csv` |

### 6.3 Chỉ số xu hướng

Ký hiệu: **n** = số bài lõi riêng biệt, accepted, có đủ văn bản (tiêu đề + abstract), NLP chạy thành công, kể cả bài không trích được chủ đề nào; **x** = số paper ID riêng biệt có cạnh hợp lệ tới chủ đề k. **Mỗi chủ đề đếm một lần trên mỗi bài**, bất kể số tác giả hay số lần nhắc.

| ID | Chỉ số | Định nghĩa | Mức |
|---|---|---|---|
| M1 | Phổ biến trong kỳ | x/n, tỷ trọng, khoảng Wilson 95%, kèm n/số bài được chọn; N/A khi n = 0 | Lõi |
| M2 | Tăng/giảm giữa hai kỳ cùng hội nghị | Δ = 100 × (x_sau/n_sau − x_trước/n_trước), đơn vị điểm phần trăm. Bảng chính CVPR 2025→2026; phụ CVPR 2024→2025, ICCV 2023→2025 | Lõi |
| — | Cổng so sánh | Một cặp kỳ chỉ được gắn nhãn bằng chứng (M2) và ứng viên mới nổi (M4) khi: cả hai kỳ đã xác minh chọn mẫu đúng §2.3; mỗi kỳ ≥ 95% bài có văn bản phân tích được và hai kỳ chênh nhau ≤ 5 điểm phần trăm; NLP thành công ≥ 95% bài mỗi kỳ. Không đạt thì hiện x/n, Δ và nhãn **"chỉ mô tả"** kèm lý do. Ngưỡng chốt trong config trước khi xem kết quả | Lõi |
| — | Độ chắc chắn của M2 | Chỉ áp dụng cho cặp qua cổng so sánh. Fisher exact hai phía trên bảng 2×2, hiệu chỉnh Benjamini–Hochberg trên mọi chủ đề được kiểm định trong cùng cặp kỳ (**trước** khi lọc UI). Nhãn "tăng/giảm có bằng chứng" khi q < 0,05 và đúng dấu Δ; còn lại "chưa đủ bằng chứng". Không bao gồm sai số NLP | Lõi |
| M4 | Ứng viên mới nổi | Cùng hội nghị: kỳ trước < 1%, kỳ sau ≥ 3% và x_sau ≥ 15 (ngưỡng trong config); hiển thị cả hai số đếm; "0 ở kỳ trước" nghĩa là chưa thấy trong mẫu | Lõi |
| M5 | Khác biệt hội nghị năm 2025 | Chênh tỷ trọng CVPR25 − ICCV25 kèm x/n từng bên | Lõi |
| M8–M9 | Ai quan tâm | Top nhóm/tổ chức/tác giả theo số bài riêng biệt và tỷ trọng trong nhóm; tác giả có bài sớm ghi "đã xuất hiện ở kỳ … trong mẫu" | Lõi |
| M3, M6, M7, M10, M11 | Tăng tương đối, diễn biến từng hội nghị, PageRank chủ đề, tiến hóa mạng, dịch chuyển chủ đề của nhóm | Như v0.2, chỉ so khi đủ bài và công bố mẫu số | Mở rộng |

**Ca kiểm thử số học (dữ liệu giả lập):** 14/350 bài CVPR 2024 và 28/350 bài CVPR 2025 → hiển thị 4% → 8%, **tăng 4 điểm phần trăm**. 28 bài có 60 tác giả hoặc nhắc chủ đề nhiều lần thì tử số vẫn là 28.

### 6.4 Truy vấn multi-hop

Mỗi truy vấn dùng đúng chiều cạnh theo contract, có tham số kỳ/hội nghị, đếm paper ID riêng biệt, giới hạn số kết quả, và mở được ít nhất một đường đi thật cùng bài nguồn. File: `queries/trend_*.cypher`.

| ID | Câu hỏi | Đường đi | Mức |
|---|---|---|---|
| Q1 | Tổ chức nào làm chủ đề k? | Chủ đề ← Bài ← Tác giả → Tổ chức (3 hop); affiliation ràng buộc **theo đúng bài** (`paper_id IN r.paper_ids`); thiếu affiliation thì báo độ phủ | Lõi |
| Q1b | Nhóm nổi bật G đang nghiên cứu gì? | Thành viên G (bảng Louvain, truyền vào dưới dạng `$author_ids`) → Bài → Task/Method/Dataset; trả số bài/tổng bài nhóm, top chủ đề theo loại, hạt nhân, bài nguồn; bấm chủ đề để xem ngược lại các nhóm | Lõi |
| Q3 | Cặp quốc gia nào hợp tác về k? | Bài có k → hai nhánh Tác giả → Tổ chức → Quốc gia; hai tác giả khác nhau, hai nước khác nhau, cùng bài; cặp không thứ tự, mỗi bài đếm một lần mỗi cặp | Lõi |
| Q2 | Có liên hệ đồng tác giả trước khi một người bắt đầu làm k? | Chỉ nhận bằng chứng tiếp xúc có trước lần xuất hiện đầu tiên ở k; loại ca không xác định thứ tự; chỉ mô tả quan sát | Mở rộng |
| Q4 | Nhóm làm k trích dẫn nhóm nào? | Bài về k – CITES → bài được trích → tác giả/nhóm; tập rỗng là hợp lệ | Mở rộng |
| Q5 | Hai tác giả/tổ chức liên hệ thế nào? | Đường ngắn nhất có giới hạn độ dài, mở bài tạo liên kết | Mở rộng |

**Trạng thái Q1b (06/12).** Đã triển khai (`queries/trend_q1b.cypher`); nghiệm thu đạt (chạy thật): số trên UI trùng kết quả chạy trực tiếp trên Neo4j cho các nhóm đã kiểm (T2c, T2e, T3b, T3f). Bằng chứng: `outputs/trend/acceptance_B/c3_crosscheck.json`. Trạng thái nghiệm thu phần A của §6.4: chờ A.

### 6.5 Biểu diễn đồ thị

| Phần | Nội dung | Mức |
|---|---|---|
| Đồ thị con | pyvis: node có nhãn và màu theo loại, cạnh có hướng, bấm node mở bài | Lõi |
| Embedding tối thiểu | FastRP (Neo4j GDS) hoặc Node2Vec trên đồ thị Paper–Topic–Author, seed cố định; nghiệm thu: chọn một chủ đề ở trang 2a và thấy tối đa 5 chủ đề tương tự theo cosine; một hình UMAP chỉ để trực quan. Ghi chú 30/11: H12 dùng FastRP tự cài bằng numpy/scipy, không qua GDS (§4.5) | Lõi |
| Nhóm tương tự | Vector nhóm = trung bình embedding các tác giả thành viên; top-5 theo cosine | Mở rộng |
| Đánh giá embedding | Link prediction/AUC, loại khỏi dữ liệu huấn luyện các bài đồng tác giả làm lộ cạnh giữ lại | Mở rộng |
| Độ trôi theo kỳ | Căn chỉnh không gian gốc bằng node neo chung rồi mới đo khoảng cách | Mở rộng |

---

## 7. Giao diện

| Màn hình lõi | Người xem thao tác được |
|---|---|
| 1. Tổng quan và xu hướng | Chọn hội nghị, cặp kỳ, loại chủ đề; xem x/n, độ phủ, bảng phổ biến, tăng/giảm, ứng viên mới nổi, khác biệt hội nghị 2025. Biểu đồ có đơn vị, chú giải, khoảng tin cậy, nhãn kỳ đúng |
| 2a. Chủ đề | Bấm chủ đề → Q1/Q3, đồ thị con, chủ đề tương tự (embedding), danh sách nhóm đang làm chủ đề (link sang 2b) |
| 2b. Nhóm | Bấm nhóm → hạt nhân, chủ đề chính, số bài, bằng chứng NLP, link bài (Q1b); bấm chủ đề quay về 2a |
| 3. Mạng lưới | Chuyển mạng tác giả/tổ chức; top PageRank, cộng đồng, main core; thế giới nhỏ ghi rõ mạng, LCC, độ phủ, mạng tham chiếu |
| 4. Hỏi đáp GraphRAG | Hỏi Việt/Anh; thấy kỳ đang xét, câu trả lời có số liệu, đường đi, nguồn, trạng thái thiếu dữ liệu |

Màn hình riêng cho Mới nổi, Bản đồ chủ đề, Tiến hóa mạng là phần mở rộng.

**Kiểm thử giao diện [Lõi]:** đối chiếu một chủ đề và một nhóm giữa UI, Cypher và danh sách paper ID; các ca mẫu số 0, không có bằng chứng, tác giả nhiều affiliation, một bài do nhiều thành viên của nhóm cùng viết, nhóm ít bài.

**Trạng thái màn hình (cập nhật sau PR #44 `c7930b3d`).** Bằng chứng lịch sử tại commit `c3f138d` (06/12): `outputs/trend/acceptance_B/REPORT.md`, ảnh trong `outputs/trend/acceptance_B/screenshots/`.

| Màn hình | Đã triển khai | Nghiệm thu đạt |
|---|---|---|
| Home | Có | Lịch sử tại `c3f138d` (trước PR #44): đạt sau B-1 (`15_home_fixed_B1.jpg`, đếm `mxh_cv_trend` + hiện `content_sha256`). Hiện hành sau PR #44 (`c7930b3d`): trang tổng quan phân tích dùng H10a + SNA cùng snapshot (không cần Neo4j), đã qua `app/test_ui_experience.py` và `app/test_pages_b.py` |
| 1, 2a | Chờ A | Chờ A |
| 2b. Nhóm | Có | Đạt. Chưa kiểm link "Mở trang Chủ đề cho chủ đề này" |
| 3. Mạng lưới | Có | Đạt |
| 4. Hỏi đáp | Có | Phần dữ liệu đạt; diễn giải SLM chưa nghiệm thu (Ollama tắt) |

Ca kiểm thử phía B đã đạt: đối chiếu chủ đề và nhóm giữa UI, Cypher, paper ID; nhóm không có bài trong kỳ, nhóm không có chủ đề trích được, nhóm ít bài, một bài do nhiều thành viên cùng viết; tác giả nhiều affiliation (đối chiếu Neo4j với OpenAlex thô).

---

## 8. Báo cáo, demo, nộp bài

Các mốc dưới đây lấy theo đề bài đầy đủ do nhóm cung cấp ❓ (đối chiếu lại với thông báo chính thức).

| Hạng mục | Yêu cầu |
|---|---|
| Hoàn thành bài | **Trước 23:59 ngày 03/12/2026**: khóa bản chạy, dữ liệu, báo cáo |
| GitHub | Repo có code **và dữ liệu**; README có cách chạy, cấu hình, phiên bản, cách tái tạo snapshot và bảng số liệu |
| Báo cáo | Theo chuẩn arXiv và **nộp lên arXiv**; dùng lại khung LaTeX ♻️ sau khi đối chiếu định dạng; lưu minh chứng gửi bài |
| Slide và link | Gửi lên hệ thống **trước 23:59 ngày 20/12/2026** |
| Thời lượng | 20 phút trình bày + 5 phút demo + 5 phút hỏi đáp |

**Rủi ro arXiv:** người nộp lần đầu ở mục cs.CV thường cần **endorsement**, và bài phải qua kiểm duyệt (moderation) trước khi công bố. Phải kiểm tra yêu cầu endorsement ngay trong tuần đầu, không để đến ngày 03/12.

**Kịch bản demo 5 phút:** 0:00–1:00 chọn cặp kỳ CVPR và một chủ đề có thật trong kết quả; 1:00–2:00 đọc x/n và Δ; 2:00–3:15 mở nhóm và các chủ đề nhóm đang làm; 3:15–4:15 lần đường đi đến bài và câu bằng chứng; 4:15–5:00 hỏi lại qua GraphRAG và đối chiếu. Có video dự phòng. Nếu không có chủ đề nào tăng có ý nghĩa, demo một thay đổi quan sát được và giải thích nhãn.

**Trạng thái đường demo C3/D4.** C3 phía B: đã triển khai; nghiệm thu đạt 21/21 tại commit `c3f138d` (`outputs/trend/acceptance_B/c3_crosscheck.json`; chủ đề `task:3d-reconstruction`, CVPR 2025 → 2026; diễn giải SLM không nằm trong kết quả đạt). D4 phía B: đã kiểm 48/48 đạt tại `c3f138d` (`outputs/trend/acceptance_B/d4_identity_B.csv`); 8/37 authorship của 7 bài không có ID định danh nên nằm ngoài D4. Checker `crosscheck_c3_d4.py` đã bổ sung phân loại rõ `WARN`/`FAIL` cho thiếu affiliation hoặc thiếu `BASED_IN` kèm 10 kiểm thử đơn vị (`test_crosscheck_d4.py`), không thay đổi 48 dòng kết quả đã ghi. C3, D4 phía A: chờ A. Kịch bản 5 phút trọn vẹn và video dự phòng chưa được nghiệm thu.

**Slide** 15–20 trang. **Báo cáo:** quy trình, công thức, kết quả thực đo, lỗi, giới hạn, phân công, nguồn. **Câu hỏi dự kiến:** chọn mẫu, lẫn yếu tố hội nghị, phạm vi LCC, cách xác định nhóm nổi bật, cách kiểm SLM dẫn nguồn, vì sao Qwen3-8B, GraphRAG khác vector RAG ở đâu.

---

## 9. Definition of Done

1. README có lệnh chạy từ gốc repo, cách nạp dữ liệu và khởi động app từ snapshot đóng băng.
2. Lưu hash dữ liệu, phiên bản code/từ điển/model, prompt, seed, đầu ra SLM; dựng lại từ cùng snapshot/cache ra cùng tập ID, cạnh, bảng số liệu.
3. Contract và test hiện có pass; người còn lại đã duyệt PR.
4. Mỗi số liệu demo truy được về snapshot và paper ID.
5. Phần app chỉ xong khi chạy đủ ba thao tác: xem thay đổi trong cùng hội nghị → mở nhóm xem chủ đề → kiểm bằng chứng trên đường đi multi-hop và trong câu trả lời GraphRAG.
6. Bảng nghiệm thu ghi kết quả thực đạt và phần còn thiếu, tách chỉ tiêu nội bộ khỏi điểm giảng viên chấm.
7. Bảng §0.1 đã điền số thật trên H8 khóa; P_graph, P_NLP, NER/RE trên tập con 25/75 bài test và chất lượng nút có trong báo cáo kèm cỡ mẫu và Wilson 95% theo từng loại; có bảng thời gian chạy thuật toán §4.5.

**Bảng nghiệm thu theo mục 6, phần B (lịch sử `c3f138d` 06/12/2026 và hiện hành sau PR #44 `c7930b3d`).** Đây là chỉ tiêu nghiệm thu nội bộ, không phải điểm giảng viên chấm. "Đã triển khai" không đồng nghĩa "nghiệm thu đạt". Đường dẫn tính từ `outputs/trend/`.

| Hạng mục | Đã triển khai | Nghiệm thu đạt | Bằng chứng | Còn thiếu |
|---|---|---|---|---|
| Neo4j = H8 | Có | Đạt, cả sau khi khởi động lại (`c3f138d`) | `acceptance_B/h8_db_check.json`, `h8_db_check_after_restart.json` | — |
| Home | Có | Đạt lịch sử bản trước PR #44 (`c3f138d`, sau B-1); bản hiện hành sau PR #44 (`c7930b3d`) qua kiểm thử UI | `acceptance_B/REPORT.md` mục 2, 5, 7; ảnh lịch sử `15_home_fixed_B1.jpg` (`c3f138d`) | — |
| Trang 2b Nhóm | Có | Đạt (`c3f138d`) | `acceptance_B/REPORT.md` mục 2, 3 | Kiểm link sang trang Chủ đề |
| Trang 3 Mạng lưới | Có | Đạt (`c3f138d`) | `acceptance_B/REPORT.md` mục 2, 3 | — |
| Trang 4 Hỏi đáp, phần dữ liệu | Có | Đạt (`c3f138d`, B-2, B-3 đã sửa; sau PR #44 timeout `3/5/5` s) | `acceptance_B/REPORT.md` mục 2, 3, 5, 7 | Xuất lượt receipt RAG mới nếu kiểm lại sau merge |
| Trang 4, diễn giải SLM | Có | Chưa nghiệm thu | `acceptance_B/REPORT.md` (B-5, mục 7) | Chạy với Ollama |
| Đường Cypher live | Có | Đạt (`c3f138d`) | `acceptance_B/REPORT.md` mục 2 | — |
| C3 phía B | Có | Đạt 21/21 (`c3f138d`) | `acceptance_B/c3_crosscheck.json` | — |
| D4 phía B | Có | Đạt 48/48 (`c3f138d`); checker đã tách `WARN`/`FAIL` rõ | `acceptance_B/d4_identity_B.csv`, `test_crosscheck_d4.py` | — |
| Phiếu chấm tay RAG/SLM | Có giá trị (17/20, 9/15, SLM 11/15) | Chưa nghiệm thu | `rag_manual_B/manual_review_filled.csv`, `slm_explanation_review.csv` | B xác nhận và ký; A đối chiếu; chốt A06, B07, B08 |
| Trang 1, 2a; C3, D4 phía A | Chờ A | Chờ A | — | Chờ A |

---

## 10. Rủi ro

| Rủi ro | Xử lý |
|---|---|
| Thiếu kỳ mới, thiếu abstract, cách chọn mẫu cũ khác nhau | Thu CVPR 2025 đầu tiên; hiện độ phủ; hạ phạm vi theo §2.2 |
| OpenAlex thiếu affiliation cho bài 2025–2026 (dữ liệu mới, chưa cập nhật đủ) | Đo độ phủ affiliation từng kỳ ở pilot; Q1/Q3 báo độ phủ |
| Bỏ sót khái niệm mới hoặc SLM nhận nhầm | Quy trình §4.2, tập kiểm tra giữ riêng |
| Tách danh tính, tổ chức đổi theo thời gian | Bằng chứng theo paper ID; kiểm tay top demo |
| Mạng phân mảnh, CITES thưa | Ba số khoảng cách §5.1; cho phép kết quả rỗng |
| Thiếu RAM, truy vấn chậm, nguồn gián đoạn | Pilot sớm, cache, model dự phòng `qwen3:4b`, snapshot và video demo local |
| arXiv cần endorsement hoặc bị giữ duyệt | Kiểm tra ngay tuần đầu; hỏi giảng viên endorse |

---

## 11. Cần xác nhận

1. A: phân công §2.1 và kế hoạch `docs/PLAN_trend_app.md`; có cần sửa contract hay chỉ cần cấu hình mới (D5).
2. A và B: cấu hình máy chạy SLM; cách lưu affiliation theo bài; ngưỡng hiển thị chốt sau pilot, **trước** khi xem kết quả tập kiểm tra.
3. Giảng viên: được dùng lại kết quả Đề tài 30 đến đâu; "biểu diễn đồ thị" có yêu cầu embedding không; lịch thuyết trình; mốc arXiv riêng nếu có; "độ chính xác > 90%" có được hiểu là độ chính xác cạnh toàn đồ thị (§4.4) không.
4. A và B (trước 01/12 12:00): gán nhãn đủ 75 bài test hay tập con chốt trước; cỡ mẫu audit §4.4. Đã chốt 30/11: tập con 25/75 bài và cỡ mẫu theo §4.4.
5. Người dùng: đính kèm tài liệu gốc chứa các ngưỡng 2.000 nút, 5.000 cạnh, 10 loại quan hệ, > 90% (§0.1).

---

## 12. Lịch sử

| Phiên bản | Thay đổi |
|---|---|
| 0.1 (19/11) | Bản nháp đầu |
| 0.2 (19/11) | Theo thang điểm cuối kỳ: NER/RE/đánh giá, thế giới nhỏ, PageRank, k-core, SLM, GraphRAG, slide/báo cáo |
| 0.3 (20/11) | Tiếp nhận góp ý: so sánh cùng hội nghị thay Early/Late; Fisher exact; thêm Q1b nhóm → chủ đề; đếm một lần mỗi bài; tách tập gold dev/test trước khi mở rộng từ điển; ba số khoảng cách toàn mạng; thu gọn lõi còn 4 màn hình (màn hình 2 tách thành hai trang 2a/2b để hai người làm song song) và Q1/Q1b/Q3; thêm mốc nộp và arXiv. Khác góp ý: giữ embedding tối thiểu ở lõi; global search là mở rộng ưu tiên 1; đổi phân công thu thập (A: hai kỳ CVPR, B: ICCV 2025) |
| 0.3.1 (21/11) | Theo góp ý cho plan: cổng so sánh trước khi gắn nhãn; số bài gold theo số kỳ giữ lại, test chỉ mở sau khi đóng băng; embedding lõi chỉ gồm chủ đề tương tự; GraphRAG có ý định xu hướng và ngữ cảnh hội thoại; Q1b nhận `$author_ids` |
| 0.3.2 (23/11) | Chốt D9: `qwen3:8b` (tắt thinking) thay Qwen2.5-7B, dự phòng `qwen3:4b` thay Qwen2.5-3B; thêm cách dùng chung model giữa A và B |
| 0.4 (30/11) | Chỉ bổ sung. Thêm §0.1: bảng đối chiếu yêu cầu bắt buộc của đề bài, bảng kiểm số nút/cạnh/loại quan hệ (đo trên bản thử H8), loại quan hệ dự phòng. §4.4: định nghĩa độ chính xác đồ thị P_graph, mẫu audit bổ sung và audit nút ngẫu nhiên, số dev và A8, đề xuất điều chỉnh NLP (không áp). Thêm §4.5 lưu trữ và khả năng chạy thuật toán. Ghi chú thực tế vào D6, D7–D8, §6.5 (FastRP tự cài, Neo4j Community không có GDS). Không đổi NLP đã khóa hay mục H nào |
| 0.4.1 (30/11) | Sửa câu chữ sau review của A. §0.1: thêm nguồn các ngưỡng (chờ tài liệu gốc); ô dựa trên bản thử đổi thành "Bản thử đạt; chờ xác nhận trên H8 thật" (`snapshot_check.json` có `locked: false`, H7 là fixture); hàng 3 ghi rõ P_graph > 0,90 chỉ là ước lượng điểm theo cách nhóm diễn giải, chưa có xác nhận của giảng viên. §4.4: bỏ cận dưới bảo thủ chung, Wilson 95% chỉ báo theo từng loại cạnh; chốt tập con gold test 25/75 bài và cách chọn; ghi việc A viết thêm code `src/audit` cho mẫu phân tầng và luật chấm (không tính chấm chéo hai lần, không giảm mẫu sau khi thấy lỗi); nút chọn ngẫu nhiên phân tầng, không đại diện mọi loại nút. Không đổi NLP đã khóa hay mục H nào |
| 0.4.2 (02/12) | §0.1: thay các ô dựa trên bản thử H8 (hàng 1b, 2a, 2b, 2c, 5a) bằng kết quả trên H8 khóa: 9.141 nút, 39.359 cạnh, 10 loại cạnh, `snapshot_check.json` có `locked: true` (snapshot `7a183262…03926f`, content_sha256 `95073a7c…761af6`); điền cột "H8 khóa" của bảng kiểm; cập nhật câu mở đầu bảng đối chiếu. Không đổi NLP đã khóa hay mục H nào |
| 0.4.3 (04/12) | Cập nhật §0.1 theo nguồn hiện hành: sửa câu "Nguồn ngưỡng" (`final_term_requirements.md` có các ngưỡng từ commit `3768d33c` của A); hàng 3 (R5 chấm 25/75 bài theo phạm vi ủy quyền, NER/RE/P_graph/P_NLP, giới hạn); hàng 4a (audit nút H8 29/30); hàng 5b (đã đo thời gian, `runtime_h8.json`); §4.5 thêm đường dẫn kết quả R6. Không đổi số H8 đã khóa, không đổi NLP đã khóa, không sửa §4.4. Chờ A duyệt |
| 0.4.4 (06/12) | Cập nhật trạng thái phần B theo lượt chạy thật 06/12, tách "đã triển khai" khỏi "nghiệm thu đạt": §0.1 (hàng 2a, 2b, 2c, 5a), §5, §6.2, §6.4 (Q1b), §7, §8 (C3/D4), §9 (bảng nghiệm thu mục 6). Sửa và chạy lại B-1 (Home đếm theo `mxh_cv_trend`, hiện content_sha256), B-2 (timeout kết nối Neo4j ngắn), B-3 (báo số nhóm còn lại); Home đạt. Diễn giải SLM trên UI và phiếu chấm tay RAG/SLM chưa nghiệm thu; phần A chờ A. Không đổi số H8 đã khóa, không đổi NLP đã khóa. Chờ A duyệt |
| 0.4.5 (07/12) | Xử lý 3 điểm review PR #45: (1) `stop.sh`/`run_app.sh` quản lý theo `.streamlit_app.pid` và kiểm tra đúng đường dẫn checkout cho app/Neo4j; (2) `crosscheck_c3_d4.py` phân loại rõ `WARN`/`FAIL` khi thiếu affiliation hoặc thiếu `BASED_IN` kèm kiểm thử `test_crosscheck_d4.py` (giữ nguyên 48 dòng `d4_identity_B.csv` cũ); (3) ghi rõ commit nghiệm thu lịch sử `c3f138d` (trước PR #44), giữ nguyên ảnh cũ và receipt RAG lịch sử, cập nhật mô tả hiện hành sau PR #44 (`c7930b3d`: Home phân tích offline, timeout `3/5/5` s), tiếp tục để SLM live và phiếu chưa ký là chưa nghiệm thu |
