# R4 v2: áp dụng review B

Nội dung hòa giải R4 gồm 309 nhãn/25 bài và 93 quyết định. Mở review.html: xanh là R4D024/R4D025/R4D077 đã sửa theo B; vàng là bảy quan hệ được kiểm lại và giữ nguyên v1. Không sửa ngược gói v1 hoặc hai bộ nhãn gốc.

Canonical: test_adjudicated.csv, test_tracking_adjudicated.csv, decisions.json. Nhãn cuối dùng manual_adjudicated theo schema; việc agent hỗ trợ đề xuất và kiểm hòa giải được công khai ở review_receipt.json. Bộ A/B gốc ở inputs/ giữ nguyên byte. Khai báo độc lập là tự khai/báo lại từ người dùng; công cụ không chứng nhận được nguồn hay độ đúng nội dung.

## Phạm vi xác nhận và thời gian

B review được người dùng chuyển tiếp: đồng ý 90 mục và yêu cầu đúng ba sửa. Người dùng A yêu cầu kiểm rồi làm theo; agent kiểm cả ba sửa và bảy quan hệ, áp dụng đúng ba thay đổi. confirmed_by=A|B trong log ghi nhận phạm vi chấp thuận nội dung đó, không giả chữ ký trực tiếp của B hoặc chữ ký mật mã trên hash file v2. reviewed_at/completed_at và thời điểm ghi nhận confirmation là thời điểm thực tế agent áp dụng/lưu biên bản; không bịa giờ B đọc hoặc trả lời. Nguồn thông điệp và ảnh gốc nằm ở evidence/.

R4D080 được giữ vì cả câu báo extensive experimentation và validate effectiveness across diverse generation models, trong bối cảnh text-to-video models; potential nói về triển vọng cải tiến. Đây là ca ít tường minh, đã ghi rõ trong seven_relations_review.json. Bảy quan hệ đã có trong v1 và A; việc giữ chúng không phải thêm bảy quan hệ vào v2. Chỉ R4D077 thêm một khóa gold RE có ID so với v1; không diễn giải thay đổi này như cải thiện điểm model.

## Kiểm và bước tiếp theo

validation.json ghi kiểm schema/span/ID/tracking và reconcile đủ 93 khóa đạt. r5_receipt.pending_R3.json đã điền phần R4 cùng bằng chứng và hash, nhưng phần audit vẫn pending: không được chạy score hoặc điền xác nhận audit nếu chưa có phiếu đã chấm/hòa giải thật.

Phiếu R3 hiện hành trên máy vẫn trắng: 215 dòng cạnh (195 primary + 20 cross), 30 nút và 195 slot hòa giải đang pending_review. Tiếp theo nhập các phiếu A/B đã chấm, kiểm membership/fingerprint/hash và hòa giải R3; sau đó hoàn tất receipt mới chạy R5. Không đọc dự đoán H7 hoặc gọi lại model trong bước R4 này. Không sửa gold dev, H4/H7/H8, NLP, từ điển hoặc luật theo test.

Để tái kiểm phần R4 bằng code hiện hành: dùng src.gold.r5.load_gold với receipt này và đúng 25 paper/dictionary từ kit A; không gọi official/score khi R3 chưa đủ. Gói giữ đường dẫn dự kiến outputs/trend/quality/r4_reconciliation_07f7485f_v2/ khi giải nén vào repo.
