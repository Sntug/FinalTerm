# Kiểm R6 và kết quả RAG trên H8

R6 khớp binding H8, hash đầu ra và code/config trong manifest; số đếm 15/15 ca truy vấn khớp tham chiếu offline. Gói RAG nhất quán về tổng hợp và số liệu đã trả lời, nhưng mới có 10 câu của B, 9 câu được chấm tự động và 1 câu chưa chấm; chưa đủ nghiệm thu RAG theo SPEC §6.2.

Chỉ kiểm đầu ra có sẵn; không gọi model, Neo4j, SNA, embedding hoặc engine RAG. Phần B, mục R7, nguồn chấm, lịch sử và local giữ nguyên. Chi tiết tại [verification.json](verification.json), [hash nguồn](source_hashes.json) và [kiểm bảo toàn](preservation.json).

## Binding H8

- Snapshot: `snapshot:v2:7a1832626cf66eae52dfeeefc71efa108317366a6f46fe6bd2fb487b6803926f`.
- Content SHA256: `95073a7c04488af7afaa906f135fe5d693a54a81990268d75f0ed7c787761af6`.
- Fingerprint, hash/cỡ bảng đạt 12/12 bảng; content hash dựng lại từ 9.141 nút và 39.359 cạnh khớp R1 `locked=true` và recount đã lưu.
- H9/H12/H10a/H10b/H11 cùng snapshot/content hash. File đầu ra và số dòng khớp manifest; nguồn H10a/H10b/H11 lần lượt khớp 72/72, 86/86, 78/78 tham chiếu hash. Code/config H9/H12 khớp commit `f65488e6f385cb86851f298f8654008edd8ebe70`; khác biệt CRLF được đối chiếu LF trong bộ nhớ, không ghi lại file.

## R6

Nguồn: [runtime_h8.json](../../sna/runtime_h8.json), manifest [H9](../../sna/manifest.json) và [H12](../../embed/manifest.json). Môi trường đo đã ghi: Apple M1, RAM 16 GiB, Python 3.12.7, Neo4j Kernel 2026.10.1; `measured_at=2026-12-02T06:28:03Z` (13:28:03 giờ +07). Không coi đây là phép đo trên máy Windows hiện tại.

| Hạng mục | Thời gian đã ghi | Phạm vi |
|---|---:|---|
| SNA tổng | 28,494 s | Gồm đọc H8, phân tích, mạng tham chiếu, ghi bảng |
| `small_world` | 24,999 s | Đã nằm trong tổng SNA |
| Embedding tổng | 15,740 s | Gồm đọc graph, FastRP, láng giềng, chiếu 2D, ghi bảng |
| FastRP | 7,870 s | Tổng 8 lời gọi/8 seed; đã nằm trong tổng embedding |
| Chiếu 2D | 7,271 s | Đã nằm trong tổng embedding |

| Truy vấn | Số ca | Warm-up + lượt đo mỗi ca | Khoảng median từng ca (ms) |
|---|---:|---:|---:|
| Q1 | 5 | 1 + 5 | 1–7 |
| Q3 | 5 | 1 + 5 | 1–13 |
| Q1b | 5 | 1 + 5 | 4–5 |

Receipt khai 75 lượt đo và 15 warm-up. Q1/Q3 dùng 10 ví dụ H11, limit 10, gồm cả ca rỗng/ID không tồn tại. Q1b dùng nhóm đầu từng kỳ, limit 8 cho **từng loại chủ đề**, nên ICCV2023 có 9 dòng vẫn phù hợp query. Các tham số và số dòng 15/15 ca khớp H8 offline; không phát lại query trên Neo4j.

Quy mô khớp: mạng đồng tác giả 6.555 nút/18.798 cạnh, 751 thành phần, 17 tác giả đứng riêng; LCC 1.959 nút/7.392 cạnh; mạng tổ chức 660 nút/2.138 cạnh; đầu vào embedding 8.426 nút/8.489 cạnh/121 chủ đề. H12 có 121 điểm UMAP và 458 dòng tương tự hợp lệ về ID/rank/miền giá trị, chưa đánh giá chất lượng ngữ nghĩa embedding.

Thời gian được làm tròn 0,001 s; tổng các bước + `other_s` khớp trong sai số làm tròn. Không có 5 latency thô mỗi ca để tính lại median. Q1b chưa ghi SHA template riêng trong runtime; file hiện tại khớp commit code H9 và số đếm được kiểm offline. Số liệu trên đủ để trích như **số đo đã ghi trong receipt trên cấu hình nêu trên**, không thay bằng thời gian kiểm offline.

## RAG

Nguồn: [answers.jsonl](../../rag/answers.jsonl), [scores.csv](../../rag/scores.csv), [summary.json](../../rag/summary.json), bộ `src/rag/questions_B.jsonl`. Tính lại summary khớp toàn bộ:

| Nhóm | Tổng câu | Chấm được | Đánh dấu đúng tự động | Chưa chấm |
|---|---:|---:|---:|---:|
| 1-hop | 2 | 2 | 2 | 0 |
| multi-hop | 4 | 3 | 3 | 1 |
| aggregate | 2 | 2 | 2 | 0 |
| empty | 2 | 2 | 2 | 0 |
| Tổng | 10 | 9 | 9 | 1 |

