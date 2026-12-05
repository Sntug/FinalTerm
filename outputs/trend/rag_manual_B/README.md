# Chốt tay 20 câu hỏi đáp trong khoảng 20 phút

Thư mục này chuẩn bị sẵn phiếu để người chốt tự kiểm 20 câu A01-A10, B01-B10. Hệ thống đã được chạy tự động trên đúng H8 (snapshot 7a183262..., content 95073a7c...); các lượt chạy ở `outputs/trend/rag_20_B` (không SLM) và `outputs/trend/rag_20_B_slm` (có SLM). Các cột `correct_manual`, `sources_manual`, `ghi_chu` đã được điền; chưa ký xác nhận (tên người chấm, ngày, hash file).

## File

| File | Dùng để |
|---|---|
| `manual_review.html` | Đọc trên trình duyệt: câu hỏi, câu trả lời, bài nguồn có link, câu bằng chứng, gợi ý đối chiếu. Chỉ đọc |
| `manual_review.csv` | Mở bằng Excel hoặc Numbers, điền ba cột cuối. File lưu chữ UTF-8 có BOM |
| `c3_check.md` | Đối soát cặp demo C3; mục "Xác nhận của nhóm" để trống |

## Cách làm

1. Mở `manual_review.html`, đọc từng thẻ theo thứ tự. Mỗi thẻ mất khoảng một phút.
2. Với mỗi câu, kiểm bốn việc: số đếm và mẫu số khớp bảng; kỳ (CVPR2025, ICCV2025...); mã nhóm hoặc tên tổ chức; bài nguồn có thật sự nói về chủ đề không (mở link, đọc tiêu đề, abstract, câu bằng chứng).
3. Với câu từ chối (A09, A10, B09, B10): kiểm hệ thống có nên từ chối không.
4. Trong `manual_review.csv`, điền:
   - `correct_manual`: 1 nếu câu trả lời đúng, 0 nếu sai.
   - `sources_manual`: 1 nếu các bài nguồn chính đúng chủ đề, 0 nếu có bài sai; để "n/a" với câu từ chối hoặc không có bài nguồn.
   - `ghi_chu`: lý do ngắn, nhất là khi chấm 0 hoặc nghi ngờ.
5. Cột `goi_y_correct`, `goi_y_sources`, `ly_do_goi_y` là gợi ý đối chiếu có sẵn, không phải nhãn. Người chốt có thể không đồng ý. Dòng nào gợi ý "nghi ngờ" nên xem kỹ trước (A03, A04, A07, B01, B03, B06, B07).
6. Lưu bản đã điền thành file riêng (ví dụ `manual_review_filled.csv`), giữ nguyên bản gốc. Khi ký xác nhận, ghi tên người chấm, ngày và hash file.

## Lưu ý

- Bài Jeong (CVPR 2025, Latent Space Super-Resolution for Higher-Resolution Image Generation with Diffusion Models) thuộc tập test giữ riêng. Nó xuất hiện ở A01 và A02. Phiếu chỉ ghi tiêu đề và link, không ghi abstract hay bằng chứng của bài này; người chốt tự quyết có mở bài này hay không.
- Gợi ý "nghi ngờ" của A07 nói về ý nghĩa của mức giảm Diffusion Model (21 -> 2 bài), xem cột `ly_do_goi_y`.
- Số trên đây là kiểm chức năng trên mẫu đã biết, không phải điểm chất lượng độc lập. Kết quả chấm tay theo `manual_review_filled.csv`: câu trả lời 17/20 (A06, B07, B08 chấm 0), bài nguồn 9/15 câu có bài nguồn, 5 câu không áp dụng. `manual_review.csv` là lượt chấm sớm hơn, ghi 20/20; không có bằng chứng hai lượt chấm độc lập.

## Chấm đoạn diễn giải SLM (bản chưa duyệt)

Phiếu `slm_explanation_review.csv` (UTF-8 có BOM) chấm trường `explanation` của lượt `outputs/trend/rag_20_B_slm`, đối chiếu với phần số liệu tất định `text` của cùng câu và phiếu chấm tay. Hậu kiểm tự động chỉ kiểm ID và số, nên phiếu này kiểm phần nghĩa.

- Rubric: 1 điểm khi mọi khẳng định trong đoạn đúng với dữ liệu và không gán nghĩa sai cho con số; 0 điểm khi có ít nhất một khẳng định sai, bịa, hoặc nói quá dữ liệu (xu hướng khi nhãn là chưa đủ bằng chứng, sai đơn vị, sai kỳ, sai tên, trình bày một mục trong nhóm hòa như toàn bộ đáp án).
- `loai_loi`: `khong`; `mo_ho` (diễn đạt dễ hiểu lệch nhưng không sai, vẫn 1 điểm); `bia_nghia` (gán nghĩa không có cho con số hoặc tiêu đề, như gọi "2/21" là nhãn bằng chứng); `sai_pham_vi` (khẳng định phạm vi sai); `n/a` (không có đoạn diễn giải).
- Kết quả: 11/15 đoạn được 1 điểm. Chấm 0: A02, A04 (`bia_nghia`), A06, B07 (`sai_pham_vi`). B05, B08 được 1 nhưng ghi `mo_ho`. 5 câu `n/a`: A09, A10, B09, B10 từ chối; A07 bị hậu kiểm bỏ phần diễn giải.
