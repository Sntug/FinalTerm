# Nhãn A do agent tạo, chờ đối chiếu

Đúng 25/75 bài test đã khóa, abstract-only. Chỉ đọc gói A và từ điển v3; không đọc dự đoán H7/cache SLM hay nhãn B trước khi chốt bản này. Không có xác nhận gán tay của người dùng.

- `annotations_A_model.csv`: 14 cột chuẩn, nguồn `model_generated`; ID không khớp để rỗng.
- `test_tracking_A_model.csv`: 25 bài, trạng thái hoàn thành chỉ nói lượt agent; notes ghi rõ không phải xác nhận con người.
- `review_A.html`: mở trực tiếp để đối chiếu abstract và bảng span/loại/ID/quan hệ.
- `review_notes_A.json`: các ca chưa chắc, tất cả còn chờ đối chiếu/con người; không giả vờ chắc chắn sau nhiều lượt review.
- `structural_check.json`: kiểm schema/binding/span/từ điển, không chứng nhận nội dung đúng.
- `annotation_plan_A.json`: quyết định gán nhãn của agent, không phải luật NLP mới; không được đưa vào pipeline NLP đã khóa.

Giữ riêng nhãn B và hai bản gốc theo hash. Sau khi B niêm phong bản model-generated của B, so khóa span/type và so ID/quan hệ; đọc lại abstract cho mọi bất đồng, đồng thời rà cả các nhãn đồng thuận vì có thể cùng sai. Không đọc H7 để hòa giải gold theo đầu ra model cần đánh giá.

Manual R4/R5 checker hiện hành cố ý từ chối nguồn này. Muốn dùng làm tập tham chiếu AI-assisted phải ghi rõ thay đổi phương pháp/giới hạn trong thỏa thuận A/B và báo cáo; không đổi nguồn thành manual_independent hoặc tự điền chữ ký con người. Chưa chạy điểm R5 thật, chưa có gold đã hòa giải. Không sửa gói phiếu trắng, raw, H4/H7/H8, từ điển hay cấu hình NLP.
