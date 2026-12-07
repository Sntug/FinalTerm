# Lệnh chạy phần của B

Chạy từ gốc repo với Python 3.12, sau khi cài `pip install -r config/requirements_trend_b.txt`. Các lệnh dưới dùng `python` là Python 3.12 của môi trường đó.

## Chọn mẫu ICCV (H3)

```bash
python -B -X utf8 -m src.collect_b.select_iccv2025
python -B -X utf8 -m src.collect_b.select_iccv2023
```

Hai lệnh kiểm mã băm thứ hạng ứng viên và không ghi đè lock trong `config/b_iccv2025_350_selection.json`, `config/b_iccv2023_trend_350_selection.json`.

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

Neo4j Community (Neo4j Kernel 2026.10.1, đo trong `outputs/trend/sna/runtime_h8.json`) nghe ở bolt `127.0.0.1:17687`, heap tối thiểu 2g (`server.memory.heap.max_size=2g` trong `conf/neo4j.conf`). Driver Python là `neo4j` 5.28.8 (`config/requirements_b6.txt`). Cấu hình ở `config/trend_graph.json`.

```bash
python -B -X utf8 -m src.graph.snapshot dryrun
python -B -X utf8 -m src.graph.snapshot lock
```

`dryrun` chạy được với H7 giả trong `outputs/trend/h7_fixture/`. `lock` chỉ chạy khi đủ H5 của các kỳ giữ lại và H7 thật: nó dựng và kiểm trong `graph_dryrun/`, đạt cả ba điều kiện mới ghi `data/processed/mxh_cv_trend/graph/`. Sau khi khóa, `dryrun` bị từ chối để không nạp đè Neo4j. Cả hai ghi `outputs/trend/snapshot_check.json` với ba điều kiện khóa của PLAN §3.

H8 đã khóa (`outputs/trend/snapshot_check.json` có `locked: true`). Git chỉ chứa manifest; 12 bảng còn lại khôi phục từ `outputs/trend/h8_lock_7a183262.zip` theo README mục 7. Kiểm contract cho snapshot đã khóa:

```bash
python -B -c "import json; from src.graph import snapshot as s; print(s.verify_graph_contract(s.ROOT, json.load(open('data/processed/mxh_cv_trend/graph/snapshot_manifest.json'))))"
```

## Phân tích MXH (H9) và Q1b (H11)

```bash
python -B -X utf8 -m src.analysis.sna --snapshot data/processed/mxh_cv_trend/graph
```

Cấu hình ở `config/trend_sna.json`, đầu ra ở `outputs/trend/sna/`. Trường `snapshot` của config đã trỏ tới `data/processed/mxh_cv_trend/graph` (H8 khóa), nên tham số `--snapshot` chỉ cần khi muốn chạy trên snapshot khác. Louvain chạy trên LCC; mỗi thành phần nhỏ từ 2 người là một nhóm riêng (mã C), mỗi tác giả không có đồng tác giả là một nhóm riêng (mã S, theo thứ tự id). Mỗi tác giả của H8 có đúng một dòng trong `communities.csv`. `summary.json` ghi phạm vi tính (bài thiếu tác giả hoặc tổ chức). `queries/trend_q1b.cypher` nhận `$author_ids` là thành viên một cộng đồng trong `communities.csv`; `src.analysis.test_q1b` cần Neo4j đang bật, nếu không hai test bị bỏ qua.

Thời gian chạy (R6), sau khi đã chạy H9 và H12:

```bash
python -B -X utf8 -m src.analysis.runtime
```

Lệnh chạy lại SNA và embedding vào thư mục tạm, đo từng bước, kiểm đầu ra giống từng byte với `outputs/trend/sna/` và `outputs/trend/embed/`, đo `queries/trend_q1b.cypher` trên nhóm hạng 1 của mỗi kỳ (cần Neo4j), đo Q1 và Q3 trên 10 ví dụ trong `outputs/trend/h11_a/examples.jsonl` (mỗi ví dụ phải ra đúng đáp án mẫu), rồi ghi `outputs/trend/sna/runtime_h8.json` kèm mã băm của kết quả, code và cấu hình.

