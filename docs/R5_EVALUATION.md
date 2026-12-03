# R5 — công cụ đánh giá sau hòa giải

## Phạm vi và trạng thái

Công cụ ở `src/gold/r5.py` tính NER/RE trên đúng 25 abstract test đã khóa, so T1_v3 với H7 đã xuất; tổng hợp audit H8 thành P_graph/P_NLP và chất lượng định danh nút. Chính sách nguồn/thước đo ở `config/a_r5_evaluation_v1.json`.

Ngày 03/12/2026 đã chấm dữ liệu thật theo chỉ đạo mới của người dùng: trợ lý tự rà soát và xác nhận audit cuối, không yêu cầu thêm xác nhận B. Lần chạy có `scope=user_authorized_assisted_audit`, `actual_project_scored=true`, `project_quality_claim=false`, `strict_official_AB_complete=false`; cổng A/B chuẩn và code/config/schema khóa giữ nguyên. Đây là ngoại lệ quy trình được ghi trước đọc dự đoán, không phải chứng từ B xác nhận cuối.

Hồ sơ, receipt, lệnh tái lập và giới hạn tại [R3 delegated review](../outputs/trend/quality/r3_delegated_7ec03585_v1/README.md); số liệu đầy đủ tại [R5 delegated result](../outputs/trend/quality/r5_delegated_7ec03585_v1/result.json). H7 NER F1 61,69%, RE có ID F1 31,58%; coverage gold RE 71/200 mention. Audit 195 primary có P_graph=98,350229% và P_NLP=94,326711% theo N_t; nút 29/30 đúng. Không kết luận toàn dự án đạt >90%. Phiếu chấm gốc, gold dev, H7/H8, từ điển và cấu hình NLP giữ nguyên; không sửa luật/ngưỡng theo test.

Các điều kiện A/B chuẩn bên dưới vẫn áp dụng cho lệnh `src.gold.r5 score`. Lịch sử trước lần chạy này chỉ có fixture tổng hợp, được giữ tại `outputs/trend/r5_fixture_v1/`.

## Chạy ngay bằng fixture

Từ gốc repo, Python 3.12; kiểm adapter T1 cần spaCy 3.8.18 trong môi trường NLP hiện có. Không cài hoặc đổi thư viện môi trường đã khóa.

```sh
python -B -m unittest -q src.gold.test_r5
python -B -m src.gold.r5 fixture --out outputs/trend/r5_fixture_v1
# Chạy lại cùng lệnh phải khớp từng byte; khác nội dung sẽ từ chối ghi đè.
python -B -m src.gold.r5 fixture --out outputs/trend/r5_fixture_v1
```

Fixture chứa 25 bài giả, 5 kỳ × 5 bài, Unicode emoji, bài không có nhãn, khái niệm chưa có ID, hai span cùng ID, lỗi cố ý và bất đồng đã hòa giải. Không đọc nhãn/abstract/dự đoán dự án, không gọi SLM. Test adapter T1 chỉ dùng từ điển và abstract giả.

Kết quả fixture có `scope=fixture_not_project_quality`, `actual_project_scored=false`, `project_quality_claim=false`. NER giả: TP/FP/FN = 3/2/2; RE giả có ID: 2/1/1; audit giả: 8 cạnh primary + 1 cross, P_graph=0.955 và P_NLP=0.55. **Các số này chỉ là đáp án kiểm công cụ.** Kết quả và hash nằm trong `outputs/trend/r5_fixture_v1/`; bằng chứng kiểm thử ở `outputs/trend/r5_tool_release/`.

## Cổng chạy chuẩn A/B

1. A/B hoàn tất độc lập đủ 25/25 bài mỗi người, gồm `completed_empty` cho bài đã đọc nhưng không có nhãn. Giữ riêng CSV nhãn và tracking gốc của từng người. `manual_independent` chỉ dùng khi đúng quy trình thực tế; nhãn có hỗ trợ không được đổi tên nguồn để vượt cổng.
2. Hòa giải thành hai file mới: nhãn 14 cột và tracking 10 cột theo [TEST_ANNOTATION.md](TEST_ANNOTATION.md). Nhãn cuối dùng `annotator=A|B`, `annotation_origin=manual_adjudicated`; tracking dùng `annotator=A|B`. Không ghi vào `data/gold/adjudicated.csv` vì đó là dev. Không tạo ID/alias mới: giữ rỗng `entity_id` cho khái niệm chưa có trong từ điển khóa.
3. Ghi log JSON theo mẫu dưới. Mỗi span bất đồng, span thêm/bỏ và mọi thay đổi trên nhãn A/B đã đồng thuận phải có quyết định, lý do và xác nhận A/B. Nhãn gốc được giữ lại để tính agreement.
4. Hoàn tất toàn bộ primary/cross/node audit, hòa giải bất đồng bằng các slot đã khóa theo [QUALITY_PLAN_A.md](QUALITY_PLAN_A.md). Giữ đủ cỡ mẫu và trường bất biến tại commit `84e2c50a39b9a16770b8aa5f95c8ac6b0130d840`.
5. Sao chép `config/a_r5_receipt_template.json` thành receipt riêng, điền đường dẫn tương đối repo, SHA256 từng file, tên người xác nhận và thời gian ISO 8601 có timezone. Template cố ý để `pending`/`false`/rỗng. Chỉ điền `completed`, `confirmed`, `complete` khi con người thực sự xác nhận.

Receipt yêu cầu hai lượt độc lập đã niêm phong; thời điểm hòa giải sau cả hai lượt; xác nhận A/B sau hòa giải. Audit có xác nhận riêng, hash 3 phiếu hiện hành và hash manifest mẫu. Không tự điền xác nhận cho người khác. Đây là chứng từ quy trình có kiểm hash, không phải chữ ký mật mã hay bằng chứng công cụ tự xác minh được việc đọc độc lập.