Có 9/9 câu chấm được được đánh dấu đúng; độ phủ chấm 9/10. Không biến B02 chưa chấm thành đúng hoặc sai. Rubric chỉ kiểm ID oracle xuất hiện trong câu trả lời và đúng intent; ca rỗng kiểm từ chối/không có paper ID. Đây không phải kiểm đầy đủ lời giải. `correct_manual` và `sources_manual` còn trống 10/10 dòng.

9/10 dòng có `sources_ok_auto=1`, B02 để trống. Chỉ số này phản ánh không có vi phạm ID/số đếm được ghi nhận, không phải tỷ lệ bài nguồn đã được người đọc kiểm đúng. Đối chiếu kỹ thuật 26 lượt dẫn/19 bài khác nhau khớp ID, title, URL, tác giả, đường đi và evidence ID hiện có trong H8; không tự điền các cột kiểm tay hoặc xác nhận nội dung toàn văn.

| Câu | Số liệu đối chiếu H8 |
|---|---|
| B01/B03 | 3D Reconstruction: 4/350 → 7/350, +0,86 điểm phần trăm; nhãn chưa đủ bằng chứng. Cặp Việt/Anh khớp chủ đề, số đếm và 5 paper ID |
| B02 | Giữ nguyên chưa chấm: câu đã lưu báo thiếu H10b |
| B04 | Image Generation ở CVPR2026: 11/350, 3,14% |
| B05 | Diffusion Model: CVPR2025 21/350, ICCV2025 7/350; chênh +4,00 điểm phần trăm, mô tả giữa hội nghị |
| B06 | NeRF có 9 bài; 8/9 có affiliation; ETH Zurich 2/9, Google 1/9, KAIST 1/9 |
| B07 | NeRF: 8/9 có quốc gia, 4/9 có cặp quốc gia; AE–CN, AE–SG, BG–CH đều 1/9 |
| B08 | L003: 86 tác giả, 30 bài; số bài theo chủ đề và 5 paper ID khớp |
| B09/B10 | Từ chối kỳ 2022/dự báo 2027; không sinh paper ID |

Toàn bộ 10/10 câu có `route_by=rules`, explanation rỗng, `explain=false`, `fixture=false`. Latency trung bình 0,239 s, lớn nhất 0,339 s trên 10 lượt cuối, gồm cả B02 chưa chấm và hai ca từ chối. Đây không phải benchmark SLM hay độ trễ trọn hội thoại; môi trường máy RAG không được lưu riêng, không gán môi trường R6 cho số này.

### Phiên bản và giới hạn binding

Đầu ra thuộc commit `da01f5284906077de09440a4821760dd3049be2f` (commit 02/12/2026 14:34:52 +07, không coi là thời điểm chạy). 11/11 đường dẫn bảng/query đang dùng còn khớp thân file ở commit đó theo LF. Config, engine, router, data, bộ câu hỏi cũng khớp; riêng `src/rag/eval.py` đã đổi ở `d8919ec94c9b31bf61bc7472d2f3863436d0e0fd` để bỏ oracle null trước xếp hạng H10b. Đầu ra cũ chưa được sinh lại sau sửa đổi này.

B06/B07 ghi H8 `snapshot_id` trực tiếp trong params; B01/B03/B04 và B08 không có tham số snapshot ở query lưu. Các số liệu/đường đi đã được đối chiếu hậu nghiệm với H8 và bảng có manifest, nhưng chưa có manifest RAG riêng khóa toàn bộ code/config/input/snapshot tại lúc chạy. Hash trong gói kiểm chỉ phản ánh file khi kiểm, không phải receipt chạy RAG cũ.

H10b hiện có và khớp binding/hash. Tham chiếu hiện tại cho B02 là C065/C213/C516, mỗi nhóm 1 bài; đây không phải câu trả lời RAG mới. Câu tiếp nối bắt buộc trong demo vẫn chưa có kết quả thành công trong gói đã lưu.

### Diễn giải phục vụ báo cáo

Có thể báo số đúng tự động 9/9 câu đã chấm, độ phủ 9/10 và latency lượt cuối 0,239 s trung bình/0,339 s lớn nhất, kèm chế độ luật/template. Chưa thể báo “RAG hoàn tất”, “đã kiểm đúng nguồn 90%” hoặc dùng số này làm benchmark SLM.

[SPEC §6.2](../../../../docs/SPEC_trend_app.md) yêu cầu ít nhất 20 câu và kiểm tay bài nguồn. Gói này còn thiếu ít nhất 10 câu, kiểm tay nội dung/nguồn (hiện 0/10), kết quả mới thành công cho B02 và bằng chứng phần SLM nếu tuyên bố luồng GraphRAG đầy đủ. Một cặp Việt/Anh đã khớp chỉ đáp ứng một phần điều kiện; không tự xác nhận phần B/pilot nhóm hoàn tất.
