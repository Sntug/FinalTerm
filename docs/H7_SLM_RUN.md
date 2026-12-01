# SLM hai máy và cấu hình NLP đã khóa

Mục đích: chạy inference trên 1.750 abstract theo cùng prompt/model/tham số, giữ cache và provenance từng máy, sau đó áp hậu xử lý đã chọn. Tài liệu này là hướng dẫn chạy hiện hành từ inference đến xuất H7. H7 chính thức đã xuất và verify từ đủ hai shard ngày 01/12/2026; bàn giao dưới đây là đầu vào để B khóa H8, chưa phải bằng chứng H8 đã khóa.

## Bàn giao H7 ngày 01/12/2026

PR #30 đang mở, head local/remote `93b50b09baf09f8014a0b45029de9c4f7ab40d70`; GitHub chưa có check run/status được báo. Bộ kiểm local đạt 118/118 test. Không thay đổi code, cấu hình, từ điển hoặc luật đã khóa; không gọi lại model.

| Shard | Bài hợp lệ / yêu cầu | Response đã kiểm | Bài retry / tổng | Provenance |
|---|---:|---:|---:|---|
| A, shard 0 | 875/875 | 893/893 | 18/875 | a-cuda / CUDA |
| B, shard 1 | 875/875 | 892/892 | 17/875 | b-m1 / Metal |
| Gộp | 1.750/1.750 | 1.785/1.785 | 35/1.750 | Giữ máy nguồn từng bài |

Hai tập ID không trùng, mỗi shard có 175/175 bài mỗi kỳ, không có bài failed. Đã đối chiếu toàn bộ prompt/text binding, hash response, model/digest, tham số và receipt với machine.json cùng pending; nhập B giữ nguyên byte. Backend là khai báo của máy nguồn. Minh chứng: [shards_validation.json](../outputs/trend/h7_release/shards_validation.json), [b_import_manifest.json](../outputs/trend/h7_release/b_import_manifest.json).

- Protocol SHA256: `68866ed8d0b780b49f47e51bd1093a89c79cbf3ec0151f99714d6afce5dd1bab`.
- ZIP B SHA256: `189350d0bbf64db07be88f5506a5b677e19e6ed171e3a68ab1db5575e67c23ff`.
- H7 snapshot ID: `snapshot:v2:397db620100c5d8dae0ecb9e12868b8aea55ce17b15c09c0963c59cab4641531`.
- [Manifest H7](../data/processed/mxh_cv_trend/nlp/snapshot_manifest.json) SHA256: `8b011bdbbd0520acac63c490231896e994c73611118d9d65325baa58ecc3d263`.

Đầu ra trên 1.750 abstract: 121 nút (49 Task, 49 Method, 23 Dataset), 906 cạnh (464 STUDIES_TASK, 318 USES_METHOD, 124 EVALUATED_ON), 9.631 evidence. Có 681/1.750 bài có ít nhất một cạnh; số cạnh theo kỳ CVPR2024/2025/2026, ICCV2023/2025 lần lượt 187/193/137/218/171. Đây là số lượng trích xuất, không phải precision/recall hoặc bằng chứng đạt ngưỡng H8.

Có 14.487 NER mention; 8.749 mention chưa ánh xạ giữ entity_id null trong needs_review, không sinh ID/nút/cạnh mới. inference_provenance có 1.750/1.750 bài; postprocess_audit có 34.342 dòng. Không dùng các đầu ra này để sửa luật theo test.

[Export](../outputs/trend/h7_release/export.json) và [verify](../outputs/trend/h7_release/verify.json) đều passed; verify tái tạo khớp toàn bộ byte, kiểm Contract v2 và bộ nạp read_h7 của H8. Manifest H7 có fixture=false, graph_ready=true. [summary.json](../data/processed/mxh_cv_trend/nlp/summary.json) và manifest giữ số liệu/hash từng file, input H5, freeze, runtime patch, protocol và exporter; [export_runtime.json](../outputs/trend/h7_release/export_runtime.json) ghi môi trường xuất Python 3.12.10/spaCy 3.8.18.

