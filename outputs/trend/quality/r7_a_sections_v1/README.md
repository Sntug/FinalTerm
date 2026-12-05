# Bàn giao các mục báo cáo A

Nguồn: main `cc171ef6` và H8 khóa. Chỉ soạn báo cáo từ đầu ra đã có; không gọi model, chạy lại điểm hay chỉnh luật theo test. Preview 8 trang chỉ gồm phần A, chưa phải báo cáo nhóm đã duyệt.

B ghép từ `report/trend/main.tex`:

```tex
\input{sections/a_data}
\input{sections/a_ner}
\input{sections/a_re}
\input{sections/a_quality}
\input{sections/a_trend}
% Thêm a vào bibliography chung, ví dụ:
\bibliography{a,b}
```

Cần font hỗ trợ tiếng Việt, `booktabs`, `graphicx`, `hyperref` hoặc `url`. Giữ bibliography style của B; không khai bibliography lần hai nếu main đã có. Citation A có tiền tố `a`. Wrapper `a_sections_preview.tex` chạy từ gốc repo, không phải `main.tex` của B. Đường dẫn hình hỗ trợ chạy từ gốc repo hoặc từ `report/trend/`.

- `coverage.csv`: bài riêng biệt của 5 kỳ, mẫu số 350/kỳ; 12 file nguồn H8 khớp hash, đối chiếu H9/H10a. OpenAlex matched khác tác giả định danh và affiliation.
- `examples.json`: 1 TP, 2 FP, 2 FN NER và 2 FP, 2 FN RE từ ledger R5; ngữ cảnh NER theo text version và offset gốc, không chấm lại.
- `provenance_correction.json`: đính chính lời khai chuyển tiếp về nhãn B theo review mới người dùng cung cấp, không tự tạo receipt B hoặc chứng nhận độc lập.
- `validation.json`: kiểm compile, refs/bib, bảo toàn file và render 7/8 trang. Không tràn lề, thiếu glyph hay reference chưa giải quyết; còn Underfull ở đoạn hash đã xem không cắt chữ.
- `files.json`: hash byte được công bố trong Git. Riêng `a_quality.tex` chuẩn hóa CRLF → LF khi tạo blob để diff chỉ hiện thay đổi nội dung; file local giữ nguyên CRLF. Các file khác dùng byte gốc.
- `umap_figure.json`: binding H12, hash tọa độ và mô tả phép vẽ. PDF/PNG ở `report/trend/figures/a_topic_umap.*`; chỉ dựng hình từ 121 tọa độ, không chạy lại embedding/UMAP hay model. Script vẽ cần Matplotlib và NumPy trong môi trường vẽ riêng.

Các gói R4/R5, manifest công bố và preview R7 cũ giữ nguyên như lịch sử; phiên bản này ghi hash mới của `a_quality.tex`. R5 vẫn là `user_authorized_assisted_audit`, `strict_official_AB_complete=false`, `project_quality_claim=false`. B/nhóm tiếp tục đọc chéo, ghép phần B và kiểm PDF chung; không sửa lịch sử để xóa mâu thuẫn provenance.
