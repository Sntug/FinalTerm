# PLAN — Cải thiện độ phủ chủ đề, phân công A/B

| Mục | Nội dung |
|---|---|
| Phiên bản / ngày | 1.0 — 10/12/2026 |
| Trạng thái | Kế hoạch triển khai; chưa lấy mẫu, chấm nhãn hoặc chạy bản NLP mới |
| Mục tiêu | Giảm bài chưa có chủ đề, tăng khả năng tìm đúng quan hệ; đo cả độ phủ và nhãn gắn sai |
| Phương án | Chấm chéo mẫu phân tầng → sửa từ điển/luật trên dev → khóa cấu hình → kiểm tra hold-out → chạy và đồng bộ toàn tập |
| Công nghệ | Python 3.12, NLP hiện có, embedding **văn bản** hỗ trợ khám phá, CSV/JSON có hash, Neo4j và Streamlit để kiểm chứng |
| Căn cứ | SPEC hiện hành: [SPEC_trend_app.md](SPEC_trend_app.md); phân quyền: [PLAN_trend_app.md](PLAN_trend_app.md) §2 và `.github/CODEOWNERS` |

Đây là PLAN riêng cho đợt cải thiện độ phủ. Không thay thế, sửa lịch hoặc đánh dấu hoàn tất các mục trong PLAN ban đầu. Khi triển khai theo từng mục, áp dụng quy trình executing-plans; các ô dưới đây chỉ được đánh dấu khi có đầu ra kiểm chứng.

## 1. Phạm vi và số liệu nền

Giữ lớp chi tiết `Task/Method/Dataset` và các quan hệ `STUDIES_TASK/USES_METHOD/EVALUATED_ON`. Không ép “nghiên cứu/tấn công X” thành “sử dụng X”. Đợt này chưa thêm lớp “Mảng nghiên cứu tổng quát”, chưa đổi schema, ngưỡng thống kê hoặc giao diện Wilson/màu biểu đồ.

Nền đối chiếu: H8 v4 `snapshot:v2:882dea0cef379bf13b38f83d4867aff9e98b5ae8715ac23bce49652ddbc2cdc0`; 1.750 bài, 144 nhãn, 1.693 cạnh NLP, 1.106/1.750 bài có chủ đề, 644/1.750 bài chưa có chủ đề. Đối chiếu từ `outputs/trend/v4/metrics/summary.json` và `data/processed/mxh_cv_trend_v4/nlp/summary.json` khi bắt đầu; nếu main đã chuyển release thì ghi lại nền trước khi tiếp tục.

| Người phụ trách chính | Kỳ | Tổng bài | Có chủ đề | Chưa có chủ đề |
|---|---|---:|---:|---:|
| A | CVPR2024 | 350 | 216 | 134 |
| A | CVPR2025 | 350 | 222 | 128 |
| A | CVPR2026 | 350 | 209 | 141 |
| B | ICCV2023 | 350 | 236 | 114 |
| B | ICCV2025 | 350 | 223 | 127 |
| **Tổng** | **5 kỳ** | **1.750** | **1.106** | **644** |

A chịu trách nhiệm nội dung CVPR (1.050 bài, 403 bài chưa có nhãn); B chịu trách nhiệm nội dung ICCV (700 bài, 241 bài chưa có nhãn). Không đọc thủ công toàn bộ 1.750 bài: xử lý máy toàn tập, chấm mẫu và rà bổ sung có nhật ký trên tập phát triển.

## 2. Cách chia đều và giữ quyền sở hữu code

