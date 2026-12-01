# Chấm câu hỏi GraphRAG

Tệp câu hỏi (JSONL, mỗi dòng một câu): `id`, `group` (`1-hop`, `multi-hop`, `aggregate`, `empty`), `lang` (`vi`, `en`), `pair_id` (cặp Việt/Anh, tùy chọn), `turns` (danh sách câu hỏi trong cùng hội thoại, câu cuối được chấm), `expected_intent`, `oracle`.

`oracle` là một trong ba dạng:

- `{"table": "...", "query": "...", "sort": "...", "abs": false, "top": 1, "column": "..."}`: lọc bảng bằng `DataFrame.query`.
- `{"cypher": "...", "column": "...", "community": "L003"}`: Cypher chỉ đọc; `community` điền `$author_ids`.
- `{"empty": true}`: câu trả lời đúng là không có dữ liệu.

Câu của B ở `src/rag/questions_B.jsonl`; câu của A dùng cùng định dạng.

Cột của `scores.csv`: `id`, `group`, `lang`, `question`, `intent_expected`, `intent_got`, `expected`, `correct_auto`, `correct_manual`, `sources_ok_auto`, `sources_manual`, `latency_s`, `fixture`, `note`. `correct_manual` và `sources_manual` để trống cho người chấm (kiểm tay bài nguồn). `fixture=True` nghĩa là câu trả lời dùng dữ liệu mẫu và không được báo cáo làm kết quả. `latency_s` đo cho câu cuối.

`answers.jsonl` giữ toàn văn câu trả lời, nguồn và ghi chú; `summary.json` giữ số đúng theo nhóm và độ trễ trung bình, lớn nhất.
