# Giao diện CV Trend Radar

## Chạy và phạm vi

Từ gốc repo, dùng môi trường UI riêng theo [A_PAGES.md](A_PAGES.md#chạy), rồi chạy:

```powershell
$env:PYTHONPATH='.;quality/checks;handoff/mxh_contract_v2;src/graph'
.venv-a4/pages-env/Scripts/python.exe -m streamlit run app/Home.py --server.address 127.0.0.1 --server.port 18501 --browser.gatherUsageStats false
```

Mở http://127.0.0.1:18501. Nền sáng ở `.streamlit/config.toml`; màu từng chức năng và thẻ ở `app/lib/theme.py`; chạy từ gốc repo để nạp cấu hình. Các trang dùng chung menu, kiểu chữ, thẻ chỉ số và bố cục mobile. Nếu server cũ giữ module giao diện trong bộ nhớ, khởi động lại server.

Đầu vào: H8 đã khóa, các bảng H10a/H10b và SNA hiện hành. Tổng quan chỉ ghép SNA khi project, snapshot ID và content hash khớp bộ xu hướng. Đồ thị mạng kiểm hash H8 bằng loader hiện có trước khi dựng hình. Không sửa dữ liệu, ngưỡng thống kê hoặc chạy lại thuật toán phân tích.

## Luồng xem và demo

| Trang | Câu hỏi và cách đọc |
| --- | --- |
| Bắt đầu | Ba thẻ có màu dẫn tới xu hướng, kết nối và hỏi đáp; phía dưới là phạm vi mẫu. |
| Xu hướng nghiên cứu | Chọn hội nghị/kỳ ở sidebar; xem phổ biến, tăng giảm, mới nổi hoặc so hai hội nghị. Chọn dòng để mở chủ đề. |
| Tác giả & kết nối | Bốn tab: Ai nổi bật?; Nhóm hợp tác; Khoảng cách kết nối; Dữ liệu & giới hạn. Thuật toán nằm trong phần mở rộng. |
| Khám phá chủ đề | Chọn chủ đề hoặc liên kết gợi ý; xem tổ chức, quốc gia, bài nguồn và bằng chứng. |
| Nhóm nghiên cứu | Chọn kỳ/nhóm, xem thành viên và hạt nhân; truy vấn chủ đề/bài nguồn cần Neo4j đúng snapshot. |
| Hỏi đáp | Chọn câu hỏi mẫu hoặc nhập câu hỏi. Câu hỏi tiếp về “chủ đề đó” chỉ bật khi đã có ngữ cảnh. SLM là tùy chọn, cần Ollama. |

Gợi ý demo 5 phút: Bắt đầu → Tác giả & kết nối (PageRank, cộng đồng, thế giới nhỏ) → Xu hướng → Chủ đề → Bài & bằng chứng. Hỏi đáp sử dụng bảng hoặc Neo4j tùy ý định; tắt SLM vẫn giữ truy xuất theo luật.

## Cách dùng cho người mới

- Màu xanh dương: xu hướng; cam: tác giả/nhóm; xanh lá: chủ đề/tổ chức; tím: hỏi đáp. Màu đi kèm tên, biểu tượng và kết luận bằng chữ.
- Trang xu hướng mở sẵn một ví dụ từ kỳ hiện hành, có kết luận ngắn và số bài/tổng bài. Chọn liên kết dưới biểu đồ để xem chủ đề đầu tiên, hoặc mở **Xem bảng và chọn kết quả khác**.
- Chọn **Tùy chọn nâng cao** để đổi số kết quả hoặc nguồn truy vấn. Trang kết nối có phần lọc lõi riêng. Các điều khiển vẫn hoạt động khi phần mở rộng đang đóng; muốn thay đổi thì mở phần tương ứng.
- Nếu tìm kiếm không có kết quả: dùng **Xóa bộ lọc chủ đề** hoặc **Xóa bộ lọc tên, nhóm và lõi**. Các nút chỉ xóa những bộ lọc ghi trong tên, giữ kỳ đang xem.
- Các mục **Cách xếp hạng**, **Phương pháp phân tích**, **Đối chiếu mạng tham chiếu** và **Cách tìm câu trả lời** giữ tên PageRank, Louvain, k-core, small-world, GraphRAG/multi-hop và mô hình ngôn ngữ cấu hình để kiểm chứng khi demo. Không suy rằng SLM hoặc DB đã chạy chỉ từ thông tin cấu hình.

## Quy tắc hiển thị số liệu

- Thẻ đầu trang mạng là **toàn mạng tác giả**, kể cả khi tab xếp hạng đang lọc tổ chức hoặc kỳ. Chỉ bộ lọc tab Ai nổi bật? tác động tới danh sách/đồ thị ở tab đó; các tab khác ghi phạm vi riêng.
- PageRank và k-core giữ kết quả đã tính trên toàn snapshot. Bộ lọc chỉ chọn nút, không tính lại điểm hoặc thứ hạng. CSV tải xuống giữ ID và toàn bộ dòng khớp bộ lọc, không chỉ top đang vẽ.
- Cạnh đồng tác giả/hợp tác tổ chức là **vô hướng**; số trên cạnh là số bài chung. Lọc kỳ chỉ giữ bài của kỳ đó; affiliation luôn ràng buộc đúng bài. Giữ cả nút không có cạnh trong đồ thị con; không suy rằng chúng cô lập trong toàn mạng.
- Các quan hệ tác giả → bài, bài → chủ đề vẫn có hướng. Kéo nút, cuộn để phóng to; bài báo có liên kết mở nguồn.
- Louvain chạy trên LCC, không phải mọi thành phần. Hạt nhân nhóm (PageRank nội bộ cao nhất) khác lõi k-core. Khoảng cách trung bình loại các cặp không có đường đi và luôn kèm số cặp có đường đi/tổng cặp.
- Tỷ trọng chủ đề giữ x/n, giá trị thiếu giữ N/A. Kết quả hiện hành chưa đủ bằng chứng về thế giới nhỏ; UI giữ nguyên kết luận và đối chiếu mạng tham chiếu.

## Giới hạn và kiểm chứng

Trang tổng quan, xu hướng, chủ đề ở chế độ bản lưu và đồ thị mạng không cần Neo4j. Khi thiếu/khác snapshot, không ghép đồ thị thay thế; UI báo trạng thái và giữ bảng đã lưu. Truy vấn trực tiếp nhóm/GraphRAG và chế độ Neo4j vẫn cần DB đúng dữ liệu. Kết nối DB của UI có thời hạn chờ; lỗi kết nối không in URI hoặc mật khẩu lên trang.

Kiểm thử ngày 07/12/2026: **83/84 test đạt, 1 skip** do không cấu hình DB test cho kiểm parity Neo4j của trang A. Bao gồm các bộ `quality.checks.test_a_pages`, `app.test_pages_b`, `app.test_ui_experience`, toàn bộ `app.lib.test_lib` và `src.rag.test_rag`. Lượt kiểm trên staged tree dựa trên main mới nhất giữ cả `leader_view`, kiểm thử bảng H10b 5 cột và test registry đã sửa của B.

```powershell
.venv-a4/pages-env/Scripts/python.exe -m unittest quality.checks.test_a_pages app.test_pages_b app.test_ui_experience app.lib.test_lib src.rag.test_rag -v
.venv-a4/pages-env/Scripts/python.exe quality/checks/ui_experience_browser_check.py --url http://127.0.0.1:18501 --out .venv-a4/ui_friendly_preview
```

Smoke test đạt **23/23 kiểm tra**, không có lỗi JavaScript. Dùng Edge headless riêng, chặn request ra ngoài app local; kiểm desktop 1440px/mobile 390px, menu, tab phân tích mạng, màu thẻ, đồ thị vô hướng, bảng/phương pháp mở rộng, tìm chủ đề, bằng chứng, nhãn số liệu, xóa bộ lọc mobile và câu hỏi mẫu giữ ngữ cảnh. Khi Neo4j không chạy, hỏi đáp vẫn trả bảng xu hướng và ghi rõ chưa lấy được bài nguồn. Ảnh và `checks.json` lưu ở output local do người chạy chọn. Đây là kiểm chứng UI; không chứng nhận audit, SLM live, Neo4j live hay nghiệm thu toàn bộ đồ án.

## Lịch sử

Giao diện A tại PR32 và các biên nhận cũ giữ nguyên ở [A_PAGES.md](A_PAGES.md). Bản chỉnh UI ngày 06/12/2026 thống nhất sáu trang. Ngày 07/12 thêm thẻ bắt đầu có màu, rút gọn ngôn ngữ, gom phương pháp/bảng/bộ lọc nâng cao và thêm xóa bộ lọc; hướng dẫn dùng UI chung lấy tài liệu này làm chuẩn.
