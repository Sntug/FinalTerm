# Lệnh chạy phần của B

Chạy từ gốc repo với Python 3.12, sau khi cài `pip install -r config/requirements_trend_b.txt`. Các lệnh dưới dùng `python` là Python 3.12 của môi trường đó.

## Chọn mẫu ICCV (H3)

```bash
python -B -X utf8 -m src.collect_b.select_iccv2025
python -B -X utf8 -m src.collect_b.select_iccv2023
```

Hai lệnh kiểm hash thứ hạng ứng viên và không ghi đè lock trong `config/b_iccv2025_350_selection.json`, `config/b_iccv2023_trend_350_selection.json`.

## Metadata ICCV 2023 và 2025 (H5)

Replay dùng phản hồi CVF và OpenAlex đã lưu trong `data/raw/iccv2023/`, `data/raw/iccv2025/`. Để thu lần đầu, bỏ `--offline` và đặt `OPENALEX_API_KEY` trong môi trường hoặc `.env` local.

```bash
python -B -X utf8 -m src.collect --config config/b_iccv2025_350.json --offline
python -B -X utf8 -m src.clean --config config/b_iccv2025_h5.json
python -B -X utf8 -m src.collect_b.h5_coverage_iccv2025
```

ICCV 2023 dùng `config/b_iccv2023_trend_350.json`, `config/b_iccv2023_trend_h5.json` và `src.collect_b.h5_coverage_iccv2023`. Độ phủ ghi ở `outputs/b_iccv2025/h5_coverage.json` và `outputs/b_iccv2023/trend/h5_coverage.json`.

Giữ nguyên `data/processed/iccv2025/` đã commit. Dựng lại H5 từ raw cho cùng nội dung bảng, nhưng `created_at`, `decided_at` và `snapshot_id` của H5 đổi theo giờ chạy, nên không dựng lại sau khi đã bàn giao. Nếu buộc phải dựng lại, xóa `outputs/b_iccv2025/h5_coverage.json` trước lệnh cuối vì lệnh này không ghi đè file khác byte.

## SLM (H2)

Cần Ollama chạy local (`ollama serve`) với `qwen3:8b` và `qwen3:4b`. Cấu hình ở `config/trend_slm.json`.

```bash
python -B -X utf8 -m src.slm.pilot
```

Pilot dùng 20 bài ngoài `data/gold/gold_set.csv`, ghi `outputs/trend/slm_pilot/`. Kết quả được cache theo sha256 của văn bản, prompt và digest model, nên chạy lại từ cache không cần Ollama. Đã thử với Ollama 0.40.17; bản cũ hơn có thể bỏ qua tùy chọn `truncate`. Pilot đo RAM bằng `ps` và `sysctl` nên chỉ chạy trên macOS.

Khi gọi `generate_json` hoặc `generate_text` từ module khác, truyền `config` có `cache_dir` riêng để không ghi vào cache của pilot. Prompt vượt `num_ctx` ném `RuntimeError`; schema dùng từ khóa không hỗ trợ ném `TypeError` trước khi gọi model. Với `qwen3:4b`, phần suy luận cũng tính vào `num_predict`.

## Snapshot `mxh_cv_trend` (H8)

Neo4j 5.28 nghe ở bolt `127.0.0.1:17687`, heap tối thiểu 2g (`server.memory.heap.max_size=2g` trong `conf/neo4j.conf`). Cấu hình ở `config/trend_graph.json`.

```bash
python -B -X utf8 -m src.graph.snapshot dryrun
python -B -X utf8 -m src.graph.snapshot lock
```

`dryrun` chạy được với H7 giả trong `outputs/trend/h7_fixture/`. `lock` chỉ chạy khi đủ H5 của các kỳ giữ lại và H7 thật: nó dựng và kiểm trong `graph_dryrun/`, đạt cả ba điều kiện mới ghi `data/processed/mxh_cv_trend/graph/`. Sau khi khóa, `dryrun` bị từ chối để không nạp đè Neo4j. Cả hai ghi `outputs/trend/snapshot_check.json` với ba điều kiện khóa của PLAN §3.

Kiểm contract cho snapshot đã khóa:

```bash
python -B -c "import json; from src.graph import snapshot as s; print(s.verify_graph_contract(s.ROOT, json.load(open('data/processed/mxh_cv_trend/graph/snapshot_manifest.json'))))"
```

## Phân tích MXH (H9) và Q1b (H11)

