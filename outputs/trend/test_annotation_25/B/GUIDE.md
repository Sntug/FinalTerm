# Gán nhãn độc lập 25 bài test

## Phạm vi và tài liệu chuẩn

Mỗi người gán toàn bộ cùng 25 abstract trong `test_subset_25.csv`: 5 bài/kỳ, giữ nguyên danh sách và thứ tự đã khóa. Không chia A/B thành hai nửa. H4 vẫn có 100 bài; 50 bài test còn lại tiếp tục giữ riêng. Văn bản trong bộ phiếu là abstract CVF đã chuẩn hóa đúng phiên bản H5; chỉ gán trên `normalized_text`, không gán tiêu đề, URL hoặc đọc dự đoán để tìm nhãn.

Tài liệu này tổng hợp các quy ước đã thống nhất khi hòa giải dev, SPEC §4.4 và vòng hậu xử lý cuối. Không thêm quy tắc từ nội dung test. Từ điển, prompt, cấu hình và luật NLP đã khóa giữ nguyên. Nhãn người gán phải phản ánh văn bản, kể cả những thực thể bộ lọc có thể bỏ sót.

## Mở và dùng phiếu

1. A giải nén gói A, B giải nén gói B vào thư mục riêng. Mở `label.html` bằng Chrome/Edge/Safari trên máy tính. Không cần server, Ollama hoặc mạng. Trang chỉ hỗ trợ nhập tay, tính offset và tra danh mục do người gán chủ động chọn; không có gợi ý thực thể hay quan hệ.
2. Chọn bài, đọc toàn bộ abstract. Bôi đen đúng cụm trong khung văn bản; kiểm lại `evidence_text` và `[start_char,end_char)`. Chọn `entity_type`, tên và quan hệ theo ngữ cảnh. Tra ID thủ công trong danh mục v3 nếu cần; để ID trống khi chưa khớp đủ nghĩa. Nhấn **Lưu nhãn** cho từng lần nhắc.
3. Ghi chỗ chưa chắc vào ghi chú của bài. Nhấn **Đã đọc xong bài này** sau khi tự rà đủ. Bài không có nhãn vẫn phải được xác nhận đã đọc; trang sẽ ghi `completed_empty`. Không tạo dòng thực thể trống hoặc thực thể NONE.
4. Tải **Bản sao JSON** sau mỗi phiên. Trình duyệt có thể lưu tạm vào localStorage, nhưng file JSON mới là bản sao để chuyển máy/khôi phục. Không đổi trình duyệt, profile hoặc đường dẫn gói mà không sao lưu. Nút nhập JSON chỉ nhận bản sao cùng gói và đúng người gán.
5. Khi đủ 25 bài, xuất `annotations_A.csv`/`annotations_B.csv` và `test_tracking_A.csv`/`test_tracking_B.csv`. CSV UTF-8, null biểu diễn bằng ô rỗng. Dùng trang HTML để nhập, không dựa vào số ký tự hiển thị trong Excel/Word.

Các file CSV sẵn trong gói là phiếu trắng: annotations chỉ có header; tracking có 25 dòng `not_started`. Trang HTML xuất file mới vào Downloads, không tự ghi đè các phiếu trong thư mục giải nén.

## Thực thể và span