| Mảng việc | A | B |
|---|---|---|
| Nội dung chính | Phân tích lỗi và đề xuất nhãn/luật cho 3 kỳ CVPR | Phân tích lỗi và đề xuất nhãn/luật cho 2 kỳ ICCV |
| Chấm chính | 90 bài CVPR: 60 dev + 30 hold-out | 60 bài ICCV: 40 dev + 20 hold-out |
| Chấm chéo độc lập | 60 bài ICCV: 40 dev + 20 hold-out | 90 bài CVPR: 60 dev + 30 hold-out |
| **Tổng lượt chấm mỗi người** | **150 lượt: 100 dev + 50 hold-out** | **150 lượt: 100 dev + 50 hold-out** |
| Code chung | Công cụ lấy mẫu/chấm điểm; từ điển và luật NLP; xuất H7; bảng xu hướng H10a/H10b | Embedding văn bản; công cụ đóng gói và kiểm chứng release; H8/H9/H12, app/RAG theo quyền sở hữu |
| Chạy máy | Chạy chẩn đoán/inference cho 1.050 bài CVPR | Chạy chẩn đoán/inference cho 700 bài ICCV; gộp gói, kiểm trùng/thiếu, chạy kiểm chứng tổng thể |
| Báo cáo / bàn giao | Chất lượng NLP, lỗi còn lại, CVPR, so sánh P/R/F1 | ICCV, runtime, tính tái lập, đồ thị/app/RAG, đóng gói/khôi phục |

Mỗi người đều đọc và chấm 150 bài; B nhận thêm embedding và tích hợp để bù số kỳ phụ trách chính ít hơn. Không quy đổi số kỳ thành giờ làm. Sau checkpoint C1, nếu một phần phát sinh lớn thì chuyển phần chạy máy/kiểm chứng còn lại, không chuyển việc sửa file của người kia.

A là người ghi cuối các file trong `src/nlp/`, `src/gold/`, `src/trend/` và `config/a_*`. B gửi đề xuất ICCV bằng file bàn giao, không cùng sửa từ điển/luật với A. B ghi cuối `src/embed/`, `src/graph/`, `src/analysis/`, `src/rag/`, `src/slm/`, `app/lib/` và `config/b_*`. Khi cần thay đổi xuyên phần, người sở hữu file thực hiện sau review.

## 3. Mẫu 150 bài và quy tắc hold-out

### 3.1 Chốt trước khi khám phá

- [ ] **A** tạo công cụ chọn mẫu tái lập; **B** chạy và kiểm lại kết quả theo cùng seed `20261210`.
- [ ] **A/B** kê các bài đã xem để sửa luật/chấm audit vào danh sách loại trừ có nguồn; loại toàn bộ `data/gold/gold_set.csv` lịch sử khỏi mẫu mới. Giữ nguyên gold, freeze và báo cáo lịch sử.
- [ ] **B** khóa inventory đầu vào, snapshot, hash tiêu đề/tóm tắt, tập loại trừ và danh sách mẫu; **A** xác nhận số lượng và không trùng ID.

Mỗi kỳ chọn ngẫu nhiên **30 bài** trong phần đủ điều kiện sau loại trừ, phân tầng theo trạng thái **v4 gốc**, không theo kết quả bản mới:

| Tập mỗi kỳ | V4 đã có chủ đề | V4 chưa có chủ đề | Tổng |
|---|---:|---:|---:|
| Phát triển (dev) | 10 | 10 | 20 |
| Giữ riêng (hold-out) | 5 | 5 | 10 |
| **Toàn bộ 5 kỳ** | **75** | **75** | **150** |

Trong mỗi tầng, sắp theo SHA256 của `seed + newline + paper_id`, hòa thì theo `paper_id`; 10 ID đầu là dev, 5 ID tiếp theo là hold-out. Phải kiểm đủ 15 bài/tầng sau loại trừ; thiếu thì dừng và cùng sửa thiết kế **trước khi đọc mẫu**, không thay bài theo kết quả nhận diện.

### 3.2 Giữ riêng đúng nghĩa

- Dev gồm 100 bài, được dùng tìm lỗi và chỉnh cấu hình. Hold-out gồm 50 bài, khóa ngay ở C0.
- B quản lý danh sách ID/hash hold-out; cả hai không xem nội dung, nhãn, đầu ra hay cụm chứa các bài này để chỉnh luật. Công cụ khám phá/embedding phải loại hold-out và gold/test lịch sử ngay từ đầu.
- Chỉ mở nội dung 50 bài để chấm sau C2, khi code/từ điển/prompt/model/config đã có commit và hash cố định. Nhãn A/B chấm độc lập, chưa xem dự đoán của hai phiên bản và chưa xem nhãn của nhau.
- Sau khi mở hold-out, chỉ chấm/đối chiếu và ghi giới hạn. Nếu dùng lỗi hold-out để sửa tiếp thì phải khai báo tập này đã dùng, chọn hold-out mới cho vòng đánh giá độc lập tiếp theo; không gọi điểm chấm lại là điểm test độc lập.