```bash
python -B -X utf8 -m src.analysis.sna --snapshot data/processed/mxh_cv_trend/graph
```

Cấu hình ở `config/trend_sna.json`, đầu ra ở `outputs/trend/sna/`. Sau khi khóa H8, đổi `snapshot` trong config sang `data/processed/mxh_cv_trend/graph` để lệnh không tham số cũng chạy trên snapshot chính thức. Louvain chạy trên LCC; mỗi thành phần nhỏ từ 2 người là một nhóm riêng (mã C), mỗi tác giả không có đồng tác giả là một nhóm riêng (mã S, theo thứ tự id). Mỗi tác giả của H8 có đúng một dòng trong `communities.csv`. `summary.json` ghi phạm vi tính (bài thiếu tác giả hoặc tổ chức). `queries/trend_q1b.cypher` nhận `$author_ids` là thành viên một cộng đồng trong `communities.csv`; `src.analysis.test_q1b` cần Neo4j đang bật, nếu không hai test bị bỏ qua.

Thời gian chạy (R6), sau khi đã chạy H9 và H12:

```bash
python -B -X utf8 -m src.analysis.runtime
```

Lệnh chạy lại SNA và embedding vào thư mục tạm, đo từng bước, kiểm đầu ra giống từng byte với `outputs/trend/sna/` và `outputs/trend/embed/`, đo `queries/trend_q1b.cypher` trên nhóm hạng 1 của mỗi kỳ (cần Neo4j), đo Q1 và Q3 trên 10 ví dụ trong `outputs/trend/h11_a/examples.jsonl` (mỗi ví dụ phải ra đúng đáp án mẫu), rồi ghi `outputs/trend/sna/runtime_h8.json` kèm hash của kết quả, code và cấu hình.

## Embedding (H12)

```bash
python -B -X utf8 -m src.embed.embed --input data/processed/mxh_cv_trend/graph
```

Cấu hình ở `config/b_embed.json`, đầu ra `outputs/trend/embed/similar_topics.csv` và `topic_umap.csv`. FastRP được cài bằng numpy (Neo4j local không có GDS), lấy trung bình 8 seed cố định và bỏ cặp có cosine dưới 0,02, nên mỗi chủ đề có tối đa 5 hàng, có chủ đề không có hàng nào. `topic_umap.csv` có cột `n_papers` để app cảnh báo chủ đề ít bài. Cần khoảng 4 GB RAM trống. Sau khi khóa H8, đổi `input_dir` trong config sang snapshot chính thức rồi chạy lại.

## Bàn giao H9 và H12

Chạy sau khi đã chạy H9, H12, `src.analysis.runtime` và đã commit code (trước khi commit kết quả):

```bash
python -B -X utf8 -m src.analysis.handoff
```

Lệnh dừng với "LỖI: …" và không ghi gì nếu code hoặc cấu hình chưa commit, snapshot không khớp `outputs/trend/snapshot_check.json`, hoặc hash kết quả không khớp `runtime_h8.json`. Đạt hết thì ghi `outputs/trend/sna/manifest.json` và `outputs/trend/embed/manifest.json`. `code_commit` là commit gần nhất có sửa code hoặc cấu hình liên quan, nên chạy lại sau commit kết quả vẫn ra đúng file cũ. Sửa code hoặc cấu hình thì phải chạy lại `src.analysis.runtime`, commit rồi chạy lại lệnh này.

## App

```bash
streamlit run app/Home.py
```

Trang 2b (Nhóm) và 3 (Mạng lưới) đọc bảng H9 trong `outputs/trend/sna/` và truy vấn Neo4j theo `snapshot.project_id` của `summary.json`. Neo4j phải đang giữ đúng snapshot đó, nếu không các phần đồ thị bị tắt và trang vẫn hiện bảng. Sau khi khóa H8 chỉ cần chạy lại H9 trên snapshot chính thức.

Trang 2b nhận `?edition=&community=` hoặc `?edition=&topic=`. Câu hỏi "nhóm nào làm chủ đề" cần `outputs/trend/metrics/topic_leaders.csv` (H10b) có các cột `topic_id`, `venue_edition`, `community_id`; hàng thiếu `community_id` bị bỏ qua.

## GraphRAG (trang 4 Hỏi đáp)

Cấu hình ở `config/b_rag.json`. Bộ định tuyến ý định chạy bằng luật; SLM chỉ phân loại khi luật không khớp và diễn giải câu trả lời. Diễn giải bị bỏ nếu chứa ID hoặc số không có trong dữ liệu truy xuất. Cache SLM ở `outputs/trend/rag/slm_cache`.

