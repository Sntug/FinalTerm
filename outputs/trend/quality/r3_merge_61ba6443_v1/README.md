# Ghép R3 theo sample_id — bản riêng, chưa nghiệm thu

Hai hash B gửi khớp commit 61ba644340df3d252075652573788a955b031481. Bản B có đủ 215 dòng cạnh/30 nút; chỉ 107 cạnh/15 nút assigned_reviewer=B được B điền. A có bản trợ lý hỗ trợ cũ ở h8_assisted_A_2026-12-01, chưa có biên bản A chấp nhận làm nhãn audit chính thức.

Ghép theo sample_id, chọn đúng phần mỗi người được giao và chỉ chép 5 REVIEW_FIELDS. Không lấy file B ghi đè phần A. Giữ đủ 195 cạnh primary, 20 dòng cross, 30 nút, 195 slot hòa giải. Membership, fingerprint trường bất biến, snapshot/receipt, code/config và commit mẫu gốc đã được kiểm. Không sửa phiếu canonical hoặc lịch sử nguồn; inputs/ giữ nguyên byte từng bản để truy vết.

Bản ghép có 212/215 dòng cạnh đã có nhãn (206 correct, 4 incorrect, 2 unverifiable), 3 pending; 30/30 nút có nhãn. Đây là trạng thái phiếu, không phải P_graph/P_NLP hay chứng nhận human audit hoàn tất. Reviewer của phần A vẫn ghi rõ rà tự động, không bị đổi thành tên người. Hai dòng unverifiable giữ nguyên và không bỏ khỏi mẫu số.

## Điều kiện đọc ba bài pending

RetFormer và Satellite to GroundScape thuộc 25 bài R4; nội dung hòa giải R4 v2 đã khóa nên có thể đọc bằng chứng để audit. Latent Space Super-Resolution thuộc 50 bài test còn lại. Mẫu R3 đã lấy cố định trên toàn H8, không có quy tắc loại bài gold khỏi audit; không được đổi/bỏ dòng sau khi đã thấy kết quả. Vì vậy được kiểm đúng cạnh Latent và source phục vụ R3, ghi lại mục đích/thời điểm đọc. Không thêm bài hoặc span vào R4, không chấm thêm NER/RE ngoài 25, không đưa vào từ điển/few-shot và không chỉnh NLP. Sau lần audit này không tuyên bố bài đã đọc vẫn hoàn toàn chưa từng được xem trong một đánh giá mù tương lai. Giữ riêng nghĩa là giữ riêng khỏi gold/scoring/tuning R4, không bỏ dòng mẫu audit đã khóa.

Agent bước ghép này chỉ kiểm metadata và fingerprint, chưa đọc nội dung abstract heldout để tự chấm thay B. B cần hoàn tất độc lập ba primary được giao trước khi xem nhãn cross A.

## Bàn giao và bước tiếp theo

Chỉ gửi gói pending_B_only.zip cho B ngay lúc này. KHÔNG gửi cả thư mục ghép hoặc cross_review.private.json trước khi B chấm xong ba dòng: bản riêng có nhãn A/cross có thể làm mất tính độc lập. Gói B chỉ chứa ba dòng pending từ bản chính B, scope/membership và hướng dẫn, không có nhãn/ghi chú A.

B đọc source, điền đúng review_status/error_group/review_notes/reviewer_name/reviewed_at trên ba sample_id vào phiếu đầy đủ hiện có của B, giữ nguyên các dòng khác rồi push lại. pending_B_only.csv là file tra cứu ba dòng, không thay thế phiếu đủ mẫu. Giữ edge_adjudication.csv trắng cho tới khi hai bên thật sự hòa giải.

Sau khi B trả đủ: nhập 3 nhãn theo sample_id; A đối chiếu/chấp nhận bản hỗ trợ của mình với nguồn được ghi đúng; hai bên giải quyết các bất đồng cross và hai ca unverifiable/override nếu có bằng chứng mới. Chỉ điền confirmed_by=A|B khi thực sự xác nhận. Sau đó kiểm toàn vẹn lần cuối, hoàn tất receipt R3 và mới chạy R5. Không tính precision sơ bộ hoặc tự tạo xác nhận để vượt cổng.
