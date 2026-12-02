# H11 của A — Q1 và Q3 trên H8 đã khóa

Phạm vi: [SPEC §6.4](SPEC_trend_app.md#64-truy-vấn-multi-hop). Q1 xếp tổ chức có bài về một chủ đề; Q3 xếp cặp quốc gia có ít nhất hai tác giả khác nhau trên cùng bài về chủ đề đó. Hai truy vấn chỉ đọc, không sửa snapshot, NLP hoặc schema v2. Q1b thuộc B và giữ nguyên.

PR #31 (H10a) đã được tự kiểm lại: 59/59 test đạt, replay khớp và đối chiếu độc lập 605/605 tử số với H8; merge commit `5685ad4492da807c2b789cae43a5c451c87748ee` giữ nguyên `62355af` và mốc phiếu trắng `84e2c50a` trong lịch sử. H11 này làm trên nhánh `a/h11-topic-queries`.

## Giao ước gọi

File chuẩn: [trend_q1.cypher](../queries/trend_q1.cypher), [trend_q3.cypher](../queries/trend_q3.cypher). Tham số và cột trả về được liệt kê đầy đủ trong [a_trend_queries_v1.json](../config/a_trend_queries_v1.json); đây là giao ước H11 mới, không thay contract v2 hoặc tham số Q1b.

| Tham số | Giá trị |
|---|---|
| `project_id` | `mxh_cv_trend` |
| `snapshot_id` | `snapshot:v2:7a1832626cf66eae52dfeeefc71efa108317366a6f46fe6bd2fb487b6803926f` |
| `topic_id` | ID chính xác của Task/Method/Dataset, không phải tên hiển thị |
| `venue_edition` | `null` để lấy cả 5 kỳ, hoặc CVPR2024/2025/2026, ICCV2023/2025 |
| `limit` | Số nguyên 1–1.000 do caller truyền rõ; chỉ cắt bảng xếp hạng sau khi tính mẫu số/coverage |

Giới hạn kỹ thuật của `limit` được đặt khi làm H11 ngày 02/12, không phải cấu hình đã khóa đúng C0. Không đổi ngưỡng thống kê của H10a. App/RAG hiện có có thể gọi `run_cypher('trend_q1', **params)` / `run_cypher('trend_q3', **params)`; caller phải xác nhận DB đang chứa đúng H8 trước khi dùng kết quả. CLI kiểm bên dưới xác nhận cả content hash và snapshot tag, không chỉ số nút/cạnh.

## Số đếm, coverage và bằng chứng

- `n_papers` đếm paper ID riêng biệt cho tổ chức (Q1) hoặc cặp quốc gia (Q3). Không nhân theo số tác giả, trọng số cạnh hay số đường đi. Xếp giảm dần theo số bài rồi theo ID để phá hòa.
- `n_topic_papers` là toàn bộ bài core, accepted, có title+abstract và cạnh chủ đề đúng loại trong phạm vi kỳ. Trên H8 thật, tập bài này khớp tử số `x` tương ứng của H10a; đây **không phải** mẫu số 350 của tỷ trọng M1.
- Q1 chỉ nhận `AFFILIATED_WITH` khi paper ID nằm trong `paper_ids` của cạnh đó; không lấy tổ chức của tác giả trên bài khác. `affiliation_coverage` = số bài có ít nhất một affiliation hợp lệ / `n_topic_papers`. `authorship_affiliation_coverage` = số cặp (bài, tác giả) có affiliation / số cặp (bài, tác giả) hiện có trong đồ thị.
- Q3 yêu cầu hai tác giả khác ID, hai quốc gia khác ID, cùng bài và affiliation hợp lệ theo bài ở cả hai nhánh. Cặp quốc gia không có thứ tự, đếm một lần mỗi bài/cặp. Một người có hai affiliation quốc tế không tự tạo hợp tác quốc tế. `country_coverage` là tỷ lệ bài có ít nhất một nhánh tác giả→tổ chức→quốc gia; không có nghĩa mọi tác giả đều đủ thông tin. `authorship_country_coverage` báo phần cặp (bài, tác giả) có quốc gia. `n_topic_papers_with_international_pair` đếm bài thật sự tạo được cặp hợp lệ.
- Quốc gia là nơi đặt tổ chức theo `BASED_IN`, không phải quốc tịch tác giả. Cạnh này mô tả tổ chức; nguồn hỗ trợ có thể được thu từ bài khác, nên không ép paper ID hiện tại vào `BASED_IN.paper_ids`. Affiliation vẫn luôn bị ràng buộc theo bài. Các giới hạn thời điểm/phiên bản nguồn của H5 tiếp tục áp dụng.
- Bài có thể thuộc nhiều tổ chức/cặp quốc gia, nên cộng `n_papers` giữa các dòng có thể vượt `n_topic_papers`. Khi mẫu số bằng 0, coverage là null. Không có tổ chức/cặp vẫn trả một dòng tổng kết với ID kết quả null, `n_papers=0`, `source_papers=[]`; `topic_exists` phân biệt chủ đề không tồn tại và chủ đề có thật nhưng không có bài ở kỳ đang xét.

`source_papers` chứa paper ID, tiêu đề, kỳ, URL CVF, `topic_edges` (edge ID/loại cạnh/evidence ID) và `witness_paths`. Mỗi đường metadata ghi `node_ids`, `edge_ids`, `edge_types`, `directions` cùng nguồn affiliation. `in` nghĩa là đi ngược chiều cạnh từ nút đang xét (Paper←Author); `out` đi cùng chiều cạnh. Với Q3, mỗi witness có nhánh `left` và `right`. Ghép cạnh chủ đề với nhánh metadata sẽ ra đường multi-hop thật. Tra `edge_id` trong `graph/edges.csv`, rồi `evidence_ids` trong `graph/evidence.jsonl` của H8 để mở bằng chứng và nguồn gốc. Nhiều witness không làm tăng số bài.

## Chạy và tự kiểm

Dùng Python 3.12 và thư viện chuẩn; không cần model hay Neo4j để replay bộ ví dụ từ file. Khôi phục đủ bảng H8 từ gói ZIP đã khóa nếu checkout sạch, theo [H10A_TREND.md](H10A_TREND.md#chạy). Bộ nạp ghim hash H10a, H8/H7/R1, H3, code và bảng nguồn; không chấp nhận snapshot thử hoặc file khác hash.

```powershell
$env:PYTHONPATH='.;quality/checks;handoff/mxh_contract_v2;src/graph'
.venv-a4/python.exe -m unittest quality.checks.test_trend_queries.ReferenceTests -v
.venv-a4/python.exe -m src.trend.query_check export
.venv-a4/python.exe -m src.trend.query_check verify
.venv-a4/python.exe -m src.trend.query_check check-neo4j --http-url http://127.0.0.1:18674 --all
```

Trên M1 thay Python executable và dùng dấu `:` cho PYTHONPATH như tài liệu H10a. `--http-url` là địa chỉ Neo4j **local** do người chạy chỉ định, không tự khởi động/nạp DB; cổng 18674 ở trên là instance test riêng của lần kiểm này. Nếu DB yêu cầu đăng nhập, đặt `NEO4J_USER`/`NEO4J_PASSWORD` trong môi trường; không ghi chúng vào lệnh Cypher, URL hay Git. `check-neo4j` chỉ đọc, kiểm DB content trước/sau rồi so từng cột, paper ID, evidence ID và witness với bộ đếm Python độc lập. `--all` bao phủ 121 chủ đề × (5 kỳ + toàn mẫu) × 2 truy vấn, cộng 10 ví dụ.

Test Cypher fixture chỉ chạy khi đặt `H11_TEST_NEO4J_HTTP` tới instance test riêng, ngoài cổng mặc định/production. Chúng chỉ tạo fixture trong project UUID mới, không xóa hoặc nạp đè project có sẵn; không đặt biến này trỏ vào DB làm việc của nhóm. Test file-based chạy riêng bằng lớp `ReferenceTests` như trên.

Đầu ra chuẩn: [examples.jsonl](../outputs/trend/h11_a/examples.jsonl) có 10 câu/ví dụ cùng tham số và đáp án đối chiếu; có cặp Việt/Anh cho Q1 và Q3, cả ID không tồn tại và kỳ không có bài. [manifest.json](../outputs/trend/h11_a/manifest.json) giữ hash nguồn/đầu ra. Đây là ví dụ H11, không phải mẫu audit ngẫu nhiên hoặc kết quả nghiệm thu 20 câu GraphRAG. `export` từ chối ghi đè file khác byte; `verify` không ghi file.

Minh chứng ở [h11_release](../outputs/trend/h11_release/): 80/80 test đạt, không skip (21 test H11, gồm 6 test Cypher thật; 59 test hồi quy); 1.462/1.462 ca Cypher khớp bộ đếm độc lập, đối chiếu 4.477 dòng bài nguồn và đầy đủ witness/evidence ID; 605/605 mẫu số chủ đề H11 khớp tử số M1; content hash DB trước/sau không đổi. Export/verify 10 ví dụ khớp byte khi chặn mạng. Runtime từ Neo4j portable 5.26.0 trên bản sao H8 local là số kiểm của A; không thay receipt khóa H8 của B hoặc kết quả R6 chính thức. Cú pháp dùng subquery scope được hỗ trợ trong [Cypher 5](https://neo4j.com/docs/cypher-manual/5/cheat-sheet/).

## Bàn giao và phần còn lại

B có thể dùng Q1/Q3 cùng giao ước tham số/cột trong app/RAG; kiểm đúng snapshot trước khi kết hợp H10a/H9/H12. A có thể làm tiếp trang 1 và 2a. H10b cần H9 chạy trên H8 thật; bộ H9 hiện có trong checkout này vẫn mang project `mxh_cv_700`, nên chưa dùng cho H10b. Không tuyên bố H9/H12, R3/R4 hoặc toàn H11 của nhóm đã hoàn tất thay B.
