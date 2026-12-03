# Bộ 10 câu RAG của A và kiểm chung 20 câu

Tài liệu chuẩn cho 10 câu A theo PLAN Sprint 3 và SPEC §6.2. Đây là kiểm nghiệm thu chức năng trên H8 đã biết, không phải benchmark ngẫu nhiên/giữ kín hay điểm chất lượng NLP. Không đổi từ điển, luật, prompt, cấu hình NLP hoặc gold/audit để làm đẹp kết quả.

## Bộ câu hỏi đã khóa

- [questions_A.jsonl](../quality/rag/questions_A.jsonl): đúng A01–A10; 2 cặp Việt/Anh dùng cùng oracle; câu theo ngữ cảnh, giảm xu hướng, nhóm, tổ chức/quốc gia và ca rỗng/ngoài phạm vi.
- [questions_A_manifest.json](../quality/rag/questions_A_manifest.json): hash câu/oracle, bộ B, H8/R1/H9/H10a/H10b và cấu hình RAG. Câu và oracle được commit trước lần đánh giá A/20 câu tại `06fd28571bfa91c6846e01abc6b350b6909aeaeb`.
- Giữ nguyên 10 câu B ở `src/rag/questions_B.jsonl`; không sửa oracle query hoặc nhãn của B. Bộ chung có 20 ID khác nhau: 4 câu 1-hop, 9 multi-hop, 3 tổng hợp, 4 ca rỗng. “1-hop” ở đây theo cách phân nhóm của bộ B, gồm đọc trực tiếp bảng chỉ số.
- Các câu bảng M1/M2/M8 có `cypher_check` độc lập để đối chiếu ID/số đếm. Nhãn Fisher/BH vẫn đọc từ H10a đã khóa, không tính ý nghĩa thống kê bằng Cypher. Ca ngoài phạm vi căn cứ SPEC, không dựng câu trả lời giả.

| ID | Nội dung | Nhóm |
|---|---|---|
| A01/A02 | Tổ chức làm Diffusion Model ở CVPR 2025, Việt/Anh | multi-hop, Q1 |
| A03/A04 | Bài toán phổ biến nhất ICCV 2025, Việt/Anh | 1-hop, M1 |
| A05 | Nhóm C065 nghiên cứu gì ở CVPR 2026 | multi-hop, Q1b |
| A06 | Quốc gia hợp tác về Diffusion Model ở CVPR 2025 | multi-hop, Q3 |
| A07 | Chủ đề giảm mạnh nhất CVPR | tổng hợp, M2 |
| A08 | Chủ đề phổ biến CVPR 2025 → nhóm làm chủ đề đó | multi-hop, M1/M8/Q1b |
| A09 | Nhóm L999 không có trong H9 | ca rỗng |
| A10 | Xếp hạng chủ đề theo trích dẫn (tiếng Anh), ngoài phạm vi | ca rỗng |

## Chạy kiểm