### 3.3 Quy ước chấm

- Chấm **cả tiêu đề và tóm tắt**, đầy đủ quan hệ đúng trong phạm vi đã thống nhất; không chỉ xác nhận các nhãn máy đề xuất. Điều này mới tìm được FN để tính Recall.
- Mỗi quan hệ có `paper_id, relation_type, entity_id, field_name, start_char, end_char, evidence_text, annotator, decision, reason`; `field_name` là title/abstract. Offset phải khớp bản văn bản đã khóa; lưu kèm `text_version_id` và hash.
- Khái niệm chưa có trong từ điển giữ `entity_id=null` trong danh sách đề xuất, kèm tên chuẩn/loại/bằng chứng. A cấp ID theo quy ước hiện có sau hòa giải; không tự tạo ID trong nhãn hold-out để giúp dự đoán khớp.
- A/B chấm vào file riêng, chỉ đối chiếu khi cả hai đã nộp. Hòa giải theo bằng chứng, lưu nhãn ban đầu và quyết định cuối; ca chưa thống nhất phải ghi số lượng và tác động, không âm thầm bỏ khỏi điểm.
- Báo riêng: RE trong từ điển mục tiêu đã khóa; khái niệm có bằng chứng nhưng ngoài từ điển. Không gọi một bài chỉ thiếu từ điển là “không có nội dung nghiên cứu”.

## 4. Các gói việc và checkpoint

### C0 — A/B khóa nền, mẫu và giao thức

- [ ] **A:** tạo `src/gold/topic_coverage.py` và `quality/checks/test_topic_coverage.py`; kiểm không giao dev/test, đúng 5 kỳ và số lượng từng tầng, loại trừ gold/ID đã xem, replay ra cùng danh sách/hash. Viết test thất bại trước khi triển khai chức năng tương ứng.
- [ ] **A:** viết `config/a_topic_coverage_v5.json`: phạm vi chấm, seed, baseline, loại trừ, chuẩn hóa ID, cách tính điểm và ngưỡng nghiệm thu. **B:** chạy chọn mẫu, xuất `sampling_manifest.json`, `dev_ids.csv`, `holdout_ids.csv`; A review.
- [ ] **A/B:** thống nhất ví dụ “sử dụng” so với “nghiên cứu về/tấn công”, nhắc nền, huấn luyện so với đánh giá, phủ định/dự định, tên gọi/phiên bản dataset. Không dùng bài hold-out để làm ví dụ.

**Cổng qua C0:** inventory 1.750 ID đủ 5 kỳ; mẫu 150 ID duy nhất, 100 dev/50 hold-out; hash và loại trừ có thể replay; không đổi file gold/freeze cũ.

### C1 — Khám phá và chấm dev, chạy song song theo hội nghị

- [ ] **B:** tạo `src/embed/paper_text.py`, `src/embed/test_paper_text.py`, `config/b_topic_coverage_embed_v5.json`. Tạo embedding từ title + abstract trên phần được phép khám phá, không dùng `embed.py` FastRP làm embedding nội dung.
- [ ] **B:** pilot trên dev, chọn model văn bản chạy local, khóa model ID/revision/hash trọng số, phiên bản thư viện và seed; tạo cụm và danh sách hàng xóm để A/B ưu tiên đọc. Có kiểm tra file đầu vào không chứa hold-out/test cũ; không dùng tọa độ UMAP để kết luận chủ đề mới nổi. Nếu chưa có model/runtime phù hợp, ghi lý do và tiếp tục chấm dev, không để embedding chặn bước chấm.
- [ ] **A:** rà 60 bài dev CVPR, nộp chẩn đoán theo kỳ. **B:** rà 40 bài dev ICCV, nộp theo cùng mẫu; phân loại thiếu từ điển/cách gọi, rớt luật quan hệ, chặn đúng/ngữ nghĩa khác.
- [ ] **A:** chấm chéo 40 bài ICCV. **B:** chấm chéo 60 bài CVPR. Hòa giải 100 bài và xuất gold dev; chưa mở hold-out.

