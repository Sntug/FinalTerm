# Đối chiếu quyết định SPEC — phần A

Ngày rà: **05/12/2026**. Nguồn chuẩn: [SPEC §3](SPEC_trend_app.md#3-quyết-định-kỹ-thuật), [PLAN §2](PLAN_trend_app.md#2-quyền-sở-hữu-thư-mục), main `400887c71b583cac3eb79b6d3ffb34a6499a5f49` sau merge PR 39. Đây là đối chiếu kỹ thuật theo yêu cầu A, không ghi nhận xác nhận mới của B/giảng viên và không đổi trạng thái tài liệu chung.

## Kết luận theo quyết định

“Có bằng chứng kỹ thuật” nghĩa là nguồn/đầu ra tương ứng đã tồn tại và vượt kiểm nêu bên dưới; không đồng nghĩa mọi yêu cầu chất lượng hoặc nghiệm thu nhóm đã đạt.

| ID / ranh giới phần A | Bằng chứng hiện hành | Kết luận và phần còn lại |
|---|---|---|
| D1–D2: kỳ, chọn mẫu, khóa danh sách | Năm lock trong `config/trend_metrics.json`; H10a verify phát lại listing, seed/rank, tập ID/URL và hash H3. H4 check đủ 100 ID, R0 check 25/75 test; mỗi kỳ 350 bài | Có bằng chứng kỹ thuật cho 5 kỳ và mẫu cố định. Không loại kỳ, đổi seed, thay bài thiếu metadata hoặc chọn lại 25 test sau khi xem đầu ra. B/nhóm cập nhật trạng thái SPEC chung bằng nguồn này |
| D3: v3 dùng chung và không khai thác từ test | [Freeze H7](../config/a_h7_freeze_v1.json) ghim nội dung từ điển còn tên `draft`, SHA256 `80048b6cc603551dc37c3713e46a88a06eb6ce288f1f0d15f6cc1f79229dce78`; catalog 137 ID, H8 có 121 topic accepted | Có bằng chứng cấu hình đã khóa. Không đổi tên/path, bổ sung alias hoặc ép ID để cải thiện điểm test. R4 độc lập là vấn đề riêng, không tự suy từ freeze rằng gold đã độc lập |
| D4: ID/alias/provenance và tác giả/tổ chức demo | Registry, alias map, field provenance, needs-review của H8; affiliation theo bài trong Q1/Q3; [coverage 5 kỳ](../outputs/trend/quality/r7_a_sections_v1/coverage.csv), audit Author/Institution trong [mục chất lượng A](../report/trend/sections/a_quality.tex) | Đã có triển khai và audit theo phạm vi khai. Chưa đủ bằng chứng kiểm tay đúng các danh tính xuất hiện trên tuyến demo. A/B cần kiểm chúng trong C3 và lưu nguồn/lỗi; audit 30 nút chung không thay kiểm danh tính demo. Chưa đề nghị chốt D4 hoàn tất |
| D5: tương thích schema/project mới | [R1](../outputs/trend/snapshot_check.json) khóa `mxh_cv_trend`, H7 thật; [manifest H8](../data/processed/mxh_cv_trend/graph/snapshot_manifest.json) có 8 nhãn/10 loại quan hệ; bộ nạp H10a kiểm toàn vẹn, H7→H8 và content hash | Có bằng chứng kỹ thuật cho interface A với project/venue mới, không cần đổi schema. Receipt đã lưu ghi đủ điều kiện khóa; lượt này không import DB hoặc chứng nhận lại server đang chạy. Chất lượng ID/quan hệ không được suy từ contract pass |
| D6: phần hiển thị A và tiêu thụ H12 của B | Trang 2a có đồ thị con, link bài và top-5 từ [similar_topics.csv](../outputs/trend/embed/similar_topics.csv); [cấu hình trang A](../config/a_pages_v1.json) ghim H8/H9/H12. [Hình UMAP A](../report/trend/figures/a_topic_umap.pdf) và [manifest hình](../outputs/trend/quality/r7_a_sections_v1/umap_figure.json) dùng nguyên 121 tọa độ H12 | Phần báo cáo/hình A đã merge PR 39; không chạy lại FastRP/UMAP. Hình trong báo cáo đáp ứng cách cắt phạm vi PLAN §8; vẫn giữ top-5 trong app. Cần C3 chung xác nhận thao tác; không xác nhận thay thuật toán/phần B |
| D7–D8: trang 1/2a và các bảng cùng snapshot | H10a/H10b/H11 verify cùng H8; [hồ sơ browser tích hợp](../outputs/trend/rag_a_release/manifest.json) đã lưu kiểm trang/context/demo | Có triển khai và bằng chứng tự động trước đó cho phần A. Lượt này chỉ chạy kiểm file, không chạy browser/Neo4j. SNA/DB/shell thuộc B; không kết luận toàn stack hay C3 chung đã nghiệm thu |
| D9: cấu hình NLP A thực chạy | [Inference khóa](../config/a_slm_inference_v1.json), [manifest H7](../data/processed/mxh_cv_trend/nlp/snapshot_manifest.json), R1 ghi `qwen3:4b`, digest `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`, `think=false` | SPEC đã chốt 8B và dự phòng 4B. H7 thực dùng nhánh 4B; phải giữ phân biệt pilot/model lựa chọn với runtime thực chạy. Không kéo model, đổi prompt/digest hoặc inference lại. Không thay quyết định D9 chung |
| D10–D11: câu A và giao diện tiêu thụ RAG | [Bộ A và hướng dẫn](RAG_QUESTIONS_A.md), [receipt 20 câu](../outputs/trend/rag_20_check/receipt.json): 10 A + 10 B, 20/20 tự động; `slm_enabled=false`, `model_calls=0`, `human_review_complete=false` | Phần định nghĩa câu/oracle và tích hợp A đã có; không tính 10 ca H11 thay bộ câu RAG. Chấm tay nguồn, kiểm thực dùng SLM và latency riêng thuộc B/nhóm còn thiếu. Global/vector là mở rộng, không yêu cầu A triển khai để chốt phần lõi |

## Các điều kiện không được “chốt” bằng sửa tài liệu

- **R3/R4/R5:** có điểm thật theo `user_authorized_assisted_audit`, nhưng `strict_official_AB_complete=false`, `project_quality_claim=false`. Theo [đính chính provenance](../outputs/trend/quality/r7_a_sections_v1/provenance_correction.json), nhãn B có bản nháp model; A có 289/289 nhãn/ghi chú trùng bản hỗ trợ dù tự khai độc lập. Chưa có cơ sở coi hai lượt gán độc lập. Xác nhận cuối không biến nhãn hỗ trợ thành gold độc lập; giữ hồ sơ cũ và công bố giới hạn theo [R5_EVALUATION.md](R5_EVALUATION.md).
- **Cỡ mẫu và ID:** điểm test chỉ trên 25/75 bài; RE ánh xạ 71/200 mention thành 46 khóa gold. Không mở thêm 50 bài để hoàn thiện tài liệu hoặc tự tạo ID. P_graph/P_NLP có trọng số và Wilson từng loại, không có CI 95% chung hay chứng minh toàn dự án >90%.
- **Ngưỡng H10a:** `trend_metrics.json` hiện thực hóa ngày 02/12 từ SPEC/PLAN, không phải file đã khóa từ C0; giới hạn này đã ghi trong [H10A_TREND.md](H10A_TREND.md). Không chỉnh ngưỡng khi không có chủ đề tăng/mới nổi.
- **Thẩm quyền bên ngoài:** cách giảng viên chấp nhận diễn giải >90%, phạm vi dùng lại đề tài cũ, yêu cầu biểu diễn đồ thị và mốc nộp không được tự xác nhận bằng kiểm code. Chỉ ghi có minh chứng khi nhóm cung cấp xác nhận thực tế.

## Đề nghị cập nhật SPEC chung cho B/nhóm

1. Đối chiếu D1–D3/D5 với bằng chứng kỹ thuật trên; ghi riêng phần triển khai và phần duyệt chung, không đổi đồng loạt các ô vàng thành hoàn tất.
2. D4, D6–D8 và D10–D11 giữ rõ phần còn cần C3/kiểm danh tính/nguồn RAG; không đòi thêm thuật toán UMAP hoặc thêm tính năng mở rộng khi dữ liệu và hình đã có.
3. §0.1 hàng 3/4a/5b và §4.4 dòng “Gold test: Chưa gán nhãn” cần thay mô tả cũ bằng kết quả R5/R6 cùng giới hạn. Không đổi thành “Đạt” tuyệt đối: chất lượng, nguồn nhãn và xác nhận giảng viên vẫn có giới hạn. A cung cấp số, B/nhóm sửa bảng chung.
4. Bảng nghiệm thu cuối nên có: yêu cầu, snapshot/đầu ra, số đo có mẫu số, mức kiểm (file/tự động/live/kiểm tay), giới hạn, người xác nhận thực tế. PR merge không tự là bằng chứng đã đọc độc lập hay chạy C3.

## Kiểm trong lượt rà này

[RUN_A.md](RUN_A.md) là đường chạy A hiện hành. Đã chạy chỉ đọc: `src.gold --check`, `src.gold.test_subset --check`, `src.trend verify`, `src.trend.leaders verify`, `src.trend.query_check verify`; **5/5 đạt**. H10b có 6.574 hàng; H11 có 10 ca tham chiếu. Không gọi model, chấm lại R5, chạy UI/browser, mở Neo4j hoặc chạy thuật toán B.

Bằng chứng: [verification.json](../outputs/trend/quality/run_a_spec_review_v1/verification.json). SPEC/PLAN chung, phần B, schema, raw, manifest khóa và các gói lịch sử không được sửa trong lượt này.
