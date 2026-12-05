# Phản hồi A cho báo cáo B — ưu tiên trước bản nộp

Nguồn kiểm: main `90e7a22088d7329c4d65e446dd70c63c165012b6` (PR 41). Bản sao nguồn được kiểm theo Git blob trong `source_manifest.json`. Không sửa nguồn B, nhãn RAG, R4/R5, NLP, snapshot hay thay đổi local; không chạy model.

## Kết quả đọc chéo

`main.tex` đã ghép đúng 7 mục B, 5 mục A và `b,a` bibliography. Kiểm tĩnh toàn bộ nguồn: 55 label không trùng, mọi ref có đích, 43 khóa citation dùng đều tồn tại, không có khóa bib trùng. Đây là kiểm liên kết nội bộ; chưa phải xác minh độc lập nội dung của mọi tài liệu tham khảo.

Các số chính của H8/R5 được trình bày phù hợp phạm vi đã khai: 9.141 nút, 39.359 cạnh, 906 cạnh NLP; NER F1 61,69%; RE 9/11 precision, 9/46 recall với coverage ID 71/200 mention; R5 vẫn theo ủy quyền, chưa nghiệm thu A/B chặt. Không có lý do thay cấu hình hoặc chấm lại test từ lượt đọc chéo này.

## Cần chốt trước khi dùng PDF làm bản nộp

| Ưu tiên | Vị trí trên main nguồn | Vấn đề | Đề nghị cụ thể |
|---|---|---|---|
| 1 | `outputs/trend/rag_manual_B/manual_review.csv`, `manual_review_filled.csv` và `README.md:29`; abstract, b_requirements, b_slm_graphrag, b_conclusion | Phiếu đầu ghi 20/20, bản filled ghi 17/20; A06, B07, B08 đổi 1 → 0. README phiếu ghi chưa ký tên/ngày/hash | Nhóm xác định bản và tiêu chí được chấp nhận. Trong lúc chưa chốt, báo cả hai kết quả theo file, không ghi chung “chấm tay 20/20” như kết luận đã nghiệm thu. Không tự sửa nhãn hay tạo xác nhận |
| 1 | `b_slm_graphrag` mục lượt có SLM; `rag_20_B_slm/receipt.json` | 20/20 tự động chỉ kiểm phần số liệu. 15 đoạn diễn giải được giữ, 1 bị loại, 4 ca không gọi; A02/A04 có lỗi ngữ nghĩa lọt hậu kiểm. Cả 20 câu định tuyến bằng luật | Tách rõ điểm truy xuất, nguồn và diễn giải; giữ nhãn “diễn giải chưa chấm”. Không coi lượt này đã kiểm nhánh router SLM hoặc đã đạt chất lượng ngôn ngữ |
| 1 | `README.md:25,167,209`; `docs/RUN_B.md:174` | Vẫn ghi thiếu phần A và tên `a_ner_re.tex`, trong khi main đã có `a_ner.tex`, `a_re.tex` và a.bib | Sửa mô tả thành đủ nguồn A+B; còn cần kiểm PDF, đọc chéo và nghiệm thu. Không tạo lại các mục A |
| 1 | `docs/SPEC_trend_app.md:247`, §4.4 | “Gold test: Chưa gán nhãn” không còn phản ánh bộ 25 bài và kết quả theo ủy quyền | Ghi đã có nhãn hòa giải 25/75, nêu giới hạn provenance R4 và R5; 50 bài còn lại giữ riêng. Không đổi thành gold độc lập hoặc đạt A/B chuẩn |
| 1 | `rag_manual_B/c3_check.md:3,32–34`, D4 SPEC | Mới đối soát engine; xác nhận nhóm còn trống, chưa có kiểm tay danh tính demo | Chạy sheet C3 kèm theo trên UI và điền kết quả thật. Không dùng kiểm tự động/merge PR thay xác nhận |
| 2 | `b_conclusion.tex:42–43` | “tỷ trọng trong phần đã trích được” dễ làm hiểu mẫu số chỉ gồm bài có chủ đề | Đổi thành tỷ trọng bài được gắn chủ đề trên toàn bộ bài đủ điều kiện (n=350/kỳ), kể cả bài không có cạnh; recall thấp vẫn gây bỏ sót tử số |
| 2 | Bibliography chung `b,a` | Wilson, Benjamini–Hochberg và Qwen3 được dẫn bằng cả khóa A lẫn B, thành các mục tham khảo lặp dù không trùng khóa bib | Nhóm chọn một khóa chung cho mỗi công trình khi ghép; kiểm lại preview A nếu chuyển citation sang bib chung. Chưa tự xóa entry/citation của hai bên |
| 2 | Preamble và bảng công nghệ/runtime/pilot | Bản dựng XeTeX ban đầu có lỗi dấu do T5 và tràn bảng/đường dẫn; không phải bằng chứng native pdfLaTeX đã lỗi giống hệt | Bản kiểm riêng chuyển sang Unicode, ngắt dòng đường dẫn và giới hạn chiều rộng cột; patch bố cục đề nghị kèm theo. Cần B kiểm native Overleaf/latexmk trước bản nộp |

