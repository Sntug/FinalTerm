# PLAN — Cải thiện chủ đề, metadata và mạng A/B (rút gọn)

Phiên bản 2.0 — 10/12/2026. Đây là kế hoạch vận hành chuẩn cho đợt cải thiện hiện tại, theo yêu cầu rút gọn của người dùng; thay các cổng thao tác C1–C5 của bản 1.0 trong đợt này. Không sửa đề, điểm lịch sử, raw, protocol C0 hay manifest đã khóa. Trạng thái thực tế ở §7; bảng phân công không tự xác nhận công việc đã hoàn tất.

**Mục tiêu:** cải thiện 644/1.750 bài chưa có nhãn của v4; bổ sung metadata CVPR2026; tính lại mạng đúng dữ liệu. Precision quan hệ khoảng 90% là mục tiêu chính; coverage và recall được báo riêng. Công nghệ tiếp tục dùng Python 3.12, NLP hiện có, CSV/JSON, Neo4j và Streamlit.

**Thiết kế:** dùng bản A duyệt có hỗ trợ và bản B đã nộp để tạo reference dev có hòa giải; sửa NLP trên dev; kiểm một lượt ứng viên trên mẫu giữ riêng; đồng bộ đồ thị/app sau cải thiện metadata. A tự triển khai phần sở hữu của A, B tự triển khai phần B; không cần thêm tầng duyệt cho từng tác vụ nhỏ.

## 1. Nền và phạm vi

- App mặc định v4: 1.106/1.750 bài có nhãn Task/Method/Dataset, 644/1.750 chưa có; mỗi kỳ 350 bài. Không diễn giải chưa có nhãn thành không có nội dung nghiên cứu.
- CVPR2026: có tác giả định danh trên 178/350 bài, có tổ chức trên 153/350. Đây là độ phủ có ít nhất một liên kết, chưa chứng minh đầy đủ mọi tác giả/tổ chức.
- Mạng hiện có 6.555 tác giả, 751 thành phần; LCC 1.959 tác giả; 1.940.829/21.480.735 cặp có đường đi (9,04%). Các số này phải được đo lại sau thay đổi đầu vào.
- Giữ Task/Method/Dataset; STUDIES_TASK/USES_METHOD/EVALUATED_ON; offset trên title/abstract đã khóa. Giữ chính sách phiên bản dataset đã thống nhất.
- A giữ phần collect/clean/metadata CVPR, NLP, gold, trend và config/a_*. B giữ embed, graph, analysis, RAG, app/lib và config/b_* theo CODEOWNERS. B có thể tìm nguồn CVPR để A nhập, không cùng sửa file của A.

## 2. Các bước được giảm và các kiểm tra vẫn giữ

| Trước đây | Cách làm đợt này |
|---|---|
| A/B đọc lại toàn bộ mọi dòng và mọi bài ở mọi vòng | Dùng lại bản đã nộp. Chấp nhận theo lô phần cùng quyết định; tập trung bất đồng, các ca bị chặn và khái niệm ngoài từ điển cần đưa vào bản mới. |
| Đòi A chấm lại 420 dòng để có đủ xác nhận cá nhân | Giữ duyệt theo lô có hỗ trợ. Không bắt làm lại, không đổi lịch sử nguồn model thành chấm tay độc lập. |
| Cấp ID/giải quyết hết mọi đề xuất null trước sửa NLP | Chỉ ánh xạ/cấp ID cho thực thể thật sự chọn đưa vào từ điển ứng viên; còn lại giữ null, tên, loại và bằng chứng ở backlog. |
| Nhiều receipt, ký từng bước, replay toàn bộ C0 cho mỗi bàn giao | Một HANDOFF, một manifest checksum và commit/config của ứng viên; kiểm gói lúc nhận, chỉ kiểm lại khi đầu vào thay đổi. |
| Hai người chấm đầy đủ cả 50 hold-out rồi mới làm gì tiếp | Sau khóa ứng viên, A chấm chính 30 CVPR, B 20 ICCV; mỗi người đọc chéo 5 bài chọn trước bằng seed, cộng các ca chưa chắc. Giữ rõ phạm vi một lượt chính + kiểm chéo một phần. |
| Bắt mọi cận dưới CI vượt 90%, mọi kỳ tăng và mọi điều kiện mới cho đi tiếp | Dùng precision điểm trên mẫu; báo n, số đúng/sai/chưa rõ và CI nếu có. Mỗi kỳ báo x/350; kỳ giảm thì xem nhanh nguyên nhân, không tự chặn toàn bộ nếu là bỏ cạnh sai có bằng chứng. |
| Thế giới nhỏ phải cho kết luận dương | Đánh giá đúng dữ liệu sau bổ sung. Kết luận âm vẫn được báo; không gán trạng thái đã chứng minh tính chất nếu chưa có bằng chứng. |