- `Task`: tên bài toán hoặc mục tiêu nghiên cứu cụ thể được gọi tên. `Method`: mô hình, thuật toán, kỹ thuật, phương pháp huấn luyện hoặc module/loss có tên và có ý nghĩa kỹ thuật. `Dataset`: bộ dữ liệu hoặc benchmark được gọi tên cụ thể, kể cả bộ do bài giới thiệu.
- Gán các lần nhắc thực thể hợp lệ cả trong bối cảnh/nghiên cứu trước; quan hệ của lần nhắc đó có thể rỗng. Cùng một cụm lặp nhiều lần phải có các dòng và offset riêng.
- Lấy cụm ngắn nhất còn đủ nghĩa. Bỏ hậu tố mô tả như method/mechanism/model khi chỉ là mô tả; giữ khi thuộc tên khái niệm. Giữ bổ ngữ làm đổi bài toán hoặc thuộc tên đã định hình, như zero-shot/one-shot khi cần để giữ đúng nghĩa; không áp quy tắc xóa mọi từ bổ nghĩa.
- Tên đầy đủ và acronym ở cuối trong ngoặc là hai span riêng nếu mỗi phần gọi cùng khái niệm. Acronym chen giữa tên đầy đủ được giữ trong một span khi tách sẽ làm tên không liền mạch.
- Không tách thực thể lồng bên trong tên riêng của một thực thể khác. Cụm mô tả thông thường có tên bài toán bên trong không tự động là tên riêng; xét đúng ngữ cảnh.
- Không gán thành phần chung như encoder/head, cụm chung như “OOD datasets”, hiện tượng, đầu vào/đầu ra, URL hoặc động từ thường. Danh động từ chỉ được gán khi chính cụm đó được dùng làm tên bài toán. Metric chỉ để báo kết quả không gán; loss/đại lượng có tên được dùng như kỹ thuật của phương pháp có thể là Method.
- Thuật ngữ kỹ thuật viết thường vẫn có thể là thực thể. Việc nhánh NLP đã khóa tắt luật bổ sung kỹ thuật viết thường không phải lý do bỏ nhãn người.
- Offset đếm ký tự Unicode từ 0, đầu đóng/cuối mở; luôn phải có `normalized_text[start_char:end_char] == evidence_text`. Không sửa chữ hoa, dấu, khoảng trắng hoặc nối span rời nhau. Trang HTML đếm theo Unicode code point, kể cả ký tự ngoài BMP.

## ID và tên

`dictionary_v3.json` là bản sao nguyên byte từ từ điển đã khóa, có 137 ID. Tên file gốc còn chứa “draft” chỉ để giữ nguyên hash; không dùng đó làm lý do thay đổi danh mục.

- Khớp đúng khái niệm, nghĩa và loại mới điền ID; dùng đúng tên chuẩn của ID. Không suy phiên bản ImageNet từ độ phân giải, không đồng nhất các acronym trùng chữ nhưng khác nghĩa. Alias ngắn cần đọc ngữ cảnh, đặc biệt CL, SD, SAM, PET, ICL và DPO.
- Biến thể Task có thể ánh xạ về mục cha đã duyệt nếu vẫn là cùng bài toán. Mô hình/phương pháp có tên riêng không được tự nhận ID kiến trúc cha chỉ vì chứa alias của kiến trúc đó.
- Không có ID phù hợp: để `entity_id` rỗng, vẫn gán span/loại/tên/quan hệ đúng. Không tạo ID mới, không sửa hoặc thêm alias vào v3. Tên mới dùng tên tiếng Anh đầy đủ nhất được abstract cung cấp, thống nhất hoa thường và số ít khi không làm đổi tên riêng; giữ đúng cách viết của tên riêng/acronym. Điểm chưa rõ ghi chú để hòa giải.
- Phân loại theo ngữ cảnh. Ví dụ Test-Time Adaptation được bài dùng như một kỹ thuật có thể là Method với ID rỗng vì mục v3 cùng tên ở Task. Adversarial Training trong v3 chỉ là huấn luyện tăng robustness trên đầu vào nhiễu/tấn công; loss đối kháng căn phân phối không nhận ID này.

## Quan hệ cho từng lần nhắc

| Loại | Quan hệ | Khi điền |
|---|---|---|
| Task | STUDIES_TASK | Chính bài nghiên cứu, giải quyết hoặc đánh giá bài toán đó |
| Method | USES_METHOD | Tác giả đề xuất, triển khai, dùng lại, sửa, tinh chỉnh hoặc chạy phương pháp trong pipeline/thí nghiệm |
| Dataset | EVALUATED_ON | Tác giả đánh giá phương pháp trên dữ liệu đó |