Khi tất cả điều kiện thực sự hoàn tất mới chạy:

```sh
python -B -m src.gold.r5 score --receipt outputs/trend/quality/r5_receipt.json --out outputs/trend/quality/r5_final
```

Cổng kiểm toàn bộ khai báo trước khi đọc các nhãn/abstract/dự đoán được tham chiếu. Sau đó kiểm hash, schema, tracking 25/25, binding text/span, từ điển, log hòa giải và audit đã khóa. Thiếu điều kiện sẽ dừng, không xuất điểm hoặc kết quả một phần. Công cụ dùng lại `trend_summary.verify/aggregate` ở chế độ chỉ đọc; không gọi CLI ghi vào thư mục phiếu cũ. Không sửa manifest/phiếu trắng lịch sử để vượt kiểm tra.

## Log hòa giải nhãn test

File là mảng JSON, mỗi phần tử có các khóa dưới đây. Khóa span là `(paper_id, text_version_id, start_char, end_char, entity_type)`; đổi loại/span cần quyết định cho cả khóa bỏ và khóa thêm. Ví dụ cấu trúc, không phải nhãn thật:

```json
{
  "paper_id": "<ID trong 25 test>",
  "text_version_id": "<phiên bản đã khóa>",
  "start_char": "12",
  "end_char": "18",
  "entity_type": "Method",
  "final_status": "included",
  "final_label_sha256": "<hash nhãn cuối>",
  "notes": "<bằng chứng và lý do giải quyết>",
  "adjudicator": "<người hòa giải>",
  "confirmed_by": "A|B",
  "reviewed_at": "<thời gian có timezone>"
}
```

`final_status` là `included` hoặc `excluded`; trường hash rỗng khi loại. Khi giữ nhãn, lấy hash bằng `src.gold.r5_metrics.label_sha(row)` trên dòng CSV cuối. Hàm hash UTF-8 JSON canonical (sort keys, indent=2, newline cuối), giá trị các cột dạng chuỗi, bỏ `annotator` và `annotation_origin`. Không tự viết thuật toán hash khác. Thời gian quyết định nằm giữa hai lượt độc lập đã niêm phong và thời điểm chốt hòa giải. Log thừa, trùng, thiếu hoặc không khớp nhãn cuối đều bị chặn.

## Cách đọc kết quả và giới hạn

- NER: khớp chính xác bài, phiên bản text, span Unicode `[start,end)`, loại Task/Method/Dataset; micro và từng loại, TP/FP/FN, P/R/F1. Bao gồm nhãn chưa có ID.
- RE: khớp tập `(paper_id, relation_type, entity_id)`; lặp nhiều mention cùng quan hệ chỉ tính một lần. `RE_known_ID` theo cùng chính sách dev; `RE_coverage` báo đủ số mention quan hệ, số có/không ID, tỷ lệ và các dòng chưa có ID. Khi còn nhãn không ID, recall/F1 này có điều kiện trên phần có ID, không phải recall toàn bộ khái niệm.
- Mẫu số rỗng dùng 0 như bộ đánh giá dev, kèm cờ `precision_defined`/`recall_defined`; không diễn giải 0 đó như phép đo có support.
- Agreement trước hòa giải: span-F1 A/B riêng. Cohen κ là **phân loại có/không concept** trên danh sách cố định 25 bài × toàn bộ ID từ điển khóa, không phải κ của span/type. Không lấy union nhãn hay dự đoán làm danh sách ứng viên; báo số dương, số ứng viên và nhãn chưa có ID. Nhiều ô âm có thể ảnh hưởng κ; expected agreement=1 thì κ=null. Định nghĩa thao tác này được ghi ở mốc R5, không tuyên bố đã đăng ký trước khi R4 bắt đầu.
- Audit: P_graph/P_NLP dùng trọng số N_t của H8 thật; cross chỉ hòa giải; unverifiable vẫn trong mẫu số và không tính đúng. Wilson 95% riêng từng loại, không có CI 95% gộp. Audit nút báo riêng Author/Institution, không đại diện mọi loại nút.
- Baseline thật là T1_v3 với `blank` và spaCy 3.8.18, kiểm hash code khóa rồi chạy trên cùng 25 abstract. H7 dùng cache sidecar đúng manifest, không gọi lại SLM. Để xác minh toàn vẹn sidecar, công cụ đọc/hash file 1.750 bài rồi chỉ chọn 25 ID để kiểm span/chấm; không chấm 50 bài held-out còn lại hay đọc raw của chúng.

Output gồm `result.json` và `manifest.json` có hash kết quả. Kết quả thật giữ receipt, hash nguồn, hash code công cụ, provenance mẫu audit và ledger lỗi NER/RE; không có aggregate CI hay kết luận tự động rằng toàn dự án đạt >90%. Chỉ ghi vào thư mục R5 mới; chạy lặp cùng nội dung được phép, kết quả khác phải dùng thư mục mới để giữ mốc cũ.

## Bàn giao

B có thể review công cụ và chạy fixture ngay. Tiếp theo A/B nộp nhãn + tracking gốc, hòa giải và xác nhận receipt; sau đó mới chạy R5 thật, đọc lỗi và báo kết quả/giới hạn. Không đổi cấu hình NLP theo lỗi test. Đạt hay không đạt vẫn phải báo đúng số liệu và phạm vi đánh giá; công cụ hoàn tất không có nghĩa R5 nghiệm thu thật đã hoàn tất.
