# A → B: dữ liệu v5 để dựng Graph/SNA/App

Ngày 11/12/2026. B nhận **hai thư mục dữ liệu thực**, kèm gói kết quả 30 CVPR của A. Luật/từ điển NLP vẫn là ứng viên C2 `fb00a3f15956f52e50769efe34f25a8213ffe73f`; không sửa luật theo hold-out, không đổi v4 hoặc active release. Trạng thái H7 là `candidate_full_corpus`; `graph_ready=true` chỉ xác nhận tương thích kỹ thuật.

## 1. NLP đủ 1.750 bài

`data/processed/mxh_cv_trend_v5/nlp/snapshot_manifest.json` cùng 9 file được manifest tham chiếu đã được tạo từ title/abstract của 5 kỳ, mỗi kỳ 350 bài. B dùng đúng đường dẫn H7 này trong config ứng viên của B.

| Chỉ số toàn corpus | v4 | v5 khóa C2 |
|---|---:|---:|
| Bài có ít nhất một Task/Method/Dataset | 1.106/1.750 | 1.319/1.750 |
| Bài chưa có quan hệ chủ đề được chấp nhận | 644/1.750 | 431/1.750 |
| Cạnh NLP | 1.693 | 2.374 |
| Thực thể chủ đề có cạnh | 144 | 205 |

| Kỳ, 350 bài/kỳ | Có nhãn v5 | Chưa có v5 |
|---|---:|---:|
| CVPR2024 | 258 | 92 |
| CVPR2025 | 260 | 90 |
| CVPR2026 | 255 | 95 |
| ICCV2023 | 273 | 77 |
| ICCV2025 | 273 | 77 |

Đã kiểm 1.750/1.750 cache/text/model/prompt/options; không gọi inference mạng. Giữ đúng 174 quan hệ trên toàn 100 dev và 23 quan hệ trên toàn 30 CVPR hold-out, bao gồm kiểm các bài trước đó có 0 dự đoán. 22.585 unmapped mention occurrences nằm riêng ở `needs_review.csv`, không tạo node/edge để tăng độ phủ. Đây là số lần nhắc, không phải 22.585 bài hoặc 22.585 chủ đề khác nhau.

Exporter mới chỉ nối dữ liệu và serialize Contract v2. Rule-ID evidence dùng prefix tương thích `a4-task-` / `b5-method-` / `a4-dataset-`; rule gốc và source stage vẫn ở `relation_predictions.jsonl`. Không đổi quyết định của `predict_paper`. Giữ 25 file candidate đã khóa và các manifest v4 nguyên vẹn.

## 2. Metadata CVPR2026

`data/processed/cvpr2026/h5_metadata_v2_r2/` chứa snapshot `snapshot:v2:dbbb5daa7e1311221309fed6faf309b5edcacb7fc641f02116b55645165923b9`, bảng mới và `paper_snapshots/current`. 172 raw gzip mới được source records tham chiếu cũng được bàn giao; bốn bảng không thay đổi vẫn trỏ về dữ liệu H5/snapshot cũ đã theo dõi trong Git.

Độ phủ: bài có ít nhất một tác giả 178→319/350; có tổ chức 153→285/350. Đã kiểm Contract v2: 12 bảng, 31.948 records, 1.169 sources, 700 text versions; replay offline trong thư mục độc lập khớp. Giữ nguyên Paper ID, title/abstract/text hash, byline và DOI hội nghị. Nguồn tự động có bằng chứng chưa đồng nghĩa precision định danh đã được chấm tay độc lập. Chi tiết phương pháp/giới hạn: [metadata CVPR2026](../../../docs/CVPR2026_METADATA_SUPPLEMENT.md).

H7 mới được bind ngay vào manifest metadata r2 này, cùng bốn kỳ còn lại. Với schema `config/b_graph_v5.json`, entry CVPR2026 cần `h5_dir=data/processed/cvpr2026/h5_metadata_v2_r2` và `snapshots_dir=data/processed/cvpr2026/h5_metadata_v2_r2/paper_snapshots` — B đã đổi ở `a2e2ce9e`. Không thêm kỳ thứ sáu, không trỏ về bản thử `h5_metadata_v2/`.

## 3. Kết quả 30 CVPR của A

`outputs/trend/v5/c3_holdout_A/`: 30 bài, 165 quyết định, bản nhãn khóa trước replay; source có hỗ trợ, không gọi là human/AB gold. Precision bảo thủ v5 21/23; recall theo reference có ID 21/64. Ba dòng cần trao đổi ở `important_cases_for_B.csv`; không cần B duyệt lại mọi nhãn. [Báo cáo C3 A](../../../docs/C3_HOLDOUT_A.md). Chưa có kết quả tổng hợp toàn 50 hold-out trong gói này.

## Nhận gói và kiểm gọn

Các file có thể lấy trực tiếp từ nhánh `nlp/coverage-v5-c2` sau commit bàn giao. Nếu nhận ZIP, giải nén vào thư mục mới trước; chỉ nhập file chưa có hoặc cùng checksum, không ghi đè file khác nội dung trên nhánh B.

- NLP: `outputs/trend/v5/nlp_v5_1750_for_B.zip` và `.sha256`; bao gồm H7, exporter/config, code C2 cần chạy và hồ sơ kiểm.
- Metadata: `outputs/trend/quality/cvpr2026_metadata_v2/cvpr2026_metadata_A_for_B_v2.zip` và `.sha256`; 1.741 entries, đủ raw/checkpoint cho replay offline. ZIP ngày 10/12 giữ nguyên; hướng dẫn config hiện hành theo tài liệu này.
- C3 A: `outputs/trend/v5/c3_holdout_A_for_B.zip`.
- Hash snapshot và kiểm bàn giao hiện hành: `outputs/trend/v5/data_delivery_verification.json`.

Python 3.12 với môi trường NLP A hiện có (spaCy 3.8.18). Từ root checkout:

```powershell
$env:PYTHONPATH = '.;quality/checks;handoff/mxh_contract_v2'
$env:PYTHONIOENCODING = 'utf-8'
python -m unittest src.nlp.test_v5_export src.nlp.test_v5_coverage src.nlp.test_v5_dev src.nlp.test_v4_experimental quality.checks.test_topic_coverage quality.checks.test_holdout_a_scope -q
python -m src.nlp.v5_export --verify
```

Replay H7 dùng archive inference cũ đã theo dõi trong Git, không cần Ollama chạy. `--verify` từ chối mọi byte đầu ra khác, không ghi đè snapshot. Source/raw để load Graph có đầy đủ trên Git; checkpoint và các response tìm kiếm không được chọn chỉ cần khi replay metadata và có trong ZIP metadata đã kiểm khôi phục.

**B làm tiếp:** nhận đủ hai thư mục, kiểm H7/metadata binding rồi dựng H8 mới, tính lại H9/SNA và cập nhật app trên cấu hình ứng viên. Không reuse SNA từ graph cũ. Ghép kết quả 20 ICCV với A riêng; chỉ hỏi lại ba ca quan trọng nếu ảnh hưởng kết luận. Chưa có Graph/H9/small-world hoặc app mới nào được A đánh dấu hoàn tất trong bàn giao này.
