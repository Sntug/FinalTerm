# Ba dòng pending của B — không kèm nhãn A

Được đọc bằng chứng cho RetFormer và Satellite to GroundScape sau khi R4 v2 đã khóa. Latent Space Super-Resolution thuộc 50 test còn lại nhưng là cạnh đã chọn cố định ở R3: được đọc đúng source để chấm cạnh R3, ghi review_notes là audit-only ngoài tập R4 25 bài và thời gian đọc. Không thêm bài/nhãn vào R4, không dùng để chỉnh luật/từ điển/prompt, không chấm NER/RE thêm và không đổi mẫu R3.

Chấm độc lập ba dòng trước khi xem nhãn/cross A. pending_B_only.csv chỉ trích từ phiếu của chính B để tra cứu. Cập nhật 5 trường review vào file đầy đủ hiện có theo sample_id; không dùng file 3 dòng ghi đè phiếu 215 dòng, không sửa trường bất biến. Nếu thật sự không đủ bằng chứng, ghi unverifiable kèm lý do cụ thể; không dùng trạng thái đó chỉ để né đọc bài test.

Push lại hai phiếu đầy đủ khi hoàn tất, gửi SHA256; edge_adjudication.csv giữ trắng tới khi hòa giải. Gói này không có nhãn A và không đề xuất đúng/sai cho ba cạnh.