### Ba ca RAG cần A/B thống nhất

| ID | Phiếu gốc / filled | Lý do ghi trong filled | Điều cần thống nhất |
|---|---|---|---|
| A06 | 1 / 0 | Ba cặp đều 1/21, hòa; AE-CZ và AE-GB cùng một bài | Đúng số nhưng chưa diễn đạt hòa/đếm theo bài có được coi là câu trả lời đúng đầy đủ? |
| B07 | 1 / 0 | Ba cặp đều 1/9, có cùng bài; một nguồn chỉ nhắc chủ đề phụ | Tách tính đúng của số, nghĩa câu trả lời và mức phù hợp nguồn |
| B08 | 1 / 0 | L003 có 14 chủ đề nhưng chỉ liệt kê 6, không báo còn mục khác | Câu hỏi cần danh sách đầy đủ hay top-k? Nếu top-k, phải thông báo cắt danh sách |

Hai phiếu đều có nguồn 9/15, 6 câu không đạt và 5 không áp dụng; đó là tỷ lệ theo câu có nguồn, không phải trên mọi paper/evidence và không phải precision NLP. Chưa chọn thay B bản nào là kết quả cuối.

### Câu chữ có thể dùng tạm khi chưa chốt nhãn

> Bộ kiểm tự động đạt 20/20 về tính nhất quán của số liệu. Hai phiếu chấm câu trả lời hiện ghi 20/20 và 17/20; nhóm chưa chốt ba ca A06, B07, B08 và chưa ký xác nhận. Cả hai phiếu ghi nguồn phù hợp ở 9/15 câu có nguồn, 5 câu không áp dụng. Đoạn diễn giải SLM chưa có điểm chấm riêng.

`proposed_changes.patch` là bản sửa đề nghị trên bản sao, **chưa áp dụng** vào nguồn B. B/nhóm xem từng thay đổi trước khi dùng; phần chấm tay được diễn đạt ở trạng thái chưa chốt, không chọn hoặc sửa nhãn.

## Patch đã sửa sau phản hồi B

Đã sửa khoảng trắng trước dấu chấm phẩy trong hai abstract; giữ cột Wilson 95% là “—” và chuyển giới hạn provenance sang ghi chú; khôi phục hướng dẫn Overleaf/latexmk, tên file lịch sử và link RUN_B trong README; dẫn cả hai phiếu trong bảng yêu cầu và đoạn chấm tay; sửa câu nối, nêu rõ bỏ sót trích xuất làm thiếu tử số, và bổ sung trạng thái hai phiếu trong README RAG. Patch bố cục chỉ còn `xurl` và sửa bảng, không đưa `\sloppy` hoặc mức `\emergencystretch` của bản xem thử vào nguồn native. Bằng chứng kiểm trên bản sao: [patch_revision_validation.json](patch_revision_validation.json). B xác nhận phiếu và lý do chấm của mình; A/B thống nhất cách trình bày trước khi chốt báo cáo.

## PDF và giới hạn kiểm dựng

Trình biên dịch hiện có là Tectonic/XeTeX. Chỉ trên bản dựng kiểm: bỏ chỉ thị `\pdfoutput`, đổi bộ font T5/pdfLaTeX sang fontspec với Times New Roman/Arial/Consolas, thêm xurl và sửa cột bảng để xuống dòng. Nguồn B gốc được giữ nguyên; `proposed_layout_changes.patch` ghi đề nghị bố cục, chưa áp dụng vào repo. PDF có nhãn “BẢN ĐỌC CHÉO; RAG chưa chốt”. `build.json` ghi rõ phương pháp; chưa kiểm native `latexmk -pdf`/pdfLaTeX hoặc nộp arXiv. `validation.json` ghi kiểm render thực tế; PDF chưa phải bản đã nghiệm thu và chưa áp patch nội dung chấm tay.

PDF 42 trang và đầu vào dựng giữ nguyên từ `b783750`, không dựng lại sau sửa patch. Các thiết lập `\sloppy` và `\emergencystretch=10em` trong đầu vào đó chỉ mô tả bản xem thử cũ; không còn là đề nghị sửa nguồn native.

Đã tái kiểm riêng thống kê mô tả Diffusion của B: loại 75 ID test, còn 335 bài/kỳ; số abstract chứa chuỗi và số bài có cạnh Diffusion Model khớp cả 5 kỳ. Đây không phải đo recall/gold mới; xem `diffusion_crosscheck.json`.

## Thứ tự bàn giao

1. B xem các điểm trên và patch đề nghị; A/B thống nhất ba ca RAG, lưu đúng tên người kiểm, thời gian và hash khi thực sự chốt.
2. B áp dụng sửa câu chữ vào phần sở hữu của mình; A đọc lại PDF tích hợp sau sửa.
3. Cùng thực hiện C3/D4, phân loại lỗi phải sửa và giới hạn chấp nhận. Không bắt đầu slide trong gói ưu tiên này.
4. Sau khi chốt PDF và nghiệm thu, nhóm lưu minh chứng nộp, video dự phòng và quyết định tag. Không suy việc ngoài repo đã hoàn tất khi chưa có bằng chứng.