Vẫn kiểm: không trộn snapshot, không trùng/thiếu Paper ID, nhãn có trích dẫn đúng, ID đúng hoặc null, liên kết tác giả/tổ chức có nguồn. Chỉ chạy test đúng phần thay đổi và một lượt smoke cuối; không lặp toàn bộ khi không có thay đổi mới. Embedding và dọn tài liệu không chặn sửa NLP.

Chưa mở nội dung/nhãn/dự đoán hold-out. Chỉ mở sau khi có một commit ứng viên cùng từ điển/config đã chốt. Nếu đã dùng kết quả hold-out để sửa tiếp, ghi mẫu đã dùng cho phát triển; không gọi lần chấm lại là kiểm độc lập. Không thay mẫu theo đầu ra.

## 3. A gửi gì để B hòa giải dev ngay

Gói chuẩn bị riêng tại `.venv-a4/c1_A_model_review/handoff_A_for_B_v1/`, ZIP cùng tên. Chưa gửi, push hay đưa nhãn vào Git. Bộ trắng `outputs/trend/v5/audit/c1_dev_A/` giữ nguyên.

| File trong gói | Nội dung / cách B dùng |
|---|---|
| `annotations_A_dev.csv` và `.jsonl` | 445 dòng sau gộp ca 3: 439 accept, 6 reject; 26 lựa chọn riêng, 419 dòng nguồn model được A duyệt theo lô. Không đổi source để qua validator gold. |
| `review_status_A_dev.jsonl` | Đủ 100 bài dev; đã có lựa chọn cho đề xuất hiện có, không tự khai đã đọc đầy đủ từng bài. |
| `findings_cvpr.csv` | 60 bài; đối chiếu máy với v4, số quan hệ A chấp nhận có/không trong v4 và các ứng viên thiếu từ điển. Chưa coi là lỗi đã được A/B xác nhận. |
| `findings_cvpr_candidates.csv` | 134 ứng viên chi tiết với span/hash; provenance giữ file A trước đối chiếu. |
| `comparison_summary.json`, `known_agreements.csv`, `adjudication_queue.csv` | So với bản B commit 0d395fc8; giúp B tập trung chỗ khác nhau. Trùng tên null chỉ là ứng viên, chưa tự gộp thực thể. |
| `evidence_A_dev.jsonl`, `decision_log_26.jsonl`, `approval_receipt.json` | Giữ 497 bằng chứng, quyết định 26 ca và căn cứ duyệt theo lô. |
| `HANDOFF.md`, `package_manifest.json` | Phạm vi có hỗ trợ, số dòng, checksum và yêu cầu trả lại. |

B lấy nhãn A làm bản làm việc hỗn hợp human/model, không chạy `validate_annotations` cho toàn bộ rồi đổi source khi bị từ chối. Validator gold hiện nhận source=human; nó không phải điều kiện nhập bản làm việc này. B giữ nhãn gốc, ghi reference dev là **assisted_adjudicated_dev**, không gọi hai lượt chấm tay độc lập.

