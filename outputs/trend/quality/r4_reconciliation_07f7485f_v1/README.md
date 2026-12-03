# R4: đề xuất hòa giải A/B tại commit B 07f7485f

Mở `review.html` để đọc nguồn và xem A/B/đề xuất theo từng mục. Đây là đề xuất do agent soạn; chưa phải gold cuối. `test_adjudicated.proposed.csv` giữ 14 cột, nguồn `adjudication_proposal`; không đổi sang manual_adjudicated để vượt cổng khi chưa được duyệt.

`decisions.proposed.json` có một quyết định đề xuất cho mọi khóa bất đồng, gồm cả các khóa loại khi thay span/type. Mỗi mục có lý do, hash nhãn cuối được đề xuất và trạng thái pending; `confirmed_by` và `reviewed_at` để trống. Các cặp loại/giữ span hoặc loại thực thể phải duyệt cùng nhau. Tất cả các quyết định đều cần A/B xác nhận, kể cả các mục không tô vàng. Các mục tô vàng có độ mơ hồ cao hơn; không diễn giải là đã chứng minh một bên sai.

Hai bộ gốc đã được niêm phong riêng: A 289 nhãn và B 305 nhãn, đều kiểm cấu trúc đủ 25 bài. Người dùng xác nhận A tự gán và B đã gán lại độc lập; đây là khai báo nguồn được lưu trong hồ sơ, không phải điều công cụ tự chứng minh được. Bản A trùng nội dung nhãn với bản agent trước đó; thông tin và xác nhận của người dùng được giữ ở intake A, không xóa hoặc đổi lịch sử.

## Chốt bước tiếp theo

1. A/B xem `review.html`, đọc lại abstract, rà cả 229 khóa trùng nội dung vì cùng đồng ý vẫn có thể cùng sai. Trả lại các mã R4Dxxx cần sửa và lý do; khi cùng duyệt toàn bộ mới lưu xác nhận thật gắn hash của gói/CSV.
2. Nếu đổi quyết định, tạo phiên bản mới, giữ nguyên bản gốc và bản đề xuất này. Mọi thêm/bỏ/đổi so với A/B cần log, kể cả nhãn hai bên từng đồng ý.
3. Khi A/B thực sự chốt, mới tạo bản test hòa giải và tracking cuối, cập nhật log với người xác nhận và thời gian thật. Không giả chữ ký hoặc ngày hòa giải; không ghi đè gold dev.
4. Hoàn tất R3 audit và xác nhận trước khi lập receipt R5 đầy đủ. Lượt này không chạy NER/RE H7 thật, không tính P_graph/P_NLP và không chỉnh NLP theo nhãn test.

`validation.json` chỉ chứng minh cơ học: dữ liệu đầu vào, hash, span/ID/tracking, đủ quyết định và không có span lồng trong đề xuất. Cổng R5 vẫn từ chối đúng vì thiếu xác nhận A/B. Hồ sơ nguồn ở `source_manifest.json`; B được đọc nguyên byte từ commit đã nêu, không checkout hoặc sửa file của B.
