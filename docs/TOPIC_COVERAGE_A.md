# Bàn giao A — giao thức độ phủ chủ đề v5

Tài liệu kỹ thuật phía A cho [PLAN_TOPIC_COVERAGE_AB.md](PLAN_TOPIC_COVERAGE_AB.md). **Quy trình vận hành hiện hành là bản 2.0 rút gọn ngày 10/12/2026 theo yêu cầu người dùng.** C0 đã kiểm receipt/hash/mẫu khóa; kit trắng bên dưới giữ nguyên. Bản hòa giải dev của B tại `5b09bf6a` đã được kiểm; ứng viên C2 NLP v5 và kết quả 100 dev nằm tại [C2_NLP_V5_DEV.md](C2_NLP_V5_DEV.md). Chưa có gold hold-out hoặc release v5. Các trạng thái chờ trong hồ sơ kit/C0 bên dưới mô tả thời điểm xuất ban đầu, không là trạng thái hiện hành.

Các CLI gold/receipt ở dưới vẫn mô tả cổng kỹ thuật nghiêm hiện có; chúng không phải điều kiện nhập bản A mixed-source để hòa giải theo kế hoạch rút gọn. Chưa có CLI practical mới được triển khai; giữ đúng nguồn/complete/confirmed_by khi dùng các công cụ này.

## C1 — hồ sơ kit trắng 100 dev cho A

Đã nhận nguyên bốn file khóa từ `ff8d0fcf`: receipt, manifest và hai danh sách ID; không nhận module discovery `1049036c`. Receipt/hash/mẫu đã replay: C0 qua cổng kiểm hồ sơ, 150 ID duy nhất, 100 dev/50 hold-out, đúng từng tầng. Xác nhận A/B trong receipt là khai báo đã bàn giao, không phải công cụ chứng thực danh tính.

Kit: `outputs/trend/v5/audit/c1_dev_A/`. Chỉ có 100 dev (20/kỳ), 200 trường title/abstract; không có dự đoán, nhãn đã chấm hay văn bản hold-out.

| File | Cách dùng |
|---|---|
| `reading_A_dev.html` | Mở offline để đọc 100 bài; thứ tự khớp inventory, ghi vai trò primary/cross_review |
| `texts_A_dev.jsonl` | Văn bản chuẩn để tính offset; giữ text_version_id/hash, source_record_id, field_path và URL |
| `dev_inventory_A.csv` | 60 CVPR chấm chính / 40 ICCV chấm chéo; không đưa trạng thái/dự đoán v4 vào phiếu đọc |
| `annotations_A_dev.csv` | Mới có header, 0 nhãn; mỗi quan hệ một dòng, đủ title + abstract trong phạm vi |
| `tracking_A_dev.jsonl` | 100 dòng not_started; complete=false, nguồn/xác nhận/số nhãn còn trống |
| `findings_A_dev.csv` | Header trắng để ghi thiếu từ điển, rớt luật hoặc chặn đúng, kèm bằng chứng |
| `dictionary_v4_reference.json` | Chỉ tra ID hiện có; chưa phải từ điển mục tiêu v5 đã khóa |
| `annotation_protocol.json`, `package_manifest.json` | Quy ước chấm/dataset và checksum các file ban đầu |

Chạy tạo hoặc kiểm replay kit chưa chỉnh sửa từ root checkout:

```powershell
& $py -m unittest quality.checks.test_topic_coverage_kit quality.checks.test_topic_coverage
& $py -m src.gold.topic_coverage_kit
```

Đã chạy 30/30 test kit/C0 và 106/106 hồi quy NLP/gold đạt; suite chất lượng rộng 261 test còn 1 failure lịch sử, 5 errors do dependency/dữ liệu v3 và 6 skip như trước. Exporter từ chối ghi đè file đã thay đổi. Khi bắt đầu chấm, giữ bản ban đầu và làm trên bản sao local để không ghi đè checksum; chưa gửi nhãn A cho B hoặc push bản đã điền trước khi hai bên nộp độc lập.

