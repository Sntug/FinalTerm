# Đối soát demo C3: "tăng mạnh nhất" rồi "nhóm nào đang làm"

Cặp câu: lượt 1 "Chủ đề nào tăng mạnh nhất ở CVPR?", lượt 2 "Nhóm nào đang làm chủ đề đó?" (B01 rồi B02 trong bộ 20 câu). Chạy bằng bộ hỏi đáp (engine) với Neo4j H8 đúng hash, không qua giao diện Streamlit. Chưa chạy trên trang 4 của ứng dụng.

Nguồn số: `outputs/trend/metrics/topic_change.csv`, `outputs/trend/metrics/topic_leaders.csv`, `outputs/trend/sna/communities.csv`, kết quả chạy ở `outputs/trend/rag_20_B/answers.jsonl` (không SLM) và `outputs/trend/rag_20_B_slm/answers.jsonl` (có SLM qwen3:8b).

## Các bước và kết quả

| Bước | Việc làm | Kết quả |
|---|---|---|
| 1 | Đọc bảng `topic_change.csv`, cặp CVPR2025 -> CVPR2026, cổng so sánh đạt | 121 chủ đề; lớn nhất là 3D Reconstruction, 4/350 -> 7/350 bài, +0,86 điểm phần trăm, nhãn "chưa đủ bằng chứng". Chỉ một mình chủ đề này đạt mức tăng đó (ít nhất bốn chủ đề khác hòa +0,57) |
| 2 | Lượt 1, không SLM | Trả 3D Reconstruction 4/350 -> 7/350, +0,86 điểm, nhãn "chưa đủ bằng chứng" (khớp bảng); 5/7 bài nguồn được liệt kê (+2) |
| 3 | Lượt 2, không SLM (ngữ cảnh mang chủ đề từ lượt 1) | "Nhóm đang làm 3D Reconstruction ở CVPR2026": C065, C213, C516, mỗi nhóm 1/1 bài; khớp `topic_leaders.csv` hạng 1-3 |
| 4 | Đối chiếu độc lập bằng Cypher/`communities.csv` | C065 có 12 tác giả (bài PoInit-of-View: Nicu Sebe, Bruno Lepri); C213 có 7 (GIFSplat: Ramana Rao Kompella); C516 có 4 (RAP: Zhu Li). Mỗi nhóm đúng 1 bài CVPR 2026 gắn 3D Reconstruction |
| 5 | Lượt 1 và 2 có SLM | Số liệu và danh sách nhóm y hệt bước 2-3. SLM thêm 1-2 câu diễn giải, qua hậu kiểm. Độ trễ lượt cuối 7,1 s (lượt 1) và 5,5 s (lượt 2) trên M1, mô hình đã nạp |
| 6 | Bản tiếng Anh một lượt (B03: Which topic is rising fastest at CVPR?) | Cùng số liệu với bước 2; có diễn giải tiếng Anh qua hậu kiểm |

Kết luận đối soát: số 3D Reconstruction, 4/350 -> 7/350, và ba nhóm C065/C213/C516 khớp bảng và Cypher ở cả hai lượt.

## Lỗi và hạn chế phát hiện, phân loại

| # | Mô tả | Phân loại |
|---|---|---|
| 1 | Nhãn của mức tăng là "chưa đủ bằng chứng": đây không phải kết luận thống kê. Khi trình bày phải nói đúng nhãn, không nói "tăng có bằng chứng" | Ghi vào giới hạn (và nói trong demo) |
| 2 | Lời diễn giải SLM ở lượt 2 chỉ nêu nhóm C065, bỏ C213 và C516 (prompt chỉ cho nhắc mục đầu). Danh sách đủ ba nhóm vẫn nằm trong phần trả lời có cấu trúc | Ghi vào giới hạn; khi demo đọc cả danh sách, không chỉ lời diễn giải |
| 3 | Ba nhóm hòa 1/1 bài, hạng 1-3 chỉ là thứ tự theo ID; còn L020, L035 hạng 4-5 cũng 1 bài | Ghi vào giới hạn |
| 4 | "Nhóm" là cộng đồng đồng tác giả (H9), hạt nhân không nhất thiết là tác giả bài đó (Rita Cucchiara không phải tác giả bài PoInit-of-View). Câu trả lời đã kèm ghi chú này | Ghi vào giới hạn (đã có ghi chú trong câu trả lời) |
| 5 | Số thập phân hiển thị dấu chấm ("+0.86 điểm", "3.14%") thay vì dấu phẩy kiểu Việt, cả trong câu trả lời lẫn diễn giải | Sửa trước nộp (định dạng, nhỏ) nếu còn thời gian; không đổi số |
| 6 | Bài nguồn Rewis3d (phân đoạn ngữ nghĩa yếu giám sát) được gắn 3D Reconstruction dù chủ đề chính khác; nằm trong 5 bài nguồn của lượt 1 | Ghi vào giới hạn (độ chính xác gắn chủ đề, xem manual_review.csv, dòng B01) |
| 7 | Lần gọi SLM đầu tiên sau khi bật Ollama mất thêm khoảng 5,6 s nạp mô hình (đo riêng, xem `receipt.json` của `rag_20_B_slm`); nếu demo bật SLM nên gọi thử một câu trước | Ghi vào giới hạn / chuẩn bị demo |

## Xác nhận của nhóm

(để trống)