**Cổng qua C1:** hai file nhãn độc lập, gold dev đã hòa giải, danh sách sửa có câu bằng chứng; ghi rõ phần chưa chắc chắn. Cụm chỉ là công cụ khám phá, không tự tạo cạnh chính thức.

### C2 — A sửa NLP, B review và chuẩn bị tích hợp

- [ ] **A:** tạo từ điển/config mới `config/a_trend_dictionary_v5.json`, `config/a_h7_v5_release.json` và module `src/nlp/v5_coverage.py`. Tái sử dụng phần ổn định, không sửa freeze v3 hoặc ghi đè dữ liệu/manifest v4; các thay đổi code dùng chung phải có kiểm thử tương thích v4.
- [ ] **A:** đưa từng lỗi dev vào `src/nlp/test_v5_coverage.py`, gồm ca dương và ca âm trước khi sửa luật: tấn công phương pháp, baseline/so sánh, phủ định, ví dụ ứng dụng, dataset dùng huấn luyện, cùng alias khác nghĩa. Áp dụng đề xuất từ cả CVPR và ICCV, không hardcode paper ID.
- [ ] **B:** review từng nhóm sửa, đặc biệt tác động ICCV và các ca từng bị FP; chạy code của A trên **40 bài dev ICCV**. A chạy trên **60 bài dev CVPR**; chưa khám phá đầu ra hold-out. Cache SLM cũ chỉ được tái xử lý theo nguồn đã khai báo; nếu chạy model/prompt mới thì dùng protocol/cache namespace mới.
- [ ] **A:** chốt giao diện H7 mới vẫn theo contract hiện hành. **B:** tạo bộ cấu hình/đóng gói v5 và `quality/checks/test_topic_release_v5.py`, chuẩn bị kiểm trùng/thiếu shard, provenance, snapshot và khôi phục.
- [ ] **A/B:** chốt commit code, từ điển, model/prompt/config và hash trước khi mở hold-out. Chọn một cấu hình ứng viên theo dev; không thử nhiều cấu hình rồi chọn theo điểm test.

**Cổng qua C2:** kiểm thử ca âm/dương và tương thích v4 đạt; đủ kết quả dev hai hội nghị; một cấu hình ứng viên đã khóa; hold-out vẫn chưa mở.

### C3 — Chấm hold-out và đối chiếu v4/v5

- [ ] **A:** chấm chính 30 bài CVPR + chấm chéo 20 bài ICCV. **B:** chấm chính 20 bài ICCV + chấm chéo 30 bài CVPR. Hai lượt chấm độc lập, sau đó hòa giải như §3.3.
- [ ] **A:** công cụ đánh giá chấm v4 và ứng viên trên cùng gold title + abstract; báo TP/FP/FN, Precision/Recall/F1 theo quan hệ, kỳ và tầng trạng thái v4. **B:** chạy đối chiếu lại từ file nhãn và đầu ra, kiểm mẫu số và hash.
- [ ] **A/B:** ghi số quan hệ có bằng chứng nhưng ngoài từ điển. Không dùng gold abstract-only cũ để coi các cạnh đúng từ title là FP; điểm lịch sử giữ nguyên phạm vi/nhãn phiên bản.

Mẫu 50 hold-out cố ý có 25 bài đã có nhãn và 25 bài chưa có nhãn. Báo điểm thô **trên mẫu này**. Nếu ước lượng cho quần thể đủ điều kiện lấy mẫu, dùng trọng số `N_h / n_h` cho TP/FP/FN trong từng tầng `h = kỳ × trạng thái v4`, rồi mới tính tỷ lệ; lưu `N_h, n_h`. Không suy rộng sang các bài bị loại trừ, không gọi điểm này là chất lượng toàn bộ 1.750 bài hay toàn đồ thị. Điểm theo kỳ có cỡ mẫu nhỏ phải ghi giới hạn.