Gói gửi B: [h7_for_B_2026-12-01.zip](../outputs/trend/h7_for_B_2026-12-01.zip), hash và kiểm khôi phục ở [package_validation.json](../outputs/trend/h7_release/package_validation.json). Gói chứa H7, cả hai shard nguồn đầy đủ, merged và minh chứng; cần checkout code PR #30 cùng H3/H4/H5/raw đúng hash. Không xóa cache sau xuất. Giải nén vào thư mục mới, không ghi đè file khác byte. Sau khi đặt PYTHONPATH như mục Cài đặt, có thể khôi phục H7 từ cache trong gói:

```sh
python -m zipfile -e outputs/trend/h7_for_B_2026-12-01.zip .venv-a4/h7_restore_check
python -B -m src.nlp.h7_export export --cache-dir .venv-a4/h7_restore_check/outputs/trend/slm_runs/merged
python -B -m src.nlp.h7_export verify --cache-dir .venv-a4/h7_restore_check/outputs/trend/slm_runs/merged
```

Nếu tạo Python 3.12 bằng `py install --target=.venv-a4 3.12`, dùng `.venv-a4/python.exe` thay `python` trên Windows; môi trường này chỉ dùng local.

B tiếp nhận manifest thật ở đường dẫn config/trend_graph.json đã khai và khóa H8 theo [RUN_B.md](RUN_B.md). Chưa chạy lock/Neo4j/SNA/embed/RAG thay B. Receipt H8 tại thời điểm bàn giao vẫn mode=dryrun, locked=false, dùng fixture; chưa có mẫu audit chính thức. Chỉ sau khi nhận H8 thật và receipt R1 đạt đầy đủ điều kiện [QUALITY_PLAN_A.md](QUALITY_PLAN_A.md), mới sinh mẫu, commit/đẩy phiếu trắng cùng manifest trước khi chấm. Chưa có điểm test/audit thật.

## Kết quả khóa sau một vòng hậu xử lý

Chọn T1_v3_T2_precision_round1_no_technical. Replay đủ 25 dev, không gọi model. NER có 153 TP, 30 FP, 96 FN trên 249 span; P=0,8361, R=0,6145, F1=0,7083. RE có 12 TP, 0 FP, 25 FN trên 37 khóa có ID; P=12/12=1,0000, R=12/37=0,3243. Nhận kỹ thuật viết thường cho điểm bằng nhánh không nhận nên tắt theo điều kiện B đã duyệt. Không nới các luật chặn RE cũ; thêm chặn lần nhắc chỉ so sánh. Tên/acronym tách span, bỏ hậu tố mô tả và giữ bổ ngữ làm đổi nghĩa; ID chỉ lấy từ v3 đã duyệt, nhãn dev giữ nguyên.

config/a_slm_inference_v1.json khóa nguyên system/prefix/schema, qwen3:4b, digest 359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7, seed=20261103, temperature=0, think=false, num_ctx=4096, num_predict=1536. Chỉ retry đầu ra bị cắt/context đầy tối đa một lần với 8192/3072, giữ prompt. config/a_h7_freeze_v1.json khóa code/đầu vào và nhánh hậu xử lý, dùng SHA256 văn bản chuẩn LF để đối chiếu Windows/macOS. Response cache dùng hash byte gốc. Đường dẫn từ điển còn tên draft để giữ nguyên đúng 137 ID và hash đã duyệt; freeze khóa chính nội dung đó, không khai thác thêm từ dev.

Các file chấm cuối ở outputs/trend/dev_round1, dữ liệu đối chiếu trước vòng sửa ở outputs/trend/dev_evaluation. Đọc metrics.csv, error_review.csv và validation.json; summary.json lưu hash code lúc chạy. Hash trong summary lịch sử không được hiểu là hash code sau vòng sửa. Mã/hashes đã khóa trong config/a_h7_freeze_v1.json mới là bản dùng cho inference.

## Đối chiếu dev theo máy

B gửi comparison.json ở [outputs/trend/b_m1_run/comparison.json](../outputs/trend/b_m1_run/comparison.json), lấy nguyên byte từ nhánh Tung, commit 8412883. Đã kiểm số học TP/FP/FN, đủ 25 ID dev, các đếm response/retry, digest và số tham chiếu A. Bổ sung gói b_m1_dev và comparison_official.json từ commit b0a1114 trên Tung. Phía A đã tính lại từ raw cache bằng code đã khóa, không gọi model: báo cáo tự tính khớp toàn bộ JSON chính thức B gửi. Đủ 25 receipt, 27 response (2 bài retry), hash/text binding/protocol hợp lệ và provenance khớp machine.json. Minh chứng ở outputs/trend/dev_round1/m1_replay_validation.json, kết quả ở m1_comparison_recomputed.json.

