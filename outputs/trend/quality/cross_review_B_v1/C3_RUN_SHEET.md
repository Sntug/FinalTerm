# Phiếu chuẩn bị nghiệm thu chung C3/D4

Trạng thái: **prepared_not_executed**. Không có xác nhận A/B mới. Đầu vào là H8 `7a183262…803926f`, content `95073a7c…761af6`, các bảng H9/H10/H12 cùng binding và main `90e7a220`. Bản đối soát engine của B giữ nguyên tại `outputs/trend/rag_manual_B/c3_check.md`.

| Thời gian dự kiến | Thao tác trên UI | Giá trị đối chiếu từ nguồn đã lưu | Kết quả thực tế / người kiểm |
|---|---|---|---|
| 0:00–1:00 | Trang Xu hướng, CVPR2025 → CVPR2026, 3D Reconstruction | 4/350 → 7/350, +0,86 điểm phần trăm; “chưa đủ bằng chứng” | Chưa thực hiện |
| 1:00–2:00 | Mở Chủ đề, xem bài và evidence | Kỳ/topic ID giữ đúng; số bài khác số evidence; paper mở đúng CVF | Chưa thực hiện |
| 2:00–3:15 | Mở nhóm C065/C213/C516 từ chủ đề | Mỗi nhóm 1/1 bài; hòa hạng không mang nghĩa nhóm 1 hơn nhóm 2; hạt nhân không nhất thiết viết mọi bài | Chưa thực hiện |
| 3:15–4:15 | Lần đường chủ đề → paper → author → institution | Affiliation ràng buộc đúng paper; nhiều thành viên không nhân số bài; tên và ID đối chiếu CVF/OpenAlex thực tế | Chưa thực hiện |
| 4:15–5:00 | Hỏi cặp câu B01/B02 trên trang RAG | Ngữ cảnh CVPR2026/3D Reconstruction giữ đúng; danh sách nhóm và bài khớp bảng; phân biệt phần số liệu và lời diễn giải | Chưa thực hiện |

Các paper minh họa từ hồ sơ B: PoInit-of-View (C065), GIFSplat (C213), RAP (C516). Kiểm tay cả tên hạt nhân được hiển thị và danh tính tác giả/tổ chức xuất hiện trên đường đi; ghi paper ID, author/institution ID và nguồn đối chiếu khi kiểm. Không coi trùng tên là đủ bằng chứng cùng thực thể.

Lượt hiện tại không gọi model. Nếu nhóm demo SLM sau này, cần đúng model/digest đã ghi, ghi cold/warm/cache và độ trễ riêng; ưu tiên dùng đầu ra đã lưu để đối chiếu trước. Không gọi model hoặc đổi cấu hình chỉ để điền phiếu này.

Ca biên sau tuyến 5 phút: mẫu số 0, ca không bằng chứng, một tác giả nhiều affiliation, một paper nhiều thành viên nhóm, nhóm ít bài. Dùng trường hợp đã có trong bộ kiểm; không mở thêm test giữ riêng để tìm ví dụ.

Khi đã thực hiện, nhóm lưu **phiếu mới** gồm commit, snapshot/content, ngày giờ có timezone, người A/B thực kiểm, kết quả từng bước và lỗi/giới hạn. Các trường đó hiện chưa có giá trị; không tự đánh dấu pass hay ký thay.