**Cổng qua C3:** gold hold-out có xác nhận A/B, báo cáo hai phiên bản cùng phạm vi; không chọn lại cấu hình sau khi biết điểm.

### C4 — Chạy toàn tập và đóng gói bản ứng viên

- [ ] **A:** chạy cùng cấu hình đã khóa trên 1.050 bài CVPR. **B:** chạy trên 700 bài ICCV; kiểm gộp đủ 1.750 ID duy nhất, không thiếu/trùng, đúng hash input/protocol. Chạy toàn tập không đồng nghĩa đọc thủ công hoặc sửa luật từ hold-out.
- [ ] **A:** xuất H7 vào `data/processed/mxh_cv_trend_v5/nlp/`, chạy contract/evidence offset, bảng so sánh 5 kỳ và nhật ký cạnh thêm/bỏ. **B:** dựng H8 vào `data/processed/mxh_cv_trend_v5/graph/`, nạp DB kiểm thử riêng hai lần và đếm lại/hash khớp.
- [ ] **B:** kiểm đồ thị phi-chủ-đề gồm đầy đủ `CITES`; chỉ reuse H9 khi nút/cạnh/trọng số liên quan khớp, nếu không phải chạy lại. **A:** tính H10a, kiểm H11, tính H10b sau khi có H9. **B:** H12, trang nhóm và RAG; cùng kiểm live H11 trên snapshot mới.
- [ ] **A/B:** mọi bảng H7–H12, cấu hình app/RAG và manifest phải trỏ cùng snapshot v5; log thời gian thật, code commit, phiên bản thư viện và hash. Gói khôi phục kèm checksum và cách chạy đã kiểm tra trên checkout sạch.

**Cổng qua C4:** báo cáo chất lượng + toàn vẹn + kết quả chạy sạch đầy đủ. App vẫn dùng release hiện hành cho đến khi qua C5.

### C5 — Nghiệm thu và bàn giao

- [ ] **A:** tổng hợp chất lượng NLP và độ phủ. **B:** kiểm độc lập dữ liệu, đóng gói, app máy tính/điện thoại, RAG và rollback.
- [ ] **A/B:** chỉ đề xuất đưa lên mặc định nếu: RE Precision **có trọng số theo §C3 > 90%**, Recall có trọng số cao hơn v4 cùng phạm vi; độ phủ toàn tập tăng và không giảm ở kỳ nào; các ca FP đã biết có regression test; contract/hash/provenance đều đạt. Báo kèm điểm thô, TP/FP/FN và cỡ mẫu, không coi >90% trên mẫu nhỏ là chứng minh toàn tập >90%.
- [ ] Nếu không đạt: giữ bản ứng viên để phân tích, ghi rõ điểm không đạt; không nới tiêu chí sau khi thấy điểm. Muốn sửa tiếp theo lỗi hold-out thì bắt đầu vòng đánh giá mới theo §3.2.
- [ ] Đủ điều kiện mới mở PR chuyển release; người kia review. Chưa merge/promotion thì không ghi “đã triển khai chính thức”. Giữ v3/v4 và đường rollback nguyên vẹn.

## 5. File bàn giao và nơi làm việc

Các đường dẫn **v5 bên dưới là đầu ra dự kiến, chưa được tạo bởi PLAN này**. Mỗi file có một người ghi cuối; không chia nhau sửa cùng file.