| Máy | NER TP/FP/FN | NER P/R/F1 | RE TP/FP/FN | RE P/R/F1 |
|---|---|---|---|---|
| A / CUDA | 153/30/96 | 0,8361 / 0,6145 / 0,7083 | 12/0/25 | 1,0000 / 0,3243 / 0,4898 |
| B / M1 Metal | 148/34/101 | 0,8132 / 0,5944 / 0,6868 | 11/0/26 | 1,0000 / 0,2973 / 0,4583 |

Cả hai chấm trên 25 dev, 249 span NER và 37 khóa RE. Có 6/25 response giống byte; NER F1 lệch 0,0216. M1 retry 2/25 bài, A retry 1/25 bài. Cùng digest nhưng A dùng Ollama 0.40.18/Python 3.12.10, B dùng Ollama 0.40.17/Python 3.12.7; vì vậy không quy toàn bộ khác biệt cho Metal/CUDA. Giữ provenance từng bài và điểm riêng từng máy; không chọn/sửa luật theo kết quả so máy. Shard B đã hoàn tất 875/875 bài; gói b_m1_shard1.zip được nhập và kiểm toàn bộ cache/receipt/pending ngày 01/12/2026. Chi tiết tại mục bàn giao bên dưới.

Hai sửa lỗi runtime sau đối chiếu không đổi cấu hình đã khóa: compare-dev lấy response cuối hợp lệ của A qua progress.json của A, độc lập lần retry của máy đang so; test mô phỏng platform trực tiếp để không bị mock Git subprocess trên macOS ảnh hưởng. Tra tham chiếu kiểm hash, text binding, model và tham số trước khi so. config/a_h7_runtime_patch_v1.json ghi hash runner mới, gắn với hash manifest khóa gốc. Không sửa manifest khóa gốc hoặc hash inference; bundle/shard đang chạy vẫn tương thích, không cần khởi động lại.

## Giới hạn phải ghi trong báo cáo

Điểm dev đo trên chính tập dùng phát triển/chọn luật, NER chưa đạt mục tiêu 0,80. Precision RE trước vòng sửa 12/13=0,923 có Wilson CI 95% khoảng 0,67–0,99; sau vòng sửa 12/12 có CI khoảng 0,76–1,00, cỡ mẫu vẫn nhỏ. Recall 0,32 cho thấy số bài được phát hiện theo chủ đề có tính bảo thủ, gần nghĩa cận dưới của phần được nhận diện. Vì vẫn có thể có FP trên dữ liệu mới, không coi đó là cận dưới toán học bảo đảm. Kết quả chính là điểm trên test sau khi đóng băng; không chỉnh luật theo kết quả test hoặc kết quả so máy.

Tổng 961 giây/25 dev ngoại suy khoảng 18,7 giờ/1.750 bài trên CUDA 4GB, gồm retry. Chia hai máy cho 875 bài/máy có thể khoảng 9–10 giờ/máy nếu tốc độ tương đương; M1 phải đo thực tế, không cam kết 20 phút/25 bài hoặc 10 giờ/shard. Ghi khác biệt Metal/CUDA vào provenance, không ép response phải giống byte.

## Cài đặt

Dùng checkout có bộ chạy và bộ xuất H7, Python 3.12, cài requirements_a4 rồi ghim spaCy đúng phiên bản. Dữ liệu H3/H4/H5/raw của checkout phải có đủ để bộ prepare kiểm hash. Chạy Ollama local tại localhost:11434.

```sh
python -m pip install -r config/requirements_a4.txt
python -m pip install spacy==3.8.18
ollama pull qwen3:4b
```

Chạy ở thư mục gốc repo. PowerShell:

```powershell
$env:PYTHONPATH='.;quality/checks;handoff/mxh_contract_v2;src/graph'
```

macOS:

```sh
export PYTHONPATH=".:quality/checks:handoff/mxh_contract_v2:src/graph"
```

## B kiểm tra 25 dev trên M1 trước