Để quan hệ rỗng nếu lần nhắc chỉ định nghĩa, bối cảnh, nghiên cứu trước, so sánh, phủ định, dự định hoặc chưa đủ bằng chứng. Một mô hình chỉ bị phân tích/tấn công/bảo vệ chưa chứng minh tác giả dùng nó như phương pháp. Một dataset chỉ được giới thiệu, tạo ra hoặc dùng huấn luyện chưa chứng minh có đánh giá trên đó. “Similar to …” chỉ so sánh thì quan hệ rỗng.

NER và RE tách nhau: có thực thể không có nghĩa có quan hệ. Vẫn gán quan hệ đúng khi ID rỗng. P/R/F1 RE chính chỉ tính khóa có ID; phần ID rỗng báo độ phủ riêng, không ép ánh xạ để tăng số khóa.

## CSV và kiểm trước bàn giao

Header giữ đúng bản gold đã hòa giải, gồm 14 cột (entity_name đứng trước entity_id):

```text
annotator,annotation_origin,split,venue_edition,paper_id,text_version_id,normalized_text_sha256,start_char,end_char,evidence_text,entity_type,entity_name,entity_id,relation_type
```

Lượt này dùng `annotator=A` hoặc `B`, `annotation_origin=manual_independent`, `split=test`. Các trường binding được trang chép từ văn bản nguồn. Chỉ khai nguồn nhãn này khi tự gán thủ công độc lập; không dùng nhãn/dự đoán có sẵn rồi đổi tên nguồn. Việc dùng trang nhập liệu và tự chọn mục từ điển không tạo nhãn tự động.

Kiểm bằng Python 3.10+ chuẩn, không cần cài thư viện. Chạy trong thư mục gói, trỏ tới các file đã xuất nếu chúng đang ở Downloads:

```sh
python verify_labels.py --annotations annotations_B.csv --tracking test_tracking_B.csv
```

A thay B bằng A. Windows có thể dùng `py -3` thay `python`; macOS dùng `python3` nếu không có lệnh `python`. Trong lúc đang làm, thêm `--allow-incomplete` để kiểm bản dở; kết quả bản dở không chứng minh đã gán xong. Script chỉ kiểm cấu trúc, hash/binding, span, ID/loại/tên, quan hệ và tracking; không suy thực thể, không chấm độ đúng nội dung và không tự xác nhận hoàn thành.

## Gửi lại và hòa giải

Mỗi người giữ riêng nhãn, tracking, ghi chú và bản sao JSON cho đến khi cả hai hoàn thành lượt độc lập. Chỉ trao đổi lỗi công cụ/nguồn và quy ước chung; không trao đổi nhãn của bài test cụ thể trong lúc người kia còn gán. Không push nhãn đã điền lên nhánh chung hoặc gửi trước để tránh lộ nhãn.

Khi cả hai báo xong, mỗi người bàn giao CSV nhãn, CSV tracking và JSON backup; ghi hash SHA256 của hai CSV trước khi hòa giải. Giữ nguyên hai bản gốc, tạo bản hòa giải test riêng và log bất đồng. Không ghi đè `data/gold/adjudicated.csv` vì đó là dev. Bất đồng chưa có quy ước rõ được ghi riêng khi hòa giải; không sửa từ điển, prompt hoặc luật NLP theo kết quả test. Quy trình chấm và audit sau H7/H8 theo `docs/QUALITY_PLAN_A.md`.

## Tái tạo bộ phiếu từ repo

Dùng môi trường H7 đã ghim spaCy/PYTHONPATH, đủ H3/H4/H5/raw và cấu hình khóa. Chạy từ gốc repo:

```sh
python -B -m src.gold.annotation_kit
python -B -m unittest -q src.gold.test_annotation_kit src.gold.test_test_subset
```

Gói nằm ở `outputs/trend/test_annotation_25/`, mỗi người một thư mục và một ZIP riêng. Generator xác minh freeze, lựa chọn 25 bài, hash nguồn và từ điển; lọc ID trước khi mở HTML. Chỉ đọc đúng 25 raw abstract được chọn, không đọc cache SLM hoặc predictions và không sửa file khóa. Chạy lại cho cùng byte hoặc từ chối ghi đè gói khác; không sửa gói trắng đã bàn giao để cập nhật nhãn.