Dùng môi trường UI/B hiện có (Python 3.12, Streamlit/pandas/Neo4j), không cài đè môi trường NLP. `PYTHONPATH` gồm gốc repo, `quality/checks`, `handoff/mxh_contract_v2`, `src/graph`. Khôi phục H8 đúng hash theo [H10A_TREND.md](H10A_TREND.md#chạy) nếu checkout sạch.

```sh
python -B -m src.trend.rag_acceptance verify
python -B -m src.trend.rag_acceptance evaluate --out outputs/trend/rag_20_check
```

`verify` chỉ đọc file: kiểm hash câu/oracle và đầu vào, đủ 10+10 ID, cặp song ngữ và Cypher chỉ đọc. `evaluate` cần Neo4j local qua các biến `NEO4J_URI/USER/PASSWORD` theo RUN_B. Trước và sau chấm, kiểm toàn bộ content/snapshot của project đúng H8 `7a183262…`, content `95073a7c…`. Dừng nếu đang trỏ sang snapshot khác, fixture hoặc đầu ra đã có; dùng thư mục mới cho mỗi lần chạy.

Đầu tiên runner đối chiếu oracle A với Cypher/bảng đã khóa và lưu đáp án. Sau đó gọi evaluator hiện có của B cho cả A+B, không bật SLM. Không ghi đè `outputs/trend/rag/` của B.

Để B chạy bằng CLI có sẵn sau khi tự xác nhận đúng DB:

```sh
python -B -m src.rag.eval quality/rag/questions_A.jsonl src/rag/questions_B.jsonl --out outputs/trend/rag_20_B
python -B -m src.rag.eval quality/rag/questions_A.jsonl src/rag/questions_B.jsonl --out outputs/trend/rag_20_B_slm --explain
```

Lệnh thứ hai cần Ollama và là lượt đo riêng. Không gộp thời gian chưa bật SLM với thời gian bật SLM. Bộ chấm hiện tại ghi latency của **lượt hỏi cuối** trong mỗi ca nhiều lượt, không phải tổng thời gian cả hội thoại.

## Đầu ra và chấm tay

Kết quả A kiểm được giữ riêng tại [rag_20_check](../outputs/trend/rag_20_check/):

| File | Cách dùng |
|---|---|
| `expected_A.json` | Đáp án ID, số đếm, paper ID từ Cypher; các hàng M1/M2/M8 và đường đi/bằng chứng Q1/Q3 để đối chiếu |
| `answers.jsonl` | Câu trả lời thực tế, ngữ cảnh và nguồn đã dùng |
| `scores.csv` | Điểm tự động; `correct_manual`, `sources_manual` còn trắng |
| `summary.json` | Đúng/tổng theo nhóm, số ca chưa chấm, fixture, latency |
| `receipt.json` | Snapshot/content, hash câu/đầu ra/code, phạm vi đo; ghi rõ chưa chấm tay và chưa bật SLM |

B dùng bản kết quả riêng để chấm `correct_manual` và `sources_manual` theo đúng câu trả lời và bài nguồn. Kiểm cả số đếm/mẫu số/nhãn, kỳ, ID nhóm, paper ID, câu bằng chứng và trường hợp phải từ chối. `sources_ok_auto` chỉ kiểm tính nhất quán dữ liệu, không chứng minh con người đã đọc và chấp nhận nguồn. Giữ bản tự động nguyên gốc, lưu bản chấm tay riêng cùng hash/log; không điền nhãn tay khi chưa thực sự kiểm.

Receipt B tại commit `3b82083661f3204928b11d17beca97e905c19db7` được giữ nguyên: 10/10 tự động, không fixture/SLM, latency trung bình 0,248 s và tối đa 0,532 s; cột tay trắng. Bộ 10 H11 trước đó là ví dụ truy vấn, không được tính thay 10 câu RAG A.

Lượt A kiểm trên Windows đạt 20/20 tự động (4/4 trực tiếp, 9/9 multi-hop, 3/3 tổng hợp, 4/4 ca rỗng), không fixture/SLM, không ca chưa chấm. Latency cuối lượt trung bình 0,424 s, tối đa 0,781 s; không so trực tiếp với máy M1 của B. Content H8 trước/sau không đổi. Các cột chấm tay vẫn trắng.

## Trang Nhóm và phần còn lại

Trang 2b chỉ trình bày năm cột H10b: hạng, nhóm, bài có chủ đề, tổng bài nhóm, tỷ trọng trong nhóm. Các cột kỹ thuật vẫn giữ nguyên trong CSV/manifest; không thay số liệu hay mẫu số. Fixture cũ thiếu cột số chỉ hiện phần có thật, không tự điền số 0.

Minh chứng kiểm UI/browser và gói bàn giao A ở [rag_a_release](../outputs/trend/rag_a_release/). Việc đủ 20 câu tự động không tự hoàn tất chấm tay, lượt SLM, C3 chung hoặc R3/R4/R5; B/nhóm tiếp tục xác nhận các phần đó theo Plan.

Tự kiểm phần thay đổi: 140/140 test đạt, không skip; 13 luồng browser trang A/B và 6 bước demo qua trang 1/2a/2b/4 đạt, không page error. Browser tắt SLM trước khi hỏi. Đã đối chiếu `3D Reconstruction`, CVPR2025→2026, 4/350→7/350, nhãn “chưa đủ bằng chứng”, ba nhóm C065/C213/C516 đều 1/1 bài và đúng paper/evidence ID. Đây là kiểm tích hợp tự động của A; phiếu tay/SLM của nhóm vẫn cần bàn giao riêng.