Người chấm điền annotator=A, source=human chỉ khi thực sự đã tự đọc/chấm; không tự gắn xác nhận A/B cho đề xuất máy. ID chưa có giữ ô entity_id rỗng và ghi canonical_name/entity_type. Offset [start_char,end_char) tính theo Unicode code point của đúng normalized_text trong JSONL, không theo byte/UTF-16; evidence_text phải khớp lát cắt. Khi đọc xong cả title và abstract mới đặt hai cờ reviewed=true, status=complete, complete=true, annotation_count đúng thực tế (có thể 0), thời gian/nguồn và xác nhận A. Đừng suy bài 0 quan hệ từ CSV không có dòng. Tracking độc lập này chưa thay thế review_status A/B sau hòa giải để tính điểm.

Lượt xuất thử trước review có giải mã máy các dòng H5 trước lọc ID, nhưng không xuất/hiển thị văn bản ngoài dev cho người/model và không tạo dự đoán. Bản cuối dùng bộ đọc ID top-level, chỉ giải mã đầy đủ bản ghi dev; hash và chọn từ cùng byte stream. Test sentinel kiểm điều này. Giữ kín toàn bộ hold-out đến C2; chưa có gold dev hòa giải hay sửa NLP v5. Guard discovery vẫn để B xử lý.

## C0-r2 — hồ sơ revision trước khóa mẫu

A xác nhận quy ước dataset/phiên bản B gửi qua người dùng và đã kiểm bộ r2 có sẵn trong worktree, không ghi đè gói r1 tại `6a90abb7`.

- B replay r1 trên Python 3.12.7: 24/24 test và 3/3 hash LF khớp (theo bàn giao B).
- Bổ sung 194 dòng provenance / 83 ID mới; tổng 789/1.750 ID loại trừ, còn 961/1.750 ID đủ điều kiện tạm. Tầng nhỏ nhất ICCV2023 × chưa có chủ đề v4: 81 ≥ 15.
- `source_row` của 194 dòng mới trỏ vào bản CSV B gửi, không giả định là dòng ở nguồn gốc. Bản CSV giữ nguyên path/hash nguồn gốc; 4/7 nguồn khớp hash local, 3 nguồn `v4_cov` cần B xác nhận trên máy B.
- Gộp COCO/MS COCO/COCO-2017 về COCO khi cùng benchmark object detection/captioning; tách COCO-Stuff. ImageNet/ImageNet-1K cùng chuẩn, tách ImageNet-21K và ImageNet-C. KITTI tách KITTI-360; nuScenes tách nuScenes-QA. Không đổi dictionary/ID ở C0; ngoài từ điển vẫn null kèm tên, loại và bằng chứng.

B dùng `config/a_topic_coverage_v5_c0_r2.json` và `outputs/trend/v5/audit/c0_r2/`. Hash receipt, kiểm provenance và số lượng từng tầng nằm trong `c0_r2/a_revision_check.json`. A xác nhận nội dung revision và quy ước trên; chưa tạo receipt thay B, chưa chứng nhận toàn bộ lịch sử đọc, chưa có gold người xác nhận. **C0 chung vẫn chờ receipt exposure A/B thực tế và B khóa mẫu**.

```powershell
& $py -m src.gold.topic_coverage preflight --config config/a_topic_coverage_v5_c0_r2.json --output-dir outputs/trend/v5/audit/c0_r2
& $py -m src.gold.topic_coverage sample --preflight-dir outputs/trend/v5/audit/c0_r2 --exposure-receipt outputs/trend/v5/audit/c0_r2/exposure_receipt.json --sampling-dir outputs/trend/v5/audit/c0_r2
& $py -m src.gold.topic_coverage verify-sample --preflight-dir outputs/trend/v5/audit/c0_r2 --exposure-receipt outputs/trend/v5/audit/c0_r2/exposure_receipt.json --sampling-dir outputs/trend/v5/audit/c0_r2
```

Preflight r2 đã replay; hai lệnh sample/verify-sample ở trên dành cho B sau receipt, chưa chạy trên dữ liệu thật. Định nghĩa `$py`, schema nhãn và điều kiện C2 ở dưới vẫn áp dụng. Phần số liệu/lệnh r1 bên dưới là bằng chứng tại `6a90abb7`, không phải gói hiện hành để B khóa mẫu.