- [ ] **B:** tiếp nhận 133 quan hệ known-ID cùng accept như một nhóm đồng thuận để xác nhận theo lô; xem 61 A-only và 22 B-only theo bằng chứng. Chỉ khác sự hiện diện không tự đồng nghĩa một bên sai.
- [ ] **A/B:** chốt các bất đồng quan trọng, nhất là sử dụng/tấn công, nền/baseline, training/evaluation và alias dataset. Ca 3 là một quan hệ SSM với hai proposal ID, không thêm cạnh lần hai.
- [ ] **A/B:** rà các null sẽ ánh xạ vào nhãn chuẩn hoặc đưa vào từ điển mới. 245 null accept của A không tự thành 245 ID mới; tên mô hình/phương pháp riêng một bài có thể giữ ở backlog, chưa đưa vào bảng trend chính.
- [ ] **B:** trả `adjudicated_dev.csv`, `decisions.jsonl` và `remaining_dev_issues.csv` (kể cả rỗng). Quyết định có nhãn cuối, bằng chứng, nguồn A/B, người thực sự xác nhận và tên profile có hỗ trợ. Nhãn vắng một phía được xử lý/hoãn có lý do, không tự loại khỏi reference.
- [ ] **A:** đọc phần bất đồng đã chốt, cập nhật từ điển/alias và danh sách sửa. Ca chưa thống nhất không chặn nhóm sửa độc lập; báo số còn lại, không dùng chúng để làm đẹp điểm.

## 4. Phân chia và thứ tự thực hiện

| Đợt | A làm | B làm | Đầu ra đủ để đi tiếp |
|---|---|---|---|
| 1 — Chủ đề trước | Bàn giao gói A; trả lời bất đồng; đối chiếu findings CVPR | Hòa giải dev, ghép findings ICCV; gửi một danh sách sửa có bằng chứng | Reference dev có hỗ trợ + decisions + backlog, chưa cần đóng hết null |
| 2 — NLP | Tạo `config/a_trend_dictionary_v5.json`, `config/a_h7_v5_release.json`, `src/nlp/v5_coverage.py`; ưu tiên alias/task bị bỏ sót và guard sai; thêm test dương/âm cho nhóm luật đổi | Review một lượt phần đổi và chạy trên 40 dev ICCV; xử lý guard discovery thuộc B nếu còn dùng discovery | Một ứng viên + kết quả 60 CVPR/40 ICCV, giữ v4 để so |
| 2 song song — Metadata | Giữ nguyên 350 ID CVPR2026. Truy nguồn cho 172 bài thiếu Author/197 thiếu tổ chức, nhập phần có chứng cứ vào snapshot kế tiếp; ưu tiên định danh trước affiliation | Hỗ trợ tìm nguồn theo danh sách A khi rảnh; chuẩn bị cấu hình H8/H9 mới, không suy cạnh hoặc gộp người theo tên | Bảng trước/sau x/350 và thay đổi có nguồn; phần thiếu vẫn unknown |
| 3 — Kiểm ứng viên | Chốt một commit/từ điển/config, sau đó mới chấm chính 30 CVPR hold-out | Chấm chính 20 ICCV, mỗi người kiểm chéo 5 bài và ca chưa chắc; đối chiếu precision/recall theo phạm vi đã chấm | Một bảng đúng/sai/chưa rõ, scope/nguồn rõ; chưa cần cận dưới CI >90% |
| 4 — Graph/SNA | Giao H7 và metadata mới; kiểm số bài, nhãn chủ đề và bảng trend | Dựng snapshot H8 mới; tính lại H9/PageRank/cộng đồng/k-core/khoảng cách từ đầu vì metadata thay đổi | Graph đúng ID/endpoint và số đếm; kết luận small-world có phạm vi rõ |
| 5 — Đồng bộ | Tính lại H10a/H10b, xem các kỳ giảm bất thường | Cùng snapshot cho app/RAG; chạy lại 20 câu có sẵn, kiểm tay câu sai/thiếu nguồn và một lượt demo | Bảng số liệu, app và báo cáo cùng phiên bản; ghi rõ phần chưa đạt |

Vì A có cả NLP và metadata, ưu tiên xử lý hòa giải/NLP trước; lượt tải metadata có thể chạy nền, phần nhập dữ liệu làm theo lô. Không hứa hai phần dùng cùng người đều hoàn tất song song hoàn toàn.

