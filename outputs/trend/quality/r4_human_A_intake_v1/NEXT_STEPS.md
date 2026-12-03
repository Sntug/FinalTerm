# Nhận bộ R4 của A

Đã nhận đủ 25/25 bài, 289 nhãn; kiểm schema/hash/binding/span/ID/tracking đạt. Người dùng xác nhận tự gán từ phiếu trắng trước khi xem nhãn AI/B, và tái xác nhận sau khi được thông báo nội dung trùng bản agent cũ. Hồ sơ lưu nguyên khai báo và phép đối chiếu; công cụ không chứng minh được tính độc lập hay độ đúng nội dung.

`inputs/` giữ bản sao từng byte của hai CSV gốc. Không sửa bản nộp trong `r4_human_A/`. `validation.json` là kiểm cấu trúc, không phải điểm chất lượng; `source_comparison.json` không phải so A/B.

## Việc tiếp theo

1. B niêm phong bản gốc của mình rồi gửi CSV nhãn đúng 25 bài test, CSV tracking 25/25, nguồn nhãn thực tế, ghi chú và hash; JSON backup nếu có. Bản annotations_B.csv 233 dòng dev đang ở Downloads không dùng cho R4 test.
2. Chỉ trao đổi nội dung sau khi hai lượt đã khóa. Giữ riêng hai bản gốc. So mọi span/type; tại cùng span so ID/tên/quan hệ. Đọc lại abstract cho các bất đồng và rà cả phần đồng thuận. Không mở dự đoán H7 để quyết định gold theo kết quả model cần đánh giá.
3. Nếu B là nhãn do mô hình tạo/rà, giữ đúng nguồn. Có thể đối chiếu A/B nhưng không gọi là hai lượt người gán tay độc lập; phương pháp AI-assisted cần ghi rõ trước khi sử dụng cho đánh giá.
4. Tạo bộ nhãn test hòa giải riêng và log quyết định; chỉ ghi confirmed_by=A|B khi hai bên thực sự xác nhận. Không ghi đè gold dev, H4, H7/H8 hay phiếu audit đã khóa.
5. Khi R3 và R4 thực sự hoàn tất, lập receipt đầy đủ rồi mới chạy R5. Lượt nhận này chưa tạo gold cuối và chưa chạy điểm thật.

Chưa push bộ nhãn lên nhánh chung. Chỉ gửi gói chứa nhãn A cho B sau khi B đã khóa lượt của mình.