## Đầu vào và kết quả C0-r1 phía A (lịch sử tại 6a90abb7)

Nền vẫn là v4: snapshot `snapshot:v2:882dea0cef379bf13b38f83d4867aff9e98b5ae8715ac23bce49652ddbc2cdc0`, 1.750 bài, 144 nhãn và 1.693 cạnh; 1.106/1.750 bài có chủ đề, 644/1.750 bài chưa có quan hệ chủ đề được chấp nhận. Loader đối chiếu H7/H8, manifest/hash H5 và số lượng từng kỳ trước khi xuất inventory.

| Kỳ | Có chủ đề v4 / 350 | Chưa có / 350 | Đủ điều kiện tạm: có / chưa có |
|---|---:|---:|---:|
| CVPR2024 | 216 | 134 | 111 / 95 |
| CVPR2025 | 222 | 128 | 114 / 101 |
| CVPR2026 | 209 | 141 | 110 / 108 |
| ICCV2023 | 236 | 114 | 114 / 89 |
| ICCV2025 | 223 | 127 | 112 / 90 |

Loại bảo thủ 706/1.750 ID từ gold lịch sử, hồ sơ audit và ca review; còn 1.044/1.750 ID. Mỗi tầng tạm còn ít nhất 89 bài, đủ điều kiện tối thiểu 15. Đây chưa phải xác nhận toàn bộ lịch sử đã xem: A/B phải bổ sung các bài dùng khi đọc UI/RAG, chỉnh luật, pilot hoặc ghi chú ngoài các nguồn đã kê. Không loại cả corpus chỉ vì đã chạy inference máy.

| File mới | Nội dung / người ghi cuối |
|---|---|
| `src/gold/topic_coverage.py` | CLI preflight, sample/replay, allowlist khám phá và đối chiếu hai H7; A |
| `src/gold/topic_coverage_eval.py` | Kiểm span/nguồn nhãn; điểm raw và trọng số; A |
| `quality/checks/test_topic_coverage.py` | Fixture giả, không mở hold-out thật; A |
| `config/a_topic_coverage_v5.json` | Baseline, seed, loại trừ, quy tắc ID/null/chấm và ngưỡng C5; A |
| `outputs/trend/v5/audit/exposure_history_ids.csv` | Trích ID từ 15 nguồn lịch sử local, giữ hash nguồn, dòng và cột; A |
| `outputs/trend/v5/audit/exposure_exclusions.csv` | Hợp ledger trên với nguồn lịch sử có trong Git; A |
| `outputs/trend/v5/audit/inventory_a.csv` | 1.750 ID, trạng thái v4 và hash/text_version_id hai trường; không có nội dung bài; bản tiền kiểm của A |
| `outputs/trend/v5/audit/protocol.json` | Hash đầu vào, quần thể từng tầng và trạng thái chờ xác nhận; A |
| `outputs/trend/v5/audit/a_validation.json` | Lệnh, kết quả kiểm thử, hash đầu ra và giới hạn; A |

Ledger ID đi kèm để replay không cần các thư mục review local ngoài Git. Hash nguồn gốc và số dòng chỉ chứng minh nguồn trích; không tự chứng nhận người đã đọc hay tính đầy đủ. B đối chiếu hồ sơ gốc khi có và trả phần exposure còn thiếu cho A.

## Lệnh đã chạy và lệnh bàn giao

Công cụ C0 chỉ dùng thư viện chuẩn Python 3.12. Môi trường thực kiểm trên Windows: Python 3.12.10 ở đường dẫn dưới. B thay `$py` bằng interpreter 3.12 của mình, chạy từ root checkout.

```powershell
$py = 'D:\UET_Projects\PTMXH\FinalTerm\.venv-a4\python.exe'
& $py -m unittest quality.checks.test_topic_coverage
& $py -m src.gold.topic_coverage preflight --output-dir outputs/trend/v5/audit
```

Hai lệnh trên đã chạy trên worktree từ `origin/main`. Preflight không chọn mẫu; chạy lại cho cùng bytes LF. Khác biệt CRLF/LF do Git được xử lý ở hash file giao thức. Hash nội dung `normalized_text` và offset không được chuẩn hóa lại. Manifest lịch sử vẫn phải khớp digest đã khóa; không sửa dữ liệu để làm hash khớp.