Mốc metadata định hướng (không phải điều kiện cứng): thử nâng tác giả định danh CVPR2026 lên khoảng 80%, tổ chức khoảng 70%; nếu nguồn không đủ thì báo mức thật và dừng ở phần có chứng cứ. Có ít nhất một tác giả không được diễn giải là đủ mọi tác giả. Không thay bài thiếu hoặc gán tổ chức hiện tại cho bài cũ.

## 5. Đo chất lượng và quyết định dùng bản mới

- Mục tiêu chính: **precision quan hệ >=90% trên mẫu kiểm thực tế**. Trên 90% chỉ được viết khi số đo thực sự >90%; đó chưa phải chứng minh toàn bộ graph >90%.
- Đề xuất dung sai cho đợt gấp: **88% đến dưới 90%** được giữ làm bản demo/candidate có ghi giới hạn; dưới 88% thì ưu tiên sửa FP lớn và kiểm lại phạm vi sửa, không gọi là đạt mục tiêu 90%. Đây là quy ước vận hành mới, không sửa tiêu chí của đề.
- Precision kiểm bảo thủ = đúng / (đúng + sai + chưa rõ). Báo mẫu số, cách chọn mẫu và từng quan hệ; Dataset ít mẫu phải ghi cỡ mẫu. Nếu lấy cân bằng tầng thì chỉ gọi điểm mẫu, không suy thành precision toàn quần thể.
- Recall/F1 chỉ tính nơi reference đã được rà đầy đủ cho cùng phạm vi title+abstract; nếu mới xác nhận đề xuất thì ghi chưa đo đủ recall. Có thể dùng reference dev có hỗ trợ để chẩn đoán, ghi đúng provenance.
- Coverage: báo có nhãn/chưa có nhãn trên 1.750 và từng kỳ /350; mục tiêu giảm 644, không yêu cầu 100% mọi bài có một nhãn. ID null và nhãn quá riêng giữ riêng để không tăng độ phủ bằng tên bất kỳ.
- Dùng lại 50 hold-out đã khóa; một lượt chấm chính, đọc chéo một phần như §2. Báo đúng mức độc lập; không tự đánh dấu confirmed_by=[A,B] cho bài chỉ một người đọc.
- Các CLI/evaluator gold cũ vẫn giữ schema/cổng cũ. Nếu cần đo theo profile rút gọn, A tạo bảng tính/script chẩn đoán riêng có `evaluation_profile=practical_v2`, n và provenance; không giả tracking để chạy qua cổng cũ. Chế độ practical chưa được triển khai bởi tài liệu này.

Small-world: B chạy lại khoảng cách/component đúng graph; bắt đầu 5 mạng tham chiếu giữ dãy bậc với seed cố định, thêm lượt nếu kết quả sát ranh. Báo LCC share, reachable pairs, L, C, L_rand, sigma và phạm vi; ngưỡng 1,5/50% cũ là quy ước nhóm, không biến thành định lý. Nếu chưa có bằng chứng thì ghi kết luận âm. Không hạ ngưỡng sau xem kết quả để tạo kết luận dương.

## 6. File/code liên quan và kiểm gọn

