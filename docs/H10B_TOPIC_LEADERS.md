# H10b — Ai đang làm chủ đề này

M8–M9 đọc H8 thật và H9 đã bàn giao, không gọi model, không đổi NLP, H8, H10a/H11 hay mẫu audit. Cấu hình [a_topic_leaders_v1.json](../config/a_topic_leaders_v1.json) ghim manifest H9 và giao ước H11; không thêm ngưỡng thống kê. Đây là bảng đếm từ các cạnh được chấp nhận, không phải kết quả audit/gold hoặc bằng chứng người đầu tiên nghiên cứu một chủ đề.

## Chạy

Từ gốc repo, Python 3.12 và thư viện chuẩn đủ cho export/verify. Khôi phục các bảng H8 còn thiếu từ ZIP đã khóa theo [H10A_TREND.md](H10A_TREND.md#chạy), chỉ chép file chưa có hoặc kiểm hash file đã có. Giữ nguyên thay đổi local.

```sh
python -B -m src.trend.leaders export
python -B -m src.trend.leaders verify
```

`export` kiểm mọi input rồi mới ghi; từ chối ghi đè file khác byte. `verify` tái tính cả bốn file và so byte, không ghi file. Có thể dùng `--output-dir outputs/trend/<thư-mục-mới>` để xuất bản sao kiểm tra. Không dùng lệnh `src.trend export` của H10a để tạo H10b.

## Nguồn và đầu ra

- H8: `snapshot:v2:7a1832626cf66eae52dfeeefc71efa108317366a6f46fe6bd2fb487b6803926f`.
- Content SHA256: `95073a7c04488af7afaa906f135fe5d693a54a81990268d75f0ed7c787761af6`.
- H9: `outputs/trend/sna/manifest.json`, SHA256 `1b69827987d348c2cf6fc5449adbf8b6656fcb20d083a98dbb5b617492615f7d`, code commit `f65488e6f385cb86851f298f8654008edd8ebe70`; đã vào main qua PR34.
- Bộ nạp kiểm H8/H7/R1 và H10a như H11, hash đủ sáu file H9 và runtime receipt. Kiểm đủ 6.555 tác giả, một nhóm/tác giả, một hạt nhân/nhóm, độ phủ PageRank; đếm lại toàn bộ 1.112 dòng nhóm/kỳ trên H8. Không cần H12 để tính H10b.

Đích là `outputs/trend/metrics/`. Giữ nguyên bảy file H10a đang có.

| File mới | Phạm vi |
|---|---|
| `topic_leaders.csv` | 6.574 dòng dương: Group 831, Institution 1.717, Author 4.026; đủ 5 kỳ. Không cắt top-k khi xuất |
| `topic_leader_evidence.jsonl` | Một dòng JSON mỗi dòng CSV, cùng thứ tự; khóa bằng `(venue_edition, topic_id, leader_type, leader_id)` |
| `h10b_summary.json` | Mẫu số 350 bài/kỳ, số dòng theo loại và độ phủ affiliation cho 121 × 5 chủ đề/kỳ |
| `topic_leaders_manifest.json` | Hash input/output/code/config, liên kết H9 và H8; hash Python và H3 theo chính sách LF kế thừa H10a, các bảng/receipt giữ byte gốc |

## Cách đếm và đọc CSV

`leader_type` là `Group`, `Institution` hoặc `Author`; `leader_id/name` là ID/tên tương ứng. `community_id`, `institution_id`, `author_id` chỉ có giá trị cho đúng loại, còn lại null/ô trống, không tạo ID giả. Nhóm S001–S017 là các tác giả cô lập do H9 giữ lại, không phải lab đã xác minh.

`n_papers` là số **paper ID riêng biệt** có chủ đề và thuộc người/nhóm/tổ chức trong kỳ. `n_leader_papers` là toàn bộ bài đủ điều kiện H10a của đối tượng trong cùng kỳ, kể cả bài không có cạnh NLP. `share=n_papers/n_leader_papers`, thang 0–1. `n_group_papers` bằng mẫu số này cho Group, null cho hai loại còn lại. Không có dòng mẫu số 0 hoặc tử số 0. Mỗi bài có nhiều tác giả hay nhiều lần nhắc vẫn chỉ tính một lần cho mỗi đối tượng/chủ đề.

Một bài được gán cho tổ chức khi có `Author → AUTHORED → Paper` và `Author → AFFILIATED_WITH → Institution`, **cùng paper ID** trong hai cạnh. Không lấy affiliation của bài khác hoặc suy từ tên tác giả. Thiếu affiliation giữ là chưa biết; summary báo số bài chủ đề có/không có affiliation. Bằng chứng giữ `affiliation_source_origin`, gồm giới hạn nguồn phiên bản liên kết như Q1/H5.

`rank` đánh lại trong mỗi `(venue_edition, topic_id, leader_type)`: số bài giảm dần, hòa theo `leader_id` tăng dần. Tỷ trọng được trình bày bên cạnh, không dùng để chọn ngưỡng hoặc đảo thứ hạng. Các đối tượng có thể chia sẻ bài, nên không cộng tỷ trọng của nhiều nhóm/tổ chức/tác giả thành 100%.

M9 chỉ có ở dòng Author: `first_observed_year`, `first_observed_editions` (mảng JSON), `observation_note`. Lấy năm sớm nhất trong **mẫu năm kỳ**, giữ tất cả kỳ cùng năm nếu hòa. Ghi “đã xuất hiện ở kỳ … trong mẫu”; không suy ra tác giả tiên phong, thời điểm công bố đầu tiên hoặc hướng lan truyền. Hai loại còn lại để các cột này null.

Sidecar bằng chứng giữ tử số/mẫu số dưới dạng danh sách paper ID, tên bài/CVF, cạnh chủ đề/evidence ID, tác giả và cạnh AUTHORED/AFFILIATED_WITH đã dùng. Đối chiếu toàn văn bằng chứng trong `data/processed/mxh_cv_trend/graph/evidence.jsonl` thuộc đúng H8.

## App và giao cho B

Trang 2a hiển thị H9/H12 thật. Liên kết sang 2b gửi `community`, `edition`, `topic` theo giao diện B. Nếu đang xem tất cả năm kỳ, chọn một kỳ trước khi mở nhóm; không tự đổi sang kỳ mới nhất. Trang 2a nhận cả `topic_id/venue_edition` và tên cũ `topic/edition`, ưu tiên tên chuẩn nếu có cả hai; khôi phục lựa chọn cả khi widget đã được dọn sau khi chuyển trang. Trang 2b chọn bằng chứng theo chủ đề được truyền vào rồi quay về bằng tên chuẩn. Nếu chủ đề có bài nhưng nằm ngoài top-k đang hiển thị, bổ sung đúng chủ đề đó từ Q1b để giữ liên kết bằng chứng; không tăng giới hạn cho toàn bộ bảng hiển thị.

B dùng `topic_leaders.csv` hiện tại, không phải fixture: lọc `venue_edition/topic_id`, rồi chỉ lấy `community_id` khác null cho câu hỏi nhóm. Hai loại Institution/Author không có community ID nên không trở thành nhóm giả. Dùng `n_papers/n_group_papers` để đối chiếu Q1b, thành viên và hạt nhân lấy từ H9. Không thay schema Q1b hoặc ghi community vào H8.

Oracle dạng bảng của RAG bỏ giá trị null ở cột đáp án **trước** khi lấy top-k, cùng quy tắc lọc nhóm của engine. Tránh biến dòng tổ chức/tác giả thành đáp án chuỗi `nan`; không sửa câu hỏi, oracle query hoặc nhãn chấm của B.

Sau nhận PR: chạy `verify`, kiểm trang 2b và chạy lại đánh giá GraphRAG theo RUN_B. Câu B02 trước đây thiếu H10b cần chấm lại; không dùng kết quả 9/10 cũ làm nghiệm thu mới. Kiểm cặp câu demo “Chủ đề nào tăng mạnh nhất ở CVPR?” → “Nhóm nào đang làm chủ đề đó?” bằng cùng kỳ/chủ đề/paper ID. H10a hiện không có chủ đề tăng có ý nghĩa; giữ cách diễn giải mô tả đã chốt. R3/R4/R5 và toàn C3 của nhóm vẫn cần minh chứng riêng.

## Tự kiểm

Môi trường UI riêng theo [A_PAGES.md](A_PAGES.md), không cài đè môi trường NLP:

```sh
python -B -m unittest quality.checks.test_trend_leaders quality.checks.test_a_pages app.test_pages_b src.rag.test_rag
python -B quality/checks/h10b_neo4j_check.py --http-url http://127.0.0.1:18674 --out outputs/trend/h10b_release/neo4j_parity.json
```

`PYTHONPATH` gồm gốc repo, `quality/checks`, `handoff/mxh_contract_v2`, `src/graph`. Neo4j checker chỉ nhận URL loopback; dùng instance kiểm thử riêng đã nạp đúng H8. Kiểm đủ 1.112 cặp nhóm/kỳ qua Q1b, so paper ID và mẫu số với Cypher cho cả ba loại, kiểm content hash trước/sau. Đây là kiểm parity local của A, không thay R1/R6 của B hoặc điểm chất lượng. Test UI có ca thiếu/sai H9/H12 bằng fixture riêng; dữ liệu thật phải hiển thị kết quả.

Minh chứng cuối ở [h10b_release](../outputs/trend/h10b_release/); không sửa receipt của các bàn giao lịch sử để cập nhật kết quả mới.

Kết quả trên Windows: 129/129 test đạt, không skip; 13/13 luồng browser đạt (desktop/mobile, Neo4j và vòng 2a↔2b). Toàn bộ 6.574 dòng khớp paper ID/mẫu số với Cypher, gồm 1.112 cặp nhóm/kỳ qua Q1b; content H8 không đổi. H10a/H11/H10b replay đạt; B02 smoke bằng dữ liệu thật đạt oracle tự động, không fixture/SLM. Đây chưa phải nghiệm thu GraphRAG chính thức của B. Manifest H10b SHA256 `cea289a8d77aeb795f4da9f4052fb6f8b4aca8db7db9c4553d15434568368ec7`.