Nguồn: bảng H10a/H10b trong `outputs/trend/metrics/`, bảng H9, `queries/trend_q1.cypher`, `trend_q3.cypher`, `trend_q1b.cypher` và `rag_topic_papers.cypher` (Neo4j, chỉ đọc, theo `project_id` trong config). Thiếu Neo4j thì câu trả lời vẫn có số liệu bảng và ghi rõ phần chưa liệt kê được.

Tệp thật luôn được ưu tiên. `use_fixtures` đang là `false`: bảng còn thiếu không bị thay bằng dữ liệu mẫu, câu trả lời ghi rõ chưa có dữ liệu. Dữ liệu mẫu trong `src/rag/fixtures/` chỉ dùng cho kiểm thử. Đã có đủ bảng, gồm `topic_leaders.csv` (H10b).

Cột của bảng H10a và Q1/Q3 được nối bằng `columns` trong `config/b_rag.json` (tên của A → tên trong code):

| Tệp | Đổi tên | Xử lý thêm trong `src/rag/data.py` |
|---|---|---|
| `topic_share.csv` | `edition` → `venue_edition` | bỏ hàng có tỷ trọng trống (mẫu số 0) khi xếp hạng |
| `topic_change.csv`, `emerging.csv` | `before, after` → `edition_from, edition_to`; `x_before, n_before` → `x_from, n_from`; `x_after, n_after` → `x_to, n_to` | `conference` suy từ hai kỳ; cặp khác hội nghị bị bỏ; `emerging` chỉ nhận hàng có `is_candidate` đúng |
| `comparability.csv` | `before, after` → `edition_from, edition_to`; `gate_passed` → `passed`; `reasons` → `reason` | ô trống hoặc giá trị lạ của `gate_passed` tính là không đạt; danh sách lý do nối bằng dấu chấm phẩy |
| `venue_gap_2025.csv` | `x_left, n_left` → `x_cvpr, n_cvpr`; `x_right, n_right` → `x_iccv, n_iccv`; `delta_pp` → `gap_pp` | từ chối bảng nếu bên trái không phải CVPR2025 hoặc bên phải không phải ICCV2025 (dấu là CVPR trừ ICCV) |
| `topic_leaders.csv` | không | chỉ lấy hàng có `community_id` (`leader_type` là `Group`); cần `topic_id, venue_edition, community_id`; tùy chọn `n_papers, n_group_papers` để đối soát với Q1b |
| `trend_q1.cypher` | không | truyền `$project_id, $snapshot_id, $topic_id, $venue_edition, $limit` |
| `trend_q3.cypher` | `country_a_name, country_b_name` → `country_a, country_b` | cùng tham số như Q1 |

`snapshot_id` đọc từ `outputs/trend/sna/summary.json`; nếu `project_id` trong tệp đó khác cấu hình thì truy vấn bị từ chối. Hàng tóm tắt của Q1/Q3 (không có tổ chức hoặc cặp quốc gia) được báo là không có kết quả, kèm lý do.

`venue_edition` viết dạng `CVPR2026`, `conference` dạng `CVPR`, `topic_type` là `Task`/`Method`/`Dataset`.

```bash
python -B -X utf8 -m src.rag.eval
```

```bash
python -B -X utf8 -m src.rag.eval --explain
```

Lệnh ghi `outputs/trend/rag/` (định dạng ở `outputs/trend/rag/README.md`); `--explain` gọi thêm SLM và cần Ollama.

Lệnh mặc định chỉ chạy 10 câu B. Bộ 20 câu A+B, oracle Cypher, input đã khóa và cách chấm tay ở [RAG_QUESTIONS_A.md](RAG_QUESTIONS_A.md); ghi lượt kiểm chung vào thư mục riêng để giữ nguyên kết quả B.

## Kiểm thử

```bash
PYTHONPATH=src/graph:. python -B -X utf8 -m unittest src.collect_b.test_h5_iccv2025 src.collect_b.test_select_iccv2025 src.collect_b.test_select_iccv2023 src.slm.test_slm src.graph.test_snapshot src.graph.test_load_neo4j src.graph.test_export_graph src.graph.test_b_pilot src.analysis.test_sna src.analysis.test_handoff src.analysis.test_q1b src.analysis.test_analysis src.embed.test_embed src.rag.test_rag app.lib.test_lib app.test_pages_b
```
