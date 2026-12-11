# Trang 1 Xu hướng và trang 2a Chủ đề

Tài liệu này ghi lại giao diện, lệnh chạy và minh chứng lịch sử PR32; không dùng các selector/browser script bên dưới để kiểm UI v5 hiện hành. Hướng dẫn giao diện và cách kiểm hiện tại: [UI_GUIDE.md](UI_GUIDE.md).

Hai trang của A dùng H10a/H11 trên H8 thật `7a183262…`, content SHA256 `95073a7c…`. PR32 đã tự kiểm lại 80/80 test, 1.462/1.462 ca Cypher và replay H10a/H11; merge commit `0f07dde06ebbabdefef611194acdcd870714fc25` giữ nguyên các mốc lịch sử. Không thay NLP, schema, snapshot, mẫu audit trắng, `app/lib` hoặc Home của B.

## Chạy

Cài UI trong môi trường riêng, không cài đè môi trường NLP đã khóa. Ví dụ PowerShell ở gốc repo:

```powershell
.venv-a4/python.exe -m venv .venv-a4/pages-env
.venv-a4/pages-env/Scripts/python.exe -m pip install -r config/requirements_trend_a.txt
$env:PYTHONPATH='.;quality/checks;handoff/mxh_contract_v2;src/graph'
.venv-a4/pages-env/Scripts/python.exe -m streamlit run app/Home.py --server.address 127.0.0.1 --server.port 18501 --browser.gatherUsageStats false
```

Mở trực tiếp `http://127.0.0.1:18501/Xu_huong`; trang Chủ đề ở `/a_Chu_de`. Menu hiện hành dùng tên tiếng Việt thống nhất; URL và tham số liên kết giữ nguyên. Trên M1 dùng Python 3.12/venv tương ứng và dấu `:` cho PYTHONPATH. Môi trường UI đã kiểm: Streamlit 1.67.0, pandas 3.1.1, Plotly 7.1.0, pyvis 0.3.2, neo4j driver 5.28.1.