## Embedding (H12)

```bash
python -B -X utf8 -m src.embed.embed --input data/processed/mxh_cv_trend/graph
```

Cấu hình ở `config/b_embed.json`, đầu ra `outputs/trend/embed/similar_topics.csv` và `topic_umap.csv`. FastRP được cài bằng numpy (Neo4j local không có GDS), lấy trung bình 8 seed cố định và bỏ cặp có cosine dưới 0,02, nên mỗi chủ đề có tối đa 5 hàng, có chủ đề không có hàng nào. `topic_umap.csv` có cột `n_papers` để app cảnh báo chủ đề ít bài. Cần khoảng 4 GB RAM trống. `input_dir` trong config đã trỏ tới snapshot H8 khóa.

## Bàn giao H9 và H12

Chạy sau khi đã chạy H9, H12, `src.analysis.runtime` và đã commit code (trước khi commit kết quả):

```bash
python -B -X utf8 -m src.analysis.handoff
```

Lệnh dừng với "LỖI: …" và không ghi gì nếu code hoặc cấu hình chưa commit, snapshot không khớp `outputs/trend/snapshot_check.json`, hoặc mã băm kết quả không khớp `runtime_h8.json`. Đạt hết thì ghi `outputs/trend/sna/manifest.json` và `outputs/trend/embed/manifest.json`. `code_commit` là commit gần nhất có sửa code hoặc cấu hình liên quan, nên chạy lại sau commit kết quả vẫn ra đúng file cũ. Sửa code hoặc cấu hình thì phải chạy lại `src.analysis.runtime`, commit rồi chạy lại lệnh này.

## App

Một lệnh bật Neo4j (nếu chưa chạy, qua symlink `/tmp/finalterm-neo4j-pilot`) rồi mở app ở http://localhost:8501. Ctrl+C chỉ tắt app; Neo4j vẫn chạy.

```bash
./run_app.sh
```

Tắt cả app và Neo4j (chỉ tắt đúng tiến trình app theo `.streamlit_app.pid` và Neo4j nếu `/tmp/finalterm-neo4j-pilot` trỏ đúng `.neo4j-pilot` của checkout này):

```bash
./stop.sh
```

Chạy riêng app khi Neo4j đã bật:

```bash
streamlit run app/Home.py
```

Trang 2b (Nhóm) và 3 (Mạng lưới) đọc bảng H9 trong `outputs/trend/sna/` và truy vấn Neo4j theo `snapshot.project_id` của `summary.json`. Neo4j phải đang giữ đúng snapshot đó (nạp bằng `python -B -X utf8 -m src.graph.load_neo4j --snapshot data/processed/mxh_cv_trend/graph --project-id mxh_cv_trend`), nếu không các phần đồ thị bị tắt và trang vẫn hiện bảng.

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

## Lượt RAG 20 câu của B

Chạy sau khi Neo4j đang giữ đúng H8 (xem README mục 8). Mỗi lượt ghi vào thư mục mới, không ghi đè `outputs/trend/rag/` hay `outputs/trend/rag_20_check/` của A:

```bash
python -B -X utf8 -m src.rag.eval quality/rag/questions_A.jsonl src/rag/questions_B.jsonl --out outputs/trend/rag_20_B
python -B -X utf8 -m src.rag.eval quality/rag/questions_A.jsonl src/rag/questions_B.jsonl --out outputs/trend/rag_20_B_slm --explain
```