Dùng thư mục mới, không chép cache của A vào đó. Lệnh run xác minh digest cài đặt và lưu hostname/platform/backend khai báo, phiên bản Python/spaCy/Ollama, hash request/response, input binding và commit từng bài. Backend là nhãn người chạy khai báo, không phải đo xác nhận Metal/CUDA từ phần cứng.

```sh
python -B -m src.nlp.slm_shards run --scope dev --machine-id b-m1 --backend Metal --output-dir outputs/trend/slm_runs/b_m1_dev
python -B -m src.nlp.slm_shards compare-dev --input outputs/trend/slm_runs/b_m1_dev --output outputs/trend/slm_runs/b_m1_dev/comparison.json
```

comparison.json ghi số response giống/khác A và P/R/F1 của luật đã khóa. Chỉ đối chiếu và ghi nhận; nếu lệch đáng kể thì dừng shard B để cùng xem runtime/protocol, không đổi luật để khớp M1. B đã hoàn tất đối chiếu dev và phía A đã tự tính lại khớp từ cache. Kết quả ghi ở bảng phía trên; shard 1 tiếp tục chạy với luật đã khóa.

## Chia 1.750 bài

Sắp xếp paper_id riêng trong từng kỳ, lấy vị trí chẵn cho shard 0 và lẻ cho shard 1. Mỗi shard có 875 ID, 175/kỳ, không trùng; bao gồm gold theo kế hoạch chạy cùng cấu hình. Runner chỉ in số đếm, không in abstract/response. Luật đã khóa trước bước này. Không đọc đầu ra test để sửa cấu hình.

Máy A, CUDA:

```sh
python -B -m src.nlp.slm_shards run --scope all --shard-index 0 --shard-count 2 --machine-id a-cuda --backend CUDA --output-dir outputs/trend/slm_runs/a_cuda
```

Máy B, sau khi kiểm dev M1:

```sh
python -B -m src.nlp.slm_shards run --scope all --shard-index 1 --shard-count 2 --machine-id b-m1 --backend Metal --output-dir outputs/trend/slm_runs/b_m1
```

Có thể smoke với --limit 1 rồi bỏ cờ này để chạy tiếp. Chạy lại đúng lệnh để resume. File papers/<hash-paper-id>.json là receipt từng bài, cache/<key>.json là response gốc, machine.json khóa máy sở hữu thư mục, pending/ giữ request intent để truy nguyên khi ngắt giữa chừng. Không lấy cache trần từ máy khác vào thư mục đang chạy. Không đổi machine-id/backend hoặc chạy hai process vào cùng output-dir. Process sẽ dừng nếu mất kết nối; chạy lại để tiếp tục. Các bài failed được lưu rõ và không bị lẫn vào ok. Không tự đổi seed, model hoặc prompt để chữa bài failed.

## Bàn giao và gộp cache