Sau khi A/B hoàn tất exposure, B lập `exposure_receipt.json` gồm `status="complete"`, `confirmed_by=["A","B"]`, `inventory_sha256`, `exclusions_sha256`, `protocol_sha256` khớp các hash LF trong `a_validation.json`. Không có receipt thật trong gói này. Không ghi tên A/B vào receipt khi chưa xác nhận. Nếu có ID bổ sung, A xuất revision preflight mới, B dùng revision đó; không thay bài sau khi đọc mẫu.

CLI sau đã triển khai và kiểm bằng fixture giả; **chưa chạy lấy mẫu thật**, vì còn thiếu xác nhận trên:

```powershell
& $py -m src.gold.topic_coverage sample --preflight-dir outputs/trend/v5/audit --exposure-receipt outputs/trend/v5/audit/exposure_receipt.json --sampling-dir outputs/trend/v5/audit
& $py -m src.gold.topic_coverage verify-sample --preflight-dir outputs/trend/v5/audit --exposure-receipt outputs/trend/v5/audit/exposure_receipt.json --sampling-dir outputs/trend/v5/audit
& $py -m src.gold.topic_coverage discovery-ids --preflight-dir outputs/trend/v5/audit --exposure-receipt outputs/trend/v5/audit/exposure_receipt.json --sampling-dir outputs/trend/v5/audit --output-dir outputs/trend/v5/discovery/input_guard
```

B ghi cuối `sampling_manifest.json`, `dev_ids.csv`, `holdout_ids.csv` và thư mục discovery. B giữ danh sách hold-out. Trả cho A bằng chứng replay, hash, tổng 150 ID duy nhất, 100 dev/50 hold-out và 10 dev+5 hold-out mỗi kỳ × trạng thái v4. A chỉ kiểm ID/hash/số lượng trước khi qua C0. B phải áp allowlist **trước khi tải văn bản/embedding**, loại cả hold-out và exposure lịch sử; không chỉ bỏ cụm ở bước cuối.

## Nhãn và đánh giá

Quy ước chi tiết ở config và PLAN §3.3. ID giữ nguyên, phân biệt hoa/thường, không trim/đổi URL tự động. CSV `entity_id` rỗng tương ứng JSON null; khái niệm ngoài từ điển cần `canonical_name`, `entity_type` và bằng chứng, không tạo ID để khớp dự đoán. Offset là Unicode code point, bắt đầu 0, nửa mở `[start,end)`, trên văn bản đã khóa.

A/B nộp file riêng; `source=model_proposal` chỉ là đề xuất. Validator gold nhận `source=human`; sau hòa giải, dùng `annotator=AB` cùng tracking từng bài có `fields=["title","abstract"]`, `complete=true`, `confirmed_by=["A","B"]`, `source=human`. Tracking bắt buộc cả bài có 0 quan hệ. Đây là khai báo có trách nhiệm của A/B; công cụ không chứng thực danh tính hay sự độc lập của người chấm. Còn `uncertain` thì dừng tính điểm, không bỏ ca để làm đẹp tỷ lệ.

Evaluator nhận request JSON chỉ chứa đường dẫn, với các khóa:

- `split`: `dev` hoặc `holdout`; `candidate_lock`: đường dẫn receipt C2 cho hold-out.
- `preflight_dir`, `sampling_dir`, `exposure_receipt`: gói C0 đã replay.
- `dictionary`, `candidate_config`: cùng từ điển mục tiêu và cấu hình ứng viên.
- `texts`: JSONL có `paper_id,field_name,normalized_text,text_version_id,normalized_text_sha256`, đủ hai trường cho mọi bài trong split; kiểm cả bài 0 quan hệ.
- `gold`: CSV/JSONL các quan hệ hòa giải theo schema config; `review_status`: JSONL tracking nêu trên.
- `v4_nlp`: bắt buộc `data/processed/mxh_cv_trend_v4/nlp`; `candidate_nlp`: thư mục H7 ứng viên riêng.