Lệnh đầu không dùng SLM. Lệnh sau cần Ollama và là lượt đo riêng; không gộp thời gian hai lượt. Chấm tay: sao chép `scores.csv` của lượt kiểm vào `outputs/trend/rag_manual_B/` và chỉ điền `correct_manual`, `sources_manual` sau khi đọc câu trả lời và bài nguồn thật; giữ nguyên bản tự động gốc. Ba thư mục `rag_20_B`, `rag_20_B_slm`, `rag_manual_B` đã có trong repo. Kết quả: lượt không SLM 20/20 tự động (trễ trung bình 0,221 s); lượt có SLM (Qwen3-8B) 20/20 tự động, nguồn nhất quán 19/20, trễ trung bình 4,349 s, trung vị 4,535 s, lớn nhất 8,230 s, chạy một lần trên Apple M1 16 GB. Receipt ghi bắt đầu 2026-12-03T18:11:19Z (không SLM) và 18:11:57Z (có SLM), tức sáng sớm 04/12/2026 giờ Việt Nam. Đoạn diễn giải của SLM chưa chấm. Chấm tay: `manual_review_filled.csv` cho câu trả lời 17/20, nguồn 9/15 (5 câu không áp dụng); `manual_review.csv` là lượt chấm sớm hơn, ghi 20/20. Kết quả kiểm của A (20/20 tự động; hai cột chấm tay trong `scores.csv` còn trống) ở `outputs/trend/rag_20_check/`.

Để đo lại độ trễ SLM với cache trống, dùng `run_pass.py` (bản sao nằm trong `outputs/trend/rag_20_B/` và `outputs/trend/rag_20_B_slm/`; nó gọi `src.rag.eval.run` và không sửa mã trong repo). Chạy từ gốc repo, Neo4j đang giữ đúng H8, Ollama đã chạy và đã nạp `qwen3:8b` (nạp mô hình trước bằng một lần gọi riêng để thời gian nạp không lẫn vào 20 ca). Thư mục đầu ra phải chưa có hoặc rỗng, nếu không script dừng:

```bash
PYTHONPATH=. python -B -X utf8 outputs/trend/rag_20_B/run_pass.py no_slm outputs/trend/rag_20_B_lai
PYTHONPATH=. python -B -X utf8 outputs/trend/rag_20_B/run_pass.py slm outputs/trend/rag_20_B_slm_lai
```

Tham số thứ nhất là `no_slm` hoặc `slm`; tham số thứ hai là thư mục đầu ra mới. Ở chế độ `slm`, cache SLM đặt trong `<thư mục đầu ra>/slm_cache` (rỗng lúc bắt đầu) nên không ghi vào `outputs/trend/rag/slm_cache` và không đụng `config/b_rag.json`; script ghi thêm `_calls.json` (thời gian từng lần gọi SLM). Script không tự kiểm snapshot trước và sau: kiểm mã băm nội dung thủ công (README mục 8) như receipt đã làm. Cùng thư mục đầu ra không được dùng lại; giữ nguyên hai thư mục kết quả hiện có.

## Báo cáo R6: hình và PDF

Hình cho báo cáo (cần `outputs/trend/sna/`, `outputs/trend/embed/` và `outputs/trend/metrics/` đã có):

```bash
python -B -X utf8 -m src.analysis.report_figures
```

Lệnh ghi hình vào `report/trend/figures/`. Số thời gian chạy (R6) lấy từ `outputs/trend/sna/runtime_h8.json`, tạo bằng `python -B -X utf8 -m src.analysis.runtime` ở trên.

Build PDF từ `report/trend/main.tex` bằng một trong hai cách: tải thư mục `report/trend/` lên Overleaf và biên dịch `main.tex`, hoặc chạy cục bộ:

```bash
cd report/trend
latexmk -pdf main.tex
```

File PDF chưa được dựng trong repo. `main.tex` ghép bảy mục B và năm mục A (`a_data`, `a_ner`, `a_re`, `a_quality`, `a_trend`), nạp `b.bib` và `a.bib`. Không sửa các tệp của A ở phía B.

## Kiểm thử

```bash
PYTHONPATH=src/graph:. python -B -X utf8 -m unittest src.collect_b.test_h5_iccv2025 src.collect_b.test_select_iccv2025 src.collect_b.test_select_iccv2023 src.slm.test_slm src.graph.test_snapshot src.graph.test_load_neo4j src.graph.test_export_graph src.graph.test_b_pilot src.analysis.test_sna src.analysis.test_handoff src.analysis.test_q1b src.analysis.test_analysis src.embed.test_embed src.rag.test_rag app.lib.test_lib app.test_pages_b
```
