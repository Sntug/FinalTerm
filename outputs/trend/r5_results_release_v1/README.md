# Bàn giao kết quả R5 và mục đánh giá chất lượng R7 của A

Tài liệu chuẩn: [R5_EVALUATION.md](../../../docs/R5_EVALUATION.md). Mục báo cáo: [a_quality.tex](../../../report/trend/sections/a_quality.tex), ghép bằng `\input{sections/a_quality}`; khung và mục B giữ nguyên.

- Kết quả thật: [result.json](../quality/r5_delegated_7ec03585_v1/result.json), scope `user_authorized_assisted_audit`; giữ `project_quality_claim=false` và `strict_official_AB_complete=false`. Quyết định Kingsoft theo ủy quyền nằm ở [receipt R3](../quality/r3_delegated_7ec03585_v1/receipt.json), không tạo xác nhận audit cuối của B.
- Nguồn A/B R3/R4, hồ sơ chấp thuận/giới hạn độc lập và gói lịch sử cần truy vết được giữ nguyên byte. [files.json](files.json) liệt kê chính xác các file công bố; không đưa bản kiểm kê workspace local hoặc file tạm vào gói này.
- [PDF xem trước R7](../quality/r7_a_quality_v1/a_quality_preview.pdf) và validation/source refs đi kèm là bản công bố phục vụ review; manifest gói local có kèm inventory không được công bố như một gói đầy đủ.
- [Kiểm R6/RAG v1](../quality/r6_rag_h8_check_v1/README.md) là kiểm lịch sử trên checkout `1b85ecbff7ff1e37b2d7caaf4503eedd8df8597c`, trước khi hợp nhất PR 36. Nó kiểm đầu ra 10 câu B cũ; không dùng kết luận thiếu 20 câu/B02 của bản đó làm trạng thái hiện tại sau PR 36. Nguồn ở trạng thái kiểm có thể đối chiếu bằng Git tại checkout này; bảng H8 khôi phục từ ZIP khóa.

## Tái lập và giới hạn

Trên checkout sạch, kiểm checksum rồi khôi phục H8 bằng `outputs/trend/h8_lock_7a183262.zip` theo [QUALITY_PLAN_A.md](../../../docs/QUALITY_PLAN_A.md). Không giải nén đè dữ liệu local hoặc snapshot khác. Dùng đúng môi trường NLP đã khóa, không cài/đổi thư viện và không gọi lại SLM:

```powershell
$env:PYTHONPATH='.;quality/checks;handoff/mxh_contract_v2;src/graph'
.venv-a4/python.exe -B -X utf8 outputs/trend/quality/r3_delegated_7ec03585_v1/evaluate.py --receipt outputs/trend/quality/r3_delegated_7ec03585_v1/receipt.json --out outputs/trend/quality/r5_replay_check
```

Output mới phải khớp `result.json` đã công bố. Cổng A/B chuẩn `src.gold.r5 score` giữ nguyên; receipt ủy quyền không giả cổng chuẩn đạt. Unverifiable vẫn ở mẫu số; RE có ID phải đi kèm coverage; không diễn giải P_graph >90% thành kết luận toàn dự án đạt hoặc chỉnh luật theo test.