Lệnh `python -m src.gold.topic_coverage evaluate --request <request.json> --output-dir <thư-mục-mới>` chỉ đã kiểm trên hai H7 giả. Chưa có request/điểm thật. H7 phải có manifest/hash hợp lệ, `graph_ready=true`, `fixture=false`, evidence khớp span và inference receipt thành công cho **mọi** ID cần chấm. Thiếu shard không được hiểu thành dự đoán rỗng. Config ứng viên phải khai `dictionary_path`, `inference_config_path`, `configuration`; manifest/summary phải liên kết đúng model, protocol, config và dictionary. Adapter hiện hỗ trợ protocol inference abstract đã frozen cộng luật title như v4; protocol mới cần thống nhất giao diện và test trước khi dùng.

Cổng hold-out kiểm C2 trước khi đọc nội dung/nhãn/dự đoán: receipt có A/B xác nhận, hash protocol C0, commit 40 ký tự và `files_sha256_lf` khớp cả file hiện tại lẫn Git blob. Pin toàn bộ module NLP đã commit, hai module công cụ này, config/từ điển v5 và inference config. `inference_config`, `model.id/revision/weights_sha256`, `prompt_sha256` phải khớp config inference committed; prompt hash được tính lại từ system/prefix. Chưa có C2 receipt, module/từ điển v5 hay ứng viên được khóa trong đợt này.

Điểm RE đếm một lần cho `(paper_id, relation_type, entity_id)` dù nhắc ở nhiều span/title/abstract. Báo TP/FP/FN, P/R/F1 theo quan hệ, kỳ và tầng. Dùng `N_h` sau loại trừ và `n_h` của split để trọng số TP/FP/FN rồi tính tỷ lệ; không lấy trung bình tỷ lệ. Mẫu cân bằng chỉ cho điểm thô trên chính mẫu, không đại diện toàn 1.750 bài. Null ngoài từ điển báo số quan hệ và số bài riêng. Mẫu số 0 là null. Chưa có điểm chất lượng NLP thật hoặc kết luận vượt ngưỡng nghiệm thu.

## Checkpoint lịch sử lúc bàn giao giao thức C0

C0 phía A đã có công cụ/giao thức, kiểm kê và revision r2. Quy ước dataset/phiên bản đã được A xác nhận theo bàn giao B; **C0 chung chờ receipt exposure A/B và B khóa mẫu r2**. Các ví dụ sử dụng/tấn công, baseline, phủ định, huấn luyện/đánh giá và dự định có trong config r1/r2.

B nhận các file trên, chạy lại 24 test và preflight, gửi sai khác nếu có; bổ sung exposure; sau xác nhận chung, gửi gói mẫu/hash/replay. Không cần chờ embedding để chấm dev sau C0. A chỉ bắt đầu 60 dev CVPR + 40 dev ICCV khi có mẫu khóa; chưa có nhãn người xác nhận nào được tạo bởi công cụ.

C1 chờ hai lượt chấm và gold dev hòa giải; C2 chờ findings có bằng chứng hai hội nghị, test dương/âm, review B và một ứng viên được commit/hash. Vì vậy chưa tạo luật/từ điển v5, chưa chạy CVPR toàn tập, H7/H10a/H10b v5 hoặc chuyển release. Ngưỡng C5 giữ đúng PLAN; không hạ ngưỡng theo kết quả. B vẫn sở hữu embedding, H8/H9/H12, app/RAG, đóng gói và rollback.

Xem kết quả pass/fail/skip thực tế, bằng chứng review và hash ở `a_validation.json`; không coi lỗi thiếu dependency hoặc ca live skip là đã kiểm chứng thành công.

Nhánh `nlp/coverage-v5-protocol` xuất phát từ `origin/main`, tách khỏi commit UI. PLAN độ phủ trước đó chưa được theo dõi đã được đưa nguyên nội dung vào gói. Chỉ 12 file nhiệm vụ nằm trong commit, dùng danh tính Git người dùng đã cung cấp, không thêm đồng tác giả. R1 đã push tại PR #50; revision hiện hành giữ trên cùng nhánh. Xem commit cụ thể bằng `git log -1`.
