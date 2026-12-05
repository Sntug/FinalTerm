# Gói đọc chéo A → B trước bản nộp

Nguồn cố định: main `90e7a22088d7329c4d65e446dd70c63c165012b6` (PR 41), rà ngày 05/12/2026. Người dùng đã cho phép tạo bản sao kiểm và đầu ra mới; không sửa nguồn B hoặc các thay đổi local có sẵn. Đây là gói phản hồi A để B review, chưa phải nghiệm thu nhóm.

## Đọc theo thứ tự

1. [A_REVIEW_FOR_B.md](A_REVIEW_FOR_B.md): các điểm cần B/nhóm chốt và câu chữ đề nghị.
2. [report_main_review.pdf](report_main_review.pdf): PDF đọc chéo **42 trang**, có nhãn bản đọc chéo ở trang đầu. Giữ nội dung nguồn, gồm cả số chấm tay đang có tranh chấp; chưa áp patch nội dung.
3. [proposed_changes.patch](proposed_changes.patch): đề nghị đồng bộ README/RUN_B/SPEC, giải thích hai phiếu RAG, sửa câu mẫu số. **Chưa áp dụng**; không sửa nhãn hoặc ký thay người.
4. [proposed_layout_changes.patch](proposed_layout_changes.patch): chỉ đề nghị `xurl` và sửa cột bảng/đường dẫn; không thêm `\sloppy` hoặc tăng `\emergencystretch` toàn tài liệu. Chưa áp vào nguồn B; cần kiểm native/Overleaf trước khi dùng. Hai patch đã kiểm riêng và áp nối tiếp theo cả hai thứ tự trên bản sao nguồn.
5. [C3_RUN_SHEET.md](C3_RUN_SHEET.md): tuyến demo 5 phút, ca biên và D4; trạng thái **prepared_not_executed**.

## Kết quả kiểm

- 64 file nguồn tải từ GitHub được kiểm theo Git blob; bản sao gốc giữ nguyên hash.
- 55 label duy nhất, mọi ref có đích; 43 khóa citation dùng đều có entry. Có công trình bị lặp giữa bib A/B (Wilson, BH, Qwen3), cần nhóm thống nhất khóa chung.
- Xác định chênh lệch ba ca A06, B07, B08: phiếu gốc 20/20, filled 17/20; nguồn cả hai 9/15, 5 không áp dụng. Chưa chốt tiêu chí hoặc ký xác nhận.
- Thống kê mô tả Diffusion ngoài 75 ID test khớp B trên đủ 5 kỳ, 335 bài/kỳ; không phải gold/recall mới, không đổi NLP/ngưỡng.
- PDF đọc chéo đã render và xem 42/42 trang; log không còn Overfull, thiếu glyph hoặc ref chưa giải quyết, text không vượt biên trang. Còn cảnh báo Underfull/khoảng trắng và các trang float, không diễn giải là kiểm typography native đã đạt.

Chi tiết và hash: [patch_revision_validation.json](patch_revision_validation.json) (kiểm patch sau phản hồi B), [validation.json](validation.json), [source_manifest.json](source_manifest.json), [static_review.json](static_review.json), [diffusion_crosscheck.json](diffusion_crosscheck.json), [files.json](files.json).

Patch đã sửa theo phản hồi B: khôi phục hướng dẫn dựng PDF và tài liệu lịch sử trong README; đưa provenance về cột ghi chú của SPEC; dẫn cả hai phiếu RAG và bổ sung README phiếu; sửa câu nối và nêu rõ recall thấp có thể làm thiếu tử số. Nhãn và lựa chọn phiếu cuối vẫn để B/nhóm xác nhận.

## Giới hạn của PDF

Máy không có pdfLaTeX/latexmk, nên bản kiểm dùng Tectonic/XeTeX: thay preamble pdfTeX/T5 bằng fontspec với font Windows, thêm xurl và chỉnh bảng trong bản sao. [build.json](build.json) và [build_input_preview.tex](build_input_preview.tex) lưu cách dựng. Phông/pagination có thể khác bản native; B cần build Overleaf hoặc `latexmk -pdf` sau khi thống nhất patch. Không coi PDF này là minh chứng nộp arXiv hoặc bản nhóm đã duyệt.

R3/R4/R5, nhãn gốc, raw, graph, code/cấu hình NLP và các gói lịch sử giữ nguyên. Không gọi model, chạy lại R5 hoặc thực hiện C3 trong lượt này. Phần còn cần con người: thống nhất ba ca RAG và rubric, chốt nguồn/diễn giải, cùng chạy UI và kiểm danh tính demo, rồi xác nhận bản nộp.

PDF 42 trang và `build_input_preview.tex` giữ nguyên từ commit `b783750`; không dựng lại trong lượt sửa patch. Bản dựng đó có `\sloppy` và `\emergencystretch=10em` phục vụ kiểm XeTeX, nhưng hai thiết lập này không còn trong đề nghị sửa nguồn native. PDF chưa phản ánh patch nội dung mới hoặc kết quả dựng native của patch bố cục đã sửa.
