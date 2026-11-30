# Test subset và lấy mẫu audit H8 — phần A

## Phạm vi và mốc khóa

Danh sách test 25 bài đã được commit riêng ở 4e81018 trước R0b (gộp/postprocess output shard). Nguồn duy nhất là data/gold/gold_set.csv, không đọc abstract, nhãn hoặc cache mô hình khi chọn. Trong split=test của từng kỳ, lấy năm bài đầu theo selection_rank kiểu số, rồi paper_id. Danh sách có 25 dòng; hash SHA256 là 2d6bb7eb02e58cbef1d4e1e7579f8ae0a20a4591ebc4158a56b3eb851109513f.

data/gold/test_subset_25_manifest.json giữ hash H4, danh sách và code. H4 100 bài, 25 dev/75 test giữ nguyên; 50 test còn lại vẫn giữ riêng, không chuyển thành ứng viên từ điển/few-shot. B kiểm ID và quy tắc chọn trước khi hai bên gán nhãn độc lập/hòa giải 25 bài. Chưa có nhãn test hoặc điểm test trong bàn giao này.

```sh
python -B -m src.gold.test_subset --check
```

## Chính sách mẫu mới, khai trước khi lấy mẫu

config/a_trend_audit_v1.json khai seed=20261103, 15 cạnh mỗi loại metadata/suy diễn, 30 mỗi loại NLP, 10 dòng chấm chéo cho mỗi người, 20 Author và 10 Institution. Lấy tất cả nếu tầng nhỏ hơn cỡ mẫu. Với đủ quần thể, có 195 cạnh primary, thêm 20 dòng cross và 30 nút: tổng 245 dòng chấm, cross không phải cạnh mới trong mẫu số.

Lấy mẫu bằng thứ tự hash(seed, ID) trong từng tầng; nút được chọn trên toàn bộ Author/Institution, không chọn theo rủi ro. Mẫu nút này không đại diện các nhãn khác. Không thay seed/cỡ mẫu sau khi thấy kết quả chấm; không giảm mẫu hoặc đổi cạnh để làm đẹp precision. Sampler cũ và config audit lịch sử giữ nguyên.

Mỗi dòng phiếu có snapshot_id, snapshot_manifest_sha256, graph_content_sha256, audit_config_sha256 và sample_mode. sample_manifest.json ghi cấu hình, code hash, cỡ quần thể/cỡ mẫu từng tầng, hash CSV và fingerprint các trường bất biến.

## Chạy thử offline

Đã dùng hàm assemble của B dựng bản H8 thử riêng từ H5 và fixture H7, không nạp Neo4j, không đổi file hoặc báo cáo H8 của B. Dữ liệu thử ở outputs/trend/audit_dryrun/h8_input, phiếu ở outputs/trend/audit_dryrun/forms. Đây là bản thử, không dùng cho tuyên bố chất lượng hoặc báo cáo audit cuối.

Tạo lại input thử khi đường dẫn đó chưa tồn tại:

```python
from pathlib import Path
import json
from src.graph.snapshot import assemble, write, split_editions
root = Path.cwd()
cfg = json.loads((root / "config/trend_graph.json").read_text("utf8"))
editions, missing = split_editions(root, cfg)
assert not missing
directory = "outputs/trend/audit_dryrun/h8_input"
assert not (root / directory).exists()
manifest, contents = assemble(root, cfg, editions, cfg["fixture_dir"] + "/snapshot_manifest.json", directory)
write(root, directory, manifest, contents, immutable=True)
```

```sh
python -B -m src.audit.trend_sampling --dry-run --snapshot-manifest outputs/trend/audit_dryrun/h8_input/snapshot_manifest.json --output-dir outputs/trend/audit_dryrun/forms
```

Không đưa toàn bộ bản sao H8 thử vào Git. Lệnh khôi phục ở trên cùng manifest/hash input và các phiếu thử đi kèm dùng để đối chiếu.

## Mẫu chính thức sau R1

```sh
python -B -m src.audit.trend_sampling
```

Lệnh này đọc đúng đường dẫn đã khai trong config: data/processed/mxh_cv_trend/graph/snapshot_manifest.json, outputs/trend/snapshot_check.json; ghi vào outputs/trend/quality/h8_audit_v1. Từ chối override nguồn/output ở chế độ chính thức.

Chỉ chạy khi H8 có graph_ready=true, H7 thật (fixture=false), receipt mode=lock/locked=true, cùng snapshot ID và content hash, cả contract/double_load/recount đều passed. Trước khi bốc, kiểm schema, hash từng bảng, số nút/cạnh và content hash. Không gọi Neo4j hay đổi snapshot khi sinh phiếu. Chạy lại vào thư mục đã có phiếu bị từ chối để bảo toàn chấm tay.

## Phiếu và cách chấm

edge_sample.csv và node_sample.csv có assigned_reviewer để chia A/B. Chỉ sửa review_status, error_group, review_notes, reviewer_name và reviewed_at (ISO8601 có timezone). Trạng thái hợp lệ: correct, incorrect, unverifiable, pending_review.

Cạnh đúng phải có đúng hai đầu thực thể, đúng quan hệ/hướng và đủ bằng chứng:
- Metadata: đối chiếu nguồn; việc trùng OpenAlex ID không tự chứng minh đúng danh tính.
- Suy diễn: kiểm paper_ids và quy tắc dựng cạnh; không chỉ kiểm công thức nếu đầu tác giả/tổ chức sai.
- NLP: câu nguồn phải thực sự hỗ trợ quan hệ được chấp nhận.
- Nút: đối chiếu danh tính với nguồn và các bài liên quan; ghi lỗi gộp/tách khi có bằng chứng.

Phiếu hiển thị tối đa 3 evidence cho một cạnh, nhưng giữ toàn bộ evidence_ids; dùng evidence.jsonl ở đúng H8 đã ghi hash để xem hết. Dòng cross chấm độc lập; hòa giải bất đồng và giữ nhật ký trước khi tổng hợp. Không kiểm được tính là chưa đúng. Chưa chấm đủ mẫu thì chưa kết luận đạt.

Công cụ mới trong bàn giao này chỉ sinh/khóa phiếu. Bước tổng hợp sau chấm phải dùng số cạnh thật N_t của H8 để tính P_graph và P_NLP, không dùng edge.weight và không gộp cross vào mẫu số. Wilson báo riêng từng tầng; tổng các cận dưới theo trọng số không mặc nhiên là CI 95% chung. NER/RE test và audit nút báo riêng. Không dùng lệnh summarize A6 cũ với các phiếu mới như thể đã có ước lượng toàn H8.

## Kiểm tra và bàn giao

Từ gốc repo, dùng Python 3.12, PYTHONPATH gồm gốc repo, quality/checks, handoff/mxh_contract_v2 và src/graph.

```sh
python -B -m unittest -q src.gold.test_test_subset src.audit.test_trend_sampling test_a6_audit
```

Mẫu chính thức còn chờ R1; B phụ trách khóa H8/nạp Neo4j/chạy lại SNA/embed/RAG. Không sửa SPEC/PLAN hoặc code thư mục B trong phần việc này.