Trang 1 cần các file H10a, manifest H8/H7 và receipt R1 đúng hash. Trang 2a cần đủ bảng H8; checkout sạch phải khôi phục từ ZIP đã khóa theo [H10A_TREND.md](H10A_TREND.md#chạy). Không có fallback sang snapshot thử. Cấu hình UI mới [a_pages_v1.json](../config/a_pages_v1.json) chỉ ghim nguồn và giới hạn hiển thị, không đổi ngưỡng thống kê.

## Dùng hai trang

- **Xu hướng:** chọn hội nghị, cặp kỳ, kỳ xem mức phổ biến, loại chủ đề và từ khóa. Bốn tab là M1, M2, M4, M5; đồ thị có đơn vị và Wilson 95% ở M1. M2 giữ Δ theo điểm phần trăm và q đã BH trên đủ 121 chủ đề trước bộ lọc. Cặp không đạt gate có nhãn “chỉ mô tả”; n=0 hiện N/A. M4 trống là kết quả hợp lệ, không đổi ngưỡng để sinh ứng viên. M5 luôn là CVPR2025−ICCV2025 dù bộ lọc hội nghị đang khác.
- Chọn dòng trong bảng để đổi chủ đề của liên kết bên dưới. Bấm liên kết mở 2a, giữ đúng ID và kỳ. Bộ lọc biểu đồ chỉ cắt hiển thị; CSV tải xuống giữ toàn bộ dòng sau lọc cùng số liệu đã công bố và snapshot ID, không tính lại thống kê.
- **Chủ đề:** chọn ID qua tên/loại và kỳ; xem bài có chủ đề/mẫu số, tổ chức và cặp quốc gia theo Q1/Q3, độ phủ theo bài và theo cặp bài–tác giả. Toàn mẫu có mẫu số 1.750, một kỳ có mẫu số 350; mẫu số coverage là số bài có chủ đề, được ghi riêng.
- Tab **Bài & bằng chứng** mở bài CVF, đồ thị con có hướng/màu theo loại và đoạn trích gắn evidence ID, offsets, rule/text/source ID. Cạnh affiliation luôn ràng buộc đúng bài. Đồ thị chỉ cắt số nút/tác giả để đọc được; không đổi số đếm. Nút Paper mở CVF; ResizeObserver căn lại khung khi mở tab/đổi kích thước.
- Tab **Liên quan** chỉ hiện dữ liệu cùng snapshot. H9 hiện có trong checkout thuộc `mxh_cv_700`, nên không hiển thị nhóm; H12 hiện không có receipt/hash gắn H8 thật, nên không hiển thị chủ đề tương tự. Đây là trạng thái chờ bàn giao, không báo thành 0 nhóm/0 tương tự đã xác minh.

Nguồn mặc định là **Bản lưu H8 đã khóa**, dùng bộ đếm file đã đối chiếu với Cypher trong H11. Chọn **Neo4j** để chạy Cypher thật: dùng credentials theo cơ chế hiện có của B, đọc và so toàn bộ content/snapshot trước truy vấn, sau đó so cả kết quả với bản lưu. Không đúng DB/kết nối/đáp án thì dừng hiển thị, không giữ số liệu cũ. Chỉ đọc, không tự nạp DB. Khi kiểm bằng HTTP local có thể đặt `A_PAGES_NEO4J_HTTP`; không đưa credentials vào URL/Git. Lỗi UI được làm sạch, không in password/URI từ driver.

## Gắn H9/H12 sau này

H9 thật đã được bàn giao qua PR34. Dùng giao ước sẵn có `summary.json.snapshot` (`project_id`, `snapshot_id`, `content_hash`) và `communities.csv`; chỉ nhận khi binding đúng H8, mỗi tác giả xuất hiện một lần và đủ toàn bộ Author của H8. Bảng nhóm ở 2a đếm DISTINCT paper ID theo thành viên và được đối chiếu với gói [H10b](H10B_TOPIC_LEADERS.md). Liên kết sang 2b truyền `community`, `edition`, `topic`; cần chọn một kỳ trước khi mở nhóm. Chiều về dùng `topic_id/venue_edition`; 2a vẫn nhận tên cũ `topic/edition`.

H12 cần receipt `outputs/trend/embed/manifest.json` gắn `snapshot_id`, `content_sha256` của H8 và `files` chứa hash `similar_topics.csv`. Đây là metadata kiểm đầu vào của trang, không sửa schema CSV H12: `topic_id,similar_topic_id,rank,cosine`. Chỉ hiện tối đa 5 hàng, kiểm ID, cosine hữu hạn, thứ hạng/đích không trùng; thiếu hoặc khác binding thì không hiển thị dữ liệu cũ. A không chạy lại thuật toán/đổi cấu hình của B để tạo dữ liệu thay thế.

Cache UI gắn root, manifest và size/mtime của nguồn. Mỗi lần nạp mới kiểm hash toàn bộ gói tương ứng; thay nguồn làm mất hiệu lực cache. File lớn được đọc một lần trong cache, không gọi model. Cache truy vấn Neo4j có TTL 60 giây; khi thực thi mới vẫn phải vượt kiểm content và parity.

## Kiểm chứng

```powershell
$env:A_PAGES_TEST_HTTP='http://127.0.0.1:18674' # chỉ khi có instance test riêng chứa đúng H8
.venv-a4/pages-env/Scripts/python.exe -m unittest quality.checks.test_a_pages -v
.venv-a4/pages-env/Scripts/python.exe -m pip install -r config/requirements_trend_a_test.txt
.venv-a4/pages-env/Scripts/python.exe quality/checks/a_pages_browser_check.py --url http://127.0.0.1:18501 --channel msedge --out .venv-a4/pages_visual/final
```

Không có DB test thì bỏ biến HTTP; test live Neo4j được ghi skip rõ ràng, các test còn lại chạy từ file. Browser test cần browser/channel đã cài; lần này dùng Edge headless có sẵn vì runtime CUA/Sky báo `trusted Node process exited unexpectedly`. Không cài browser, không điều khiển phiên duyệt cá nhân. Test chặn HTTP ngoài app local, kiểm desktop 1.440px/mobile 390px, liên kết hai trang, Neo4j, đồ thị/bằng chứng và ca rỗng. UI AppTest mở child page từ entrypoint, không tự test kết nối mặc định trên Home của B.

Minh chứng và 6 screenshot: [a_pages_release](../outputs/trend/a_pages_release/). 25/25 test A và 3/3 test lib B được chạy cùng đạt, không skip; 12/12 luồng kiểm browser đạt, không có page error. Có một lỗi test B tồn tại sẵn trên Windows ở `app.lib.test_lib.LibTest.test_load_table_registry`: so chuỗi WindowsPath với hậu tố dùng `/`. Đã ghi riêng, không sửa hoặc tuyên bố test đó đạt. Các file B giữ nguyên.

H10b và kiểm liên kết H9/H12 mới có tài liệu/minh chứng riêng ở [H10B_TOPIC_LEADERS.md](H10B_TOPIC_LEADERS.md). Còn kiểm GraphRAG sau H10b, chấm test/audit, nghiệm thu demo và báo cáo theo PLAN. Hai trang này không chứng minh R3/R4 hoặc toàn ứng dụng đã hoàn tất.
