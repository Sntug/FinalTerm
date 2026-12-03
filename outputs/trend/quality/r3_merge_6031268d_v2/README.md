# R3: B đã hoàn tất, bản ghép v2 chờ chốt phía A và một ca cross

B commit 6031268dd41abbf56c1de7d63eb32ca64c2098b9 khớp hai SHA256 đã gửi. Chỉ ba sample_id trước đây pending được thay năm trường review; 104 dòng đã chấm khác của B không đổi. node_sample.csv nguyên byte. Ghép vào bản A/B riêng theo sample_id; không ghi đè phiếu canonical, manifest, raw hoặc H8.

B đủ 107/107 cạnh (102 correct, 5 incorrect), 15/15 nút correct. Bản ghép 215/215 dòng cạnh có nhãn: 208 correct, 5 incorrect, 2 unverifiable; 30/30 nút có nhãn. Giữ 195 primary + 20 cross và 195 slot hòa giải; cross không tăng mẫu số. Đây chỉ là trạng thái phiếu, không phải P_graph/P_NLP.

## Đọc nguồn và giới hạn

RetFormer được hỗ trợ ngay trong abstract đã khóa. Latent chỉ kiểm câu evidence đã lấy mẫu, không mở abstract/bài gốc hoặc gán thêm NER/RE. Nhật ký giữ hai mốc B báo: câu nguồn xuất hiện khoảng 17:51 trước khi được phép; từ 18:40 mới đọc để chấm. Timestamp CSV 19:02:49+07:00 là giờ ghi nhãn, không được dùng thay giờ tiếp cận đầu tiên. Lịch sử là tự báo của B, không phải lịch sử máy được công cụ chứng minh. Không tuyên bố Latent hoàn toàn chưa từng được xem sau lần đó. R4 vẫn đúng 25 bài; không mở rộng tập gold, đổi luật, model hoặc snapshot.

Satellite giữ nhãn incorrect của B. Mục 2.1 bài gốc phân biệt bài toán cross-view với các phương pháp NVS thông thường; source_checks.json ghi nguồn và giới hạn diễn giải. Không sửa ontology hoặc gold R4 từ kết quả audit.

## Còn lại trước khi chạy R5

1. Phần A vẫn là lượt hỗ trợ tự động 108 cạnh + 15 nút; cần A đối chiếu/chấp thuận rõ nguồn đó. A_adoption.template.json cố ý để accepted=false, tên và thời gian trống. Không tự đổi reviewer thành tên người hoặc khai gán tay từ đầu.
2. Có một cặp cross bất đồng: COLLABORATED_WITH Kingsoft (China) — HUST. A trợ lý để unverifiable vì Kingsoft Office/cấp tổ chức; B chấm correct. Cần bằng chứng hoặc chính sách định danh đã có để quyết định, không chỉ dựa vào cùng bài/weight. adjudication_needed.json giữ hai nhãn gốc, không ghi quyết định thay A/B. Hai ca unverifiable của A vẫn giữ trong mẫu.
3. Khi A/B thực sự chốt, điền đúng slot primary trong edge_adjudication.csv: nhãn cuối, lý do, người hòa giải, thời gian và confirmed_by=A|B. Hiện cả 195 slot vẫn trắng; bộ tổng hợp đã từ chối đúng vì bất đồng chưa giải quyết. Sau đó mới hoàn tất receipt audit và R5.

Không có precision hay điểm R5 trong gói này. All rows graded không đồng nghĩa R3 hoàn tất. Hai lượt gốc hiện đã được lưu/niêm phong nên có thể chia sẻ bản ghép cho hòa giải, với nguồn trợ lý A được giữ rõ.