B nén toàn bộ thư mục b_m1 (bundle.json, machine.json, papers/, cache/, pending/, progress.json) và gửi A; giữ nguyên byte response. Không chỉ gửi cache/*.json. A giải nén vào outputs/trend/slm_runs/b_m1. Phần merged phải là thư mục mới/rỗng.

```sh
python -B -m src.nlp.slm_shards merge --inputs outputs/trend/slm_runs/a_cuda outputs/trend/slm_runs/b_m1 --output-dir outputs/trend/slm_runs/merged
```

Merge chỉ thành công khi đủ đúng 1.750 ID, không trùng shard/bài, đủ response hợp lệ, đúng hash text/model/protocol/options và provenance máy. Mọi thiếu/trùng/tamper/failed đều bị từ chối. Các receipt của merged giữ nguyên máy nguồn từng bài; merge_summary.json báo số bài theo máy. Không cố ép response Metal và CUDA trùng nhau.

## R0b: xuất H7 từ cache đã gộp

Danh sách 25 bài test đã được commit ở 4e81018 và đưa vào main qua squash PR #27 (def98a8), trước khi gộp output. Kiểm lại lựa chọn chỉ dựa trên metadata trước lệnh merge bên trên:

```sh
python -B -m src.gold.test_subset --check
```

Sau khi merge thành công, chạy lần lượt; dừng nếu lệnh nào trả mã lỗi:

```sh
python -B -m src.nlp.h7_export export --cache-dir outputs/trend/slm_runs/merged
python -B -m src.nlp.h7_export verify --cache-dir outputs/trend/slm_runs/merged
```

Exporter đọc offline, không cần Ollama. Nó kiểm lại freeze/runtime patch, đủ đúng 1.750 ID và toàn bộ receipt/response hash, model, prompt, tham số, text binding, trạng thái ok và provenance trước khi xuất. Chỉ dùng abstract; gọi đúng predict_round1 với technical=False, tương đương cấu hình đã khóa. Xử lý riêng từng bài để tránh so span giữa hàng nghìn bài; đã đối chiếu từng dòng với cách chấm dev theo cả tập, khớp trên 25/25 bài mỗi máy. Không mở rộng từ điển hoặc suy ID mới.

Đầu ra bất biến tại data/processed/mxh_cv_trend/nlp/:

- Bốn bảng Contract v2: nodes.csv, edges.csv, evidence.jsonl, needs_review.csv. Chỉ khóa RE được hàm đã khóa chấp nhận mới tạo cạnh; relation_type trên một span NER tự nó không tạo cạnh. ID chưa ánh xạ giữ null trong hàng chờ review và không tạo nút/cạnh mới.
- ner_predictions.jsonl và relation_predictions.jsonl giữ kết quả chính xác để chấm test sau này. relation_type trong NER vẫn là đề xuất vai trò; bảng relation_predictions mới là tập quan hệ được chấp nhận.
- inference_provenance.jsonl giữ máy/backend/runtime, input binding, hash request/receipt và tất cả lần thử của từng bài. postprocess_audit.jsonl giữ các trường hợp bị parser/bộ lọc loại; không dùng chúng để sửa luật theo test.
- summary.json ghi mẫu số 1.750 bài, số nút/cạnh, phân bố kỳ/máy và hash input/freeze/protocol/exporter. snapshot_manifest.json liệt kê hash và số dòng của cả bốn bảng lẫn các file phụ; các hash đều tham gia fingerprint snapshot. Không đổi schema bảng Contract v2.

Export kiểm Contract v2 và gọi read_h7 của H8 để kiểm bàn giao. Lệnh verify tạo lại toàn bộ byte từ cache, so với mọi file đã xuất và kiểm lại bộ nạp H8. Không ghi đè file khác byte; manifest xuất cuối, chạy lại cùng cache để tiếp tục nếu bị ngắt lúc ghi. Cache merged không được sửa hoặc bỏ sau khi xuất; H7 lưu hash để truy nguyên, không chép toàn bộ response vào snapshot.

Minh chứng chuẩn bị ở outputs/trend/h7_export_readiness/validation.json: replay A vẫn NER F1=0,7083, RE=12/12; B vẫn NER F1=0,6868, RE=11/11, mỗi bên 25 bài. Đây là kiểm bộ xuất trên dev, không phải điểm test. H7 thật đã xuất/verify ở mục bàn giao; mẫu audit chính thức vẫn chỉ sinh sau R1 theo docs/QUALITY_PLAN_A.md. Nhãn test và chất lượng test chưa hoàn tất.

## Kiểm tra và replay

```sh
python -B -m src.nlp.evaluate_dev --include-slm --replay-only --output-dir outputs/trend/dev_round1
python -B -m unittest -q src.nlp.test_h7_export src.nlp.test_slm_shards src.nlp.test_dev_precision src.nlp.test_dev_slm src.nlp.test_evaluate_dev src.nlp.test_v3_terms src.nlp.test_h7_inputs test_a4_nlp test_b5_method test_a6_audit
```

B đã xác nhận 89/89 test của bản 3d859ae trên M1, verify_freeze và compare-dev đều đạt. Bộ xuất mới chưa được chạy trực tiếp trên macOS. Các test shard/export dùng fixture; raw cache dev đi kèm để replay. Cache inference 1.750 bài là kết quả chạy riêng có receipt, không nằm trong các file chấm dev.

Bộ kiểm sau khi nối exporter: 118/118 test đạt, gồm các module trong lệnh trên và src.gold.test_test_subset, src.audit.test_trend_sampling, src.audit.test_trend_summary. Tám test exporter dùng fixture kiểm bàn giao H8, retry, null-ID, thiếu/trùng/tamper/failed, cấu hình sai và chống ghi đè; không xuất H7 thật hoặc đọc response test thật.