- A NLP: giữ `src/nlp/v4_experimental.py` tương thích; code mới `src/nlp/v5_coverage.py`, test `src/nlp/test_v5_coverage.py`, hai config v5 ở §4. Kiểm các ca luật đổi và ca âm baseline/attack/training; không hardcode paper ID.
- A metadata: tái sử dụng `src/metadata/`, `src/clean/resolution.py`, `src/clean/h5_coverage.py` và collector CVPR. Đầu ra mới tách snapshot, không ghi vào manifest H5/v4 đã khóa. Kiểm đúng byline/Work và provenance phần thay đổi.
- B: `src/graph/`, `src/analysis/sna.py`, `src/rag/`, config/b_* và app/lib theo chủ sở hữu. Chạy lại SNA khi metadata thay đổi; không reuse H9 từ input cũ.
- Test sẵn có có thể chạy đúng phạm vi: `python -m unittest quality.checks.test_topic_coverage quality.checks.test_topic_coverage_kit`, `python -m unittest quality.checks.test_a5_metadata`, `python -m unittest src.graph.test_snapshot src.analysis.test_sna`, `python -m unittest src.rag.test_rag`. Dùng môi trường đủ dependency; thiếu dependency/skip được ghi rõ, không biến thành pass. Test module v5 chỉ chạy sau khi tạo; chưa có lệnh practical được xác nhận chạy.
- Một HANDOFF cuối gồm: commit, đường dẫn snapshot/config, checksum gói, bảng kết quả, lệnh đã chạy và giới hạn. Một lượt review phần đổi + smoke cùng snapshot đủ cho đợt này; không yêu cầu ký lại từng file hay benchmark mọi thuật toán nhiều máy.
- Chưa tự chuyển app mặc định/publish. Chọn bản dùng sau khi có kết quả thực, giữ rollback v4. Trường hợp gần 90% giữ nhãn demo/candidate và công khai giới hạn.

## 7. Trạng thái và lịch sử

Bàn giao dữ liệu 11/12/2026: đã xuất H7 v5 đủ 1.750 bài từ luật C2 giữ nguyên, 1.319 có quan hệ / 431 chưa có, 2.374 cạnh. H7 bind metadata CVPR2026 r2; cả thư mục metadata và 172 raw phụ thuộc được bàn giao qua Git/ZIP. Hướng dẫn hiện hành cho B: [A_V5_DATA_FOR_B.md](../handoff/a/v5/A_V5_DATA_FOR_B.md). Chưa chuyển active release hoặc đánh dấu Graph/SNA/App mới hoàn tất.

Ngày 11/12/2026: người dùng đã chốt ứng viên `fb00a3f1` theo quy trình rút gọn. A đã chấm riêng 30 CVPR hold-out bằng một lượt có hỗ trợ, khóa nhãn trước replay: 149 accept, 12 reject, 4 uncertain; precision bảo thủ v5 21/23, recall theo reference có ID 21/64. B tự làm 20 ICCV; chưa có điểm toàn 50 bài. Xem [C3 A](C3_HOLDOUT_A.md) để dùng đúng nguồn/mẫu số và ba ca quan trọng; không sửa NLP đã khóa hoặc mở nhãn B.

Đã nhận và kiểm bàn giao dev B commit `5b09bf6a`: 484 dòng = 448 accept, 35 reject, 1 uncertain (P37 VLM). A đã tạo ứng viên NLP v5 và chạy lại đúng 100 dev: 172/174 dự đoán khớp reference có hỗ trợ, recall chẩn đoán 172/266; bài có quan hệ 50→83/100. Chi tiết, giới hạn và phần B cần review ở [C2 NLP dev](C2_NLP_V5_DEV.md). Ứng viên review ở nhánh `nlp/coverage-v5-c2`; chưa phát hành H7 v5 hoặc mở hold-out.

A đã xuất metadata CVPR2026 ứng viên tại `data/processed/cvpr2026/h5_metadata_v2_r2/`: bài có tác giả 178→319/350, có tổ chức 153→285/350; hồ sơ metadata được bàn giao riêng, ngoài phạm vi nhánh C2. Gói metadata được bàn giao riêng cùng nguồn/raw cần thiết theo hồ sơ dữ liệu v5. Theo bàn giao mới nhất của người dùng, B đã đổi đường dẫn metadata; A chưa chạy H8 để kiểm cấu hình mới. Chưa dựng graph/H9 mới hay kết luận small-world mới.

Bản 1.0 ngày 10/12 đặt quy trình đầy đủ C0–C5, đọc chéo toàn bộ và cổng trọng số/CI nghiêm. Phiên bản 2.0 rút gọn theo chỉ đạo hiện tại, giữ nguyên lịch sử Git và các artifact khóa. `docs/PLAN_trend_app.md` và SPEC vẫn là tài liệu nền của dự án; phần vận hành đợt này theo tài liệu này, phần chưa đo không được ghi đạt.