| Người ghi cuối | File/đường dẫn dự kiến | Bên nhận / mục đích |
|---|---|---|
| A | `outputs/trend/v5/audit/exposure_exclusions.csv`, `protocol.json` | B lấy mẫu; ghi nguồn bài đã xem, tiêu chí và loại trừ |
| B | `outputs/trend/v5/audit/sampling_manifest.json`, `dev_ids.csv`, `holdout_ids.csv` | A kiểm và khóa mẫu trước khi đọc |
| A / B riêng | `outputs/trend/v5/audit/annotations_A_dev.csv`, `annotations_B_dev.csv`; tương tự `_holdout.csv` | Hai lượt chấm, không ghi đè lẫn nhau |
| B | `outputs/trend/v5/audit/adjudicated_dev.csv`, `adjudicated_holdout.csv`, `decisions.jsonl` | A review, ghi quyết định hòa giải và chữ ký xác nhận hai bên |
| A / B riêng | `outputs/trend/v5/audit/findings_cvpr.csv`, `findings_iccv.csv` | Paper ID, lỗi, nhãn đề xuất, bằng chứng, cách sửa và người xác nhận |
| B | `outputs/trend/v5/discovery/` | Embedding văn bản, cụm/hàng xóm và manifest; không có hold-out/test cũ |
| A | `outputs/trend/v5/audit/evaluation.json`, `coverage_by_edition.csv`, `edge_changes.csv` | B đối chiếu điểm và ảnh hưởng của luật |
| B | `outputs/trend/v5/release_check.json`, gói H8 + checksum, `HANDOFF.md` | Tổng hợp đường dẫn, hash, lệnh thực chạy, pass/skip/fail, giới hạn và rollback |

Mỗi bàn giao ghi input snapshot, commit code/config/model, số dòng, hash, lệnh đã chạy, đầu ra và lỗi/skip. Lệnh mới cho v5 chỉ được ghi là “chạy được” sau khi đã triển khai và kiểm tra; không sao chép CLI v4 trỏ vào gói v5 chưa tồn tại.

Các lệnh kiểm thử dự kiến sau khi tạo module tương ứng (chưa chạy trong lúc viết PLAN): `python -m unittest quality.checks.test_topic_coverage src.nlp.test_v5_coverage` do A phụ trách; `python -m unittest src.embed.test_paper_text quality.checks.test_topic_release_v5` do B phụ trách. Bổ sung kiểm thử riêng cho: lấy mẫu replay/loại trừ, span không khớp Unicode, alias đa nghĩa, trạng thái lỗi/thiếu shard, trộn snapshot và chuyển release qua lại. Chạy bằng môi trường Python 3.12 đã cài đủ dependency, không coi lỗi thiếu thư viện hay ca live bị skip là đã kiểm chứng thành công.

## 6. PR và thứ tự phối hợp

1. **A — `nlp/coverage-v5-protocol`:** công cụ lấy mẫu/đánh giá + giao thức; B review. B chạy chọn mẫu và bàn giao khóa C0 trước khi chấm.
2. **B — `embed/paper-discovery-v5`:** embedding văn bản và kiểm loại trừ; A review. Chạy song song với chấm dev, không phụ thuộc code NLP mới.
3. **A — `nlp/coverage-v5-rules`:** từ điển/luật/test từ findings của cả hai; B review. Khóa C2 rồi mới mở hold-out.
4. **A — `nlp/coverage-v5-results`:** H7, điểm và độ phủ; B kiểm. **B — `release/topic-coverage-v5`:** H8/H9/H12, đồng bộ và khôi phục, chỉ trỏ cấu hình mới khi đủ điều kiện C5; A review.

Không gộp thay đổi UI local/PR khác, file người kia đang sửa, raw hoặc gói lịch sử vào các PR này. Không thêm đồng tác giả hay tên công cụ hỗ trợ vào commit/branch/PR. Không cam kết tổng thời gian 90 phút: theo dõi riêng thời gian người chấm, hòa giải, chạy model và kiểm chứng tại mỗi checkpoint.

## 7. Quyết định về lớp “Mảng nghiên cứu tổng quát”

Chỉ xem xét sau C1/C3 nếu nhiều bài có nội dung rõ nhưng không phù hợp các quan hệ chi tiết. A/B ghi số bài và ví dụ, đề xuất phân loại riêng cho cả 1.750 bài bằng model có bằng chứng; không trộn vào `topic_share.csv` chi tiết hoặc sửa schema trong đợt này. Phần đó cần phạm vi và đánh giá riêng, không mặc định được duyệt bởi PLAN này.
