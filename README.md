# CV Trend Radar: đồ thị tri thức và phân tích xu hướng nghiên cứu Computer Vision

Dự án dựng một đồ thị tri thức từ **1.750 bài main track CVPR và ICCV** (5 kỳ: CVPR 2024, 2025, 2026 và ICCV 2023, 2025; mỗi kỳ 350 bài). Đồ thị nối bài báo, tác giả, tổ chức, quốc gia, kỳ hội nghị và ba loại chủ đề (bài toán, phương pháp, bộ dữ liệu); chủ đề được rút ra từ tiêu đề và abstract bằng từ điển, luật và một mô hình ngôn ngữ nhỏ chạy cục bộ (Qwen3, dưới 9 tỷ tham số). Trên đồ thị, nhóm chạy các thuật toán phân tích mạng xã hội (khoảng cách, PageRank, Louvain, k-core) và đo xu hướng chủ đề **trong cùng một hội nghị**. Ứng dụng Streamlit cho phép hỏi theo hai chiều chủ đề và nhóm tác giả, lần theo đường đi trên đồ thị đến bài gốc và câu bằng chứng, và có trang hỏi đáp GraphRAG.

- Sinh viên A: Đinh Tiến Hùng (TienHung229). Sinh viên B: Nông Sơn Tùng (Sntug).
- Mọi kết luận chỉ áp dụng cho mẫu 1.750 bài này, không phải toàn bộ CVPR/ICCV.
- Bản nộp hiện hành là giai đoạn 2 (đồ thị H8). Giai đoạn 1 (700 bài) chỉ còn là lịch sử, xem mục cuối.

## 1. Tiêu chí chấm điểm và nơi xem trong repo

Thang điểm lấy từ [final_term_requirements.md](final_term_requirements.md).

| Tiêu chí (điểm) | Nơi xem |
| --- | --- |
| 1. Thu thập, chọn dữ liệu (0,5) | [SPEC §2, §4.1](docs/SPEC_trend_app.md); [RUN_A](docs/RUN_A.md) (CVPR) và [RUN_B](docs/RUN_B.md) (ICCV); khóa mẫu `config/*_selection.json`; độ phủ `outputs/trend/quality/`, `outputs/trend/sna/summary.json` |
| 1. Nhận dạng thực thể (0,5) | [SPEC §4.2](docs/SPEC_trend_app.md); [H7_SLM_RUN](docs/H7_SLM_RUN.md); kết quả `data/processed/mxh_cv_trend/nlp/`; cấu hình `config/trend_nlp.json`, `config/trend_slm.json` |
| 1. Nhận dạng quan hệ (0,5) | [SPEC §4.3](docs/SPEC_trend_app.md); cạnh STUDIES_TASK, USES_METHOD, EVALUATED_ON và câu bằng chứng trong `data/processed/mxh_cv_trend/nlp/` |
| 1. Đánh giá chất lượng đồ thị (0,5) | [R5_EVALUATION](docs/R5_EVALUATION.md); `outputs/trend/quality/r5_delegated_7ec03585_v1/result.json`; [QUALITY_PLAN_A](docs/QUALITY_PLAN_A.md) |
| 2. Thế giới nhỏ (0,5) | `outputs/trend/sna/summary.json`, mục `small_world` và `distances` |
| 2. Xếp hạng node (0,5) | `outputs/trend/sna/pagerank_author.csv`, `pagerank_institution.csv`, `group_ranking.csv` |
| 2. Cộng đồng và hạt nhân (0,5) | `outputs/trend/sna/communities.csv`, `kcore.csv`, `summary.json` (mục `louvain`, `kcore`) |
| 3.1 Mô hình ngôn ngữ nhỏ (1,0) | [H7_SLM_RUN](docs/H7_SLM_RUN.md); `src/slm/`; pilot `outputs/trend/slm_pilot/` |
| 3.2 Đồ thị tri thức và RAG (0,5) | Snapshot H8 nạp Neo4j; `src/rag/`, `config/b_rag.json`; `queries/trend_*.cypher`; [RAG_QUESTIONS_A](docs/RAG_QUESTIONS_A.md); `outputs/trend/rag_20_check/` |
| 3.3 Ứng dụng multi-hop (3,0) | `app/` (5 trang); [SPEC §6.3 đến §7](docs/SPEC_trend_app.md); truy vấn `queries/trend_q1.cypher`, `trend_q1b.cypher`, `trend_q3.cypher`; chỉ số xu hướng `outputs/trend/metrics/`; embedding `outputs/trend/embed/` |
| 4. Slide, trình bày, báo cáo, trả lời câu hỏi (2,0) | Báo cáo trong `report/trend/` (xem mục 10). Slide: chưa có trong repo |

Yêu cầu chung của đề (từ dòng đầu `final_term_requirements.md`: tối thiểu 2.000 nút, 5.000 cạnh, 10 loại quan hệ, độ chính xác trên 90 %) được đối chiếu ở [SPEC §0.1](docs/SPEC_trend_app.md).

## 2. Số liệu đồ thị H8 (đã khóa)

Nguồn: `outputs/trend/snapshot_check.json` (`locked: true`). Snapshot `snapshot:v2:7a183262…803926f`, content SHA-256 `95073a7c04488af7afaa906f135fe5d693a54a81990268d75f0ed7c787761af6`. Ba điều kiện khóa đều đạt: kiểm contract (12 bảng, 204.499 bản ghi), nạp Neo4j hai lần cùng mã băm, đếm lại khớp manifest.

| Chỉ tiêu | Giá trị | Ngưỡng của đề |
| --- | ---: | ---: |
| Nút | 9.141 | 2.000 |
| Cạnh | 39.359 | 5.000 |
| Loại quan hệ | 10 | 10 |
| Bài báo (5 kỳ x 350) | 1.750 | |

| Nhãn nút | Số nút | Loại cạnh | Nhóm | Số cạnh |
| --- | ---: | --- | --- | ---: |
| Author | 6.555 | AUTHORED | Metadata | 7.583 |
| Paper | 1.750 | AFFILIATED_WITH | Metadata | 6.831 |
| Institution | 660 | PUBLISHED_IN | Metadata | 1.750 |
| Country | 50 | CITES | Metadata | 693 |
| VenueEdition | 5 | BASED_IN | Metadata | 660 |
| Task | 49 | COAUTHORED_WITH | Suy diễn | 18.798 |
| Method | 49 | COLLABORATED_WITH | Suy diễn | 2.138 |
| Dataset | 23 | STUDIES_TASK | NLP | 464 |
| | | USES_METHOD | NLP | 318 |
| | | EVALUATED_ON | NLP | 124 |

Cạnh NLP là 906 trên 39.359 cạnh (khoảng 2,3 %). Hai loại suy diễn (COAUTHORED_WITH, COLLABORATED_WITH) tính từ metadata, mỗi cạnh lưu `paper_ids` hỗ trợ.

## 3. Kết quả phân tích mạng xã hội

Nguồn: `outputs/trend/sna/summary.json`, chạy bằng `config/trend_sna.json` (seed 42, NetworkX 3.4.2). Mạng đồng tác giả có 6.555 tác giả và 18.798 cạnh, tách thành 751 thành phần liên thông; thành phần lớn nhất (LCC) có 1.959 tác giả (29,9 %).

| Nội dung | Kết quả |
| --- | --- |
| Khoảng cách trung bình ngắn nhất | 8,42 trong LCC; 8,35 trên mọi cặp có đường đi; đường kính LCC là 21 |
| Cặp tác giả có đường đi | 1.940.829 trên 21.480.735 cặp (9,0 %) |
| So với mạng ngẫu nhiên cùng bậc (20 mạng) | sigma = 61,02; L/L_rand = 2,21 |
| Kết luận thế giới nhỏ | **Chưa đủ bằng chứng** (quy tắc: sigma > 1 và L/L_rand <= 1,5; toàn mạng thêm điều kiện 50 % cặp liên thông) |
| Cộng đồng Louvain (trên LCC) | 37 cộng đồng, modularity 0,9268 |
| Thành phần nhỏ | 733 nhóm riêng (4.579 tác giả) |
| Hạt nhân (k-core cao nhất) | k = 20, 21 tác giả |
| PageRank (alpha 0,85, có trọng số) | Tác giả hạng 1: Dahua Lin; tổ chức hạng 1: Zhejiang University |

Giải thích: trong LCC, khoảng cách trung bình gấp 2,21 lần mạng ngẫu nhiên tham chiếu (vượt ngưỡng 1,5) và chỉ 9,0 % số cặp tác giả có đường đi (ngưỡng 50 % cho toàn mạng); mạng cũng phân mảnh thành 751 thành phần. Nhóm báo cáo đúng kết quả "chưa đủ bằng chứng" thay vì nới ngưỡng. Thời gian chạy từng bước trên H8 (máy Apple M1, 16 GB) ở `outputs/trend/sna/runtime_h8.json`.

## 4. Chất lượng NLP và đồ thị (R5)

Nguồn: `outputs/trend/quality/r5_delegated_7ec03585_v1/result.json`, giải thích ở [R5_EVALUATION](docs/R5_EVALUATION.md).

| Chỉ số | Giá trị | Mục tiêu nội bộ |
| --- | ---: | ---: |
| NER F1 (25 abstract test, cấu hình H7 khóa) | 61,69 % (P 78,50 %, R 50,81 %) | 80 %: chưa đạt |
| RE precision, chỉ tính quan hệ có ID đã biết | 81,82 % (9/11) | 85 %: chưa đạt |
| RE F1, cùng điều kiện | 31,58 % (recall 19,57 %) | |
| Mention quan hệ ánh xạ được ID | 71/200 (35,50 %) | |
| P_graph (195 cạnh audit chính) | 98,35 % | |
| P_NLP | 94,33 % | |
| Nút Author/Institution audit | 29/30 đúng | |

Giới hạn cần đọc cùng các số trên:

- Lượt chấm R5 chạy theo phạm vi `user_authorized_assisted_audit`: `strict_official_AB_complete = false`, `project_quality_claim = false`. Đây không phải nghiệm thu A/B chặt, và B chưa gửi xác nhận cuối.
- P_graph và P_NLP là **ước lượng điểm** từ mẫu audit, có khoảng tin cậy Wilson 95 % riêng từng loại cạnh, không có khoảng gộp. Nhóm **không** khẳng định đã chứng minh độ chính xác toàn dự án trên 90 % ở mức tin cậy 95 %.
- NER và RE đo trên 25 bài test, một phần nhỏ của corpus. RE chỉ chấm trên phần có ID, nên không phản ánh mọi quan hệ.
- Audit nút chỉ lấy mẫu Author và Institution.
- CVPR 2026 chỉ có 153/350 bài xác định được tổ chức (`outputs/trend/sna/summary.json`, mục `coverage`), nên các số về tổ chức của kỳ này thấp hơn thực tế.

## 5. RAG

Nguồn: `outputs/trend/rag_20_check/summary.json`, hướng dẫn bộ câu ở [RAG_QUESTIONS_A](docs/RAG_QUESTIONS_A.md).

| Nhóm câu | Đúng tự động / tổng |
| --- | ---: |
| 1-hop | 4/4 |
| Multi-hop | 9/9 |
| Tổng hợp | 3/3 |
| Ca rỗng (hỏi điều không có trong dữ liệu) | 4/4 |
| Toàn bộ | 20/20 |

Đây là **kiểm tự động** so với đáp án truy vấn Cypher. Chấm tay (phiếu `outputs/trend/rag_manual_B/manual_review_filled.csv`): câu trả lời đúng 17/20 (A06, B07 trình bày cặp hòa hạng như hợp tác riêng; B08 liệt kê thiếu chủ đề mà không báo); `manual_review.csv` là lượt chấm sớm hơn, ghi 20/20, không có bằng chứng hai lượt chấm độc lập; bài nguồn đúng 9/15 câu có bài nguồn (6 câu có một bài chỉ nhắc chủ đề như phần phụ), 5 câu không áp dụng. Lượt này chạy với `fixture=false`, `explain=false`: không gọi mô hình ngôn ngữ. Độ trễ trung bình 0,424 s, tối đa 0,781 s chỉ áp dụng cho luồng không có mô hình, không phải độ trễ của luồng RAG có SLM. Kết quả bộ 10 câu của B nằm ở `outputs/trend/rag/`.

Hai lượt 20 câu chạy riêng trên Apple M1 16 GB (receipt ghi bắt đầu 2026-12-03T18:11Z, tức sáng sớm 04/12/2026 giờ Việt Nam): `outputs/trend/rag_20_B/` (không SLM, 20/20 tự động, trễ trung bình 0,221 s) và `outputs/trend/rag_20_B_slm/` (Qwen3-8B, cache SLM rỗng khi bắt đầu, 20/20 tự động, nguồn nhất quán 19/20, trễ trung bình 4,349 s, trung vị 4,535 s, lớn nhất 8,230 s). Điểm tự động chỉ chấm phần số liệu truy vấn; đoạn diễn giải của SLM chưa chấm và có lỗi lọt hậu kiểm (xem báo cáo, mục lượt có SLM). Phiếu chấm tay `outputs/trend/rag_manual_B/manual_review_filled.csv` đã điền: câu trả lời 17/20, nguồn 9/15; đoạn diễn giải của SLM không nằm trong phiếu.

## 6. Cài đặt môi trường

Cần Git và **Python 3.12**. Lệnh dưới dùng bash trên macOS/Linux; trên Windows đổi đường dẫn interpreter thành `.venv-a4\Scripts\python.exe`.

```bash
git clone https://github.com/Sntug/FinalTerm.git
cd FinalTerm
python3.12 -m venv .venv-a4
.venv-a4/bin/python -m pip install -r config/requirements_trend_b.txt
```

`requirements_trend_b.txt` gồm spaCy 3.8.18, NetworkX, SciPy, NumPy, Neo4j driver 5.28.8, Streamlit, Plotly, pandas và UMAP. Mọi lệnh sau chạy từ gốc repo, gọi thẳng `.venv-a4/bin/python`, không cần activate. Neo4j server và Ollama không được cài tự động.

## 7. Khôi phục snapshot H8 (mặc định: v4)

App và GraphRAG mặc định đọc bản **v4** qua `config/active_release.json` (`default: "v4"`). Git chứa `data/processed/mxh_cv_trend_v4/graph/snapshot_manifest.json` và `outputs/trend/v4/snapshot_check.json`. 12 bảng còn lại nằm trong gói [outputs/trend/v4/h8_lock_882dea0c.zip](outputs/trend/v4/h8_lock_882dea0c.zip) (SHA-256 trong [h8_lock_882dea0c.zip.sha256](outputs/trend/v4/h8_lock_882dea0c.zip.sha256): `ae59dc23b303d5cdcae964e4b949dd6287f89891907c45afffd89da8d0ea5dc8`):

```bash
(cd outputs/trend/v4 && shasum -a 256 -c h8_lock_882dea0c.zip.sha256)
tmp=$(mktemp -d)
unzip -q outputs/trend/v4/h8_lock_882dea0c.zip 'data/processed/mxh_cv_trend_v4/graph/*' -d "$tmp"
for f in "$tmp"/data/processed/mxh_cv_trend_v4/graph/*; do
  dest="data/processed/mxh_cv_trend_v4/graph/$(basename "$f")"
  if [ -e "$dest" ]; then cmp -s "$f" "$dest" || { echo "KHAC BYTE: $dest"; exit 1; }; else cp "$f" "$dest"; fi
done
.venv-a4/bin/python -B -c "import json; from src.graph import snapshot as s; print(s.verify_graph_contract(s.ROOT, json.load(open('data/processed/mxh_cv_trend_v4/graph/snapshot_manifest.json')))['passed'])"
```

Kết quả đúng là `h8_lock_882dea0c.zip: OK` và `True`. Trên máy Linux không có `shasum`, thay bằng `sha256sum -c`.

## 8. Nạp Neo4j và chạy ứng dụng (mặc định: v4)

**Giao diện tương tác:** xem [hướng dẫn UI và demo](docs/UI_GUIDE.md) để khám phá xu hướng, kết nối tác giả và bằng chứng.

Neo4j Community (bản đã dùng: Kernel 2026.10.1) nghe ở Bolt `127.0.0.1:17687`, heap tối thiểu 2 GB. Tạo `.env` từ `.env.example` và điền `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` (không commit `.env`). Nạp snapshot H8 **v4** thay toàn bộ phạm vi `project_id = mxh_cv_trend` trong một transaction, sau đó chạy app mặc định (hoặc chạy `./run_app.sh` nếu dùng `.neo4j-pilot` kèm repo):

```bash
.venv-a4/bin/python -B -X utf8 -m src.graph.load_neo4j --snapshot data/processed/mxh_cv_trend_v4/graph --project-id mxh_cv_trend
streamlit run app/Home.py
```

Kết quả khóa và kiểm chứng Neo4j cho bản v4 lưu ở `outputs/trend/v4/snapshot_check.json`. App đọc bảng trong `outputs/trend/v4/` và truy vấn Neo4j; trang xu hướng, chủ đề ở chế độ bản lưu và hình kết nối tác giả dùng được khi thiếu Neo4j; truy vấn trực tiếp vẫn cần DB đúng snapshot v4.

### Đối chiếu / rollback về bản v3 đã khóa

Toàn bộ snapshot và kết quả đánh giá lịch sử của **v3** (`snapshot:v2:7a1832626cf66eae52dfeeefc71efa108317366a6f46fe6bd2fb487b6803926f`, các số liệu R5/RAG cũ vẫn giữ nhãn phiên bản v3) được giữ nguyên để đối chiếu. Để chạy lại đúng bản v3 (gồm cả khôi phục bảng, nạp lại Neo4j sang DB v3 và bật app ở chế độ v3):

```bash
(cd outputs/trend && shasum -a 256 -c h8_lock_7a183262.zip.sha256)
tmp=$(mktemp -d)
unzip -q outputs/trend/h8_lock_7a183262.zip 'data/processed/mxh_cv_trend/graph/*' -d "$tmp"
for f in "$tmp"/data/processed/mxh_cv_trend/graph/*; do
  dest="data/processed/mxh_cv_trend/graph/$(basename "$f")"
  if [ -e "$dest" ]; then cmp -s "$f" "$dest" || { echo "KHAC BYTE: $dest"; exit 1; }; else cp "$f" "$dest"; fi
done
.venv-a4/bin/python -B -c "import json; from src.graph import snapshot as s; print(s.verify_graph_contract(s.ROOT, json.load(open('data/processed/mxh_cv_trend/graph/snapshot_manifest.json')))['passed'])"
.venv-a4/bin/python -B -X utf8 -m src.graph.load_neo4j --snapshot data/processed/mxh_cv_trend/graph --project-id mxh_cv_trend
MXH_RELEASE=v3 streamlit run app/Home.py
```

Kết quả kiểm chứng Neo4j cho v3 lưu ở `outputs/trend/snapshot_check.json`; khi quay lại v4 mặc định, nạp lại DB từ `data/processed/mxh_cv_trend_v4/graph`. Cách khôi phục bảng H10a xem ở [H10A_TREND](docs/H10A_TREND.md#chạy); chạy lại phân tích, embedding, GraphRAG và đo thời gian xem [RUN_B](docs/RUN_B.md).

### Khôi phục và chạy bản v5 (offline preview)

Môi trường dùng Python 3.12 và `.venv-a4` cài từ `config/requirements_trend_b.txt` (mục 6; trên Windows thay `.venv-a4/bin/python` bằng `.venv-a4\Scripts\python.exe`). Từ checkout sạch, chạy khôi phục **offline** bằng cache `data/raw/v5_supplemental/` đã bàn giao (0 request mạng):

```bash
.venv-a4/bin/python -m src.collect.v5_rescue
.venv-a4/bin/python -m src.clean.build_v5_snapshot
```

Kết quả mong đợi sau hai lệnh trên:
- `src.collect.v5_rescue`: `1.701/1.750` bài khớp OpenAlex (cứu thêm `173` bài, `network_requests: 0`).
- `src.clean.build_v5_snapshot`: đồ thị H8 v5 gồm `10.470` nút, `49.770` cạnh (trong đó `1.707` cạnh NLP v5).
- Snapshot và hash phải khớp đúng `data/processed/mxh_cv_trend_v5/graph/snapshot_manifest.json` và `outputs/trend/v5/snapshot_check.json` (`mode: "offline_preview"`, `locked: false`):
  - `snapshot_id`: `snapshot:v2:1d577e4fba12609cb19ce166b2258d4194b7d9e89a79cfa7bf520a8bdeb3b7c2`
  - `content_sha256`: `26dde3f96167b148f606417a9afcb0346130d344be04bf05af16bb11117507ba`

Nếu chạy nghiệm thu để **khóa Neo4j thật** trên máy đã bật Neo4j, `outputs/trend/v5/snapshot_check.json` sẽ đổi sang `mode: "lock"`, `locked: true`, nên phải chạy tiếp `src.trend.v5_app_build` để cập nhật `lock_report_sha256`, các manifest downstream và tắt `allow_offline_preview`:

```bash
.venv-a4/bin/python -m src.clean.build_v5_snapshot --lock-neo4j
.venv-a4/bin/python -m src.trend.v5_app_build
.venv-a4/bin/python -m unittest quality.checks.test_v5_preprocessing src.nlp.test_v4_experimental src.rag.test_rag
MXH_RELEASE=v5 .venv-a4/bin/python -m streamlit run app/Home.py
```

Khi mở UI sau chuỗi lệnh khóa trên, xác nhận cảnh báo `Bản xem trước v5 …` không còn hiển thị và mục `Nguồn và phạm vi` ghi nhận cấu hình đã khóa.

Chạy ứng dụng với bản v5 và chạy lại ba suite test trọng tâm:

```bash
# macOS / Linux (bash)
MXH_RELEASE=v5 .venv-a4/bin/python -m streamlit run app/Home.py

# Test trọng tâm (66 test)
.venv-a4/bin/python -m unittest quality.checks.test_v5_preprocessing src.nlp.test_v4_experimental src.rag.test_rag
```

```powershell
# Windows (PowerShell)
$env:MXH_RELEASE='v5'; .\.venv-a4\Scripts\python.exe -m streamlit run app/Home.py
.\.venv-a4\Scripts\python.exe -m unittest quality.checks.test_v5_preprocessing src.nlp.test_v4_experimental src.rag.test_rag
```

## 9. Chạy test

```bash
PYTHONPATH=src/graph:. .venv-a4/bin/python -B -X utf8 -m unittest src.collect_b.test_h5_iccv2025 src.collect_b.test_select_iccv2025 src.collect_b.test_select_iccv2023 src.slm.test_slm src.graph.test_snapshot src.graph.test_load_neo4j src.graph.test_export_graph src.graph.test_b_pilot src.analysis.test_sna src.analysis.test_handoff src.analysis.test_q1b src.analysis.test_analysis src.embed.test_embed src.rag.test_rag app.lib.test_lib app.test_pages_b
```

Lần chạy ngày 04/12/2026 trên bản này: 135 test, kết quả OK. Test phần của A (tập gold, audit, chỉ số xu hướng) xem lệnh trong [RUN_A](docs/RUN_A.md), [H10A_TREND](docs/H10A_TREND.md) và [R5_EVALUATION](docs/R5_EVALUATION.md).

## 10. Báo cáo

Thư mục `report/trend/` chứa báo cáo bản nộp. Thư mục gồm khung `main.tex`, bảy mục của B (`sections/b_*.tex`), năm mục của A (`sections/a_data.tex`, `a_ner.tex`, `a_re.tex`, `a_quality.tex`, `a_trend.tex`), hai thư viện `b.bib` và `a.bib`, hình trong `figures/`. File PDF chưa được dựng trong repo: dựng trên Overleaf (tải `report/trend/` lên và biên dịch `main.tex`) hoặc bằng `latexmk -pdf main.tex` trong `report/trend/`. `report/final_report.tex` và `report/a7_*`, `b7_*`, `a8_*` mô tả giai đoạn 1 (700 bài), không dùng cho bản nộp này. Hướng dẫn dựng hình và PDF: [RUN_B](docs/RUN_B.md#báo-cáo-r6-hình-và-pdf).

## 11. Cấu trúc thư mục

```text
FinalTerm/
├── app/                # Ứng dụng Streamlit: Home.py, pages/ (5 trang), lib/ (B), a/ (A)
├── config/             # Cấu hình, từ điển NLP, requirements, Contract v2
├── data/
│   ├── raw/            # Phản hồi nguồn và cache theo kỳ
│   ├── processed/      # Dữ liệu theo kỳ; mxh_cv_trend/{nlp,graph} là snapshot H8
│   └── gold/           # Danh sách bài gold và nhãn dev
├── docs/               # SPEC, PLAN, RUN_A, RUN_B, R5, RAG, H7, H10a/b, H11
├── outputs/trend/      # Kết quả giai đoạn 2: sna, embed, metrics, quality, rag, slm_pilot
├── queries/            # Cypher: trend_q1, q1b, q3, rag_topic_papers và truy vấn giai đoạn 1
├── report/trend/       # Báo cáo bản nộp: main.tex, sections/, figures/, b.bib
├── src/
│   ├── collect/, collect_b/, clean/, metadata/   # Thu thập, chuẩn hóa, định danh
│   ├── nlp/, gold/, audit/, trend/                # NLP, gold, audit, chỉ số xu hướng (A)
│   ├── graph/, analysis/, embed/, slm/, rag/      # Snapshot, SNA, embedding, SLM, GraphRAG (B)
│   └── integration/, reporting/                   # Điều phối và báo cáo giai đoạn 1
├── quality/            # Test của A
└── handoff/            # Contract v2 và gói bàn giao lịch sử
```

## 12. Phân công

| Phần | Người | Nội dung |
| --- | --- | --- |
| A | Đinh Tiến Hùng | Thu CVPR (2024, 2025, 2026), từ điển và NLP, tập gold, audit và R5, chỉ số xu hướng H10a/b, truy vấn Q1/Q3, trang 1 và 2a, bộ câu RAG, mục chất lượng của báo cáo |
| B | Nông Sơn Tùng | Thu ICCV (2023, 2025), SLM, dựng và khóa snapshot H8, nạp Neo4j, SNA, embedding, GraphRAG, trang 2b, 3, 4, khung báo cáo và README |

Chi tiết quyền sửa file ở [PLAN §2](docs/PLAN_trend_app.md).

## 13. Giới hạn đã biết

- Chất lượng NLP chưa đạt mục tiêu nội bộ (NER F1 61,69 %; RE precision 81,82 %). P_graph 98,35 % và P_NLP 94,33 % là ước lượng điểm, không phải chứng minh trên 90 % ở mức tin cậy 95 %.
- R5 chấm theo phạm vi ủy quyền; nghiệm thu A/B chặt chưa hoàn tất. Chưa có xác nhận của giảng viên về cách diễn giải "độ chính xác trên 90 %".
- RAG: 20/20 là kiểm tự động; chấm tay câu trả lời 17/20, bài nguồn 9/15 (6 câu có bài chỉ nhắc chủ đề như phần phụ). Luồng có SLM đã đo một lần trên M1 (trễ trung bình 4,349 s) nhưng đoạn diễn giải chưa chấm.
- Thế giới nhỏ: "chưa đủ bằng chứng" (L/L_rand = 2,21 > 1,5 trong LCC; 9,0 % cặp có đường đi; mạng phân mảnh).
- CVPR 2026 chỉ 153/350 bài có tổ chức; ICCV và CVPR các kỳ khác từ 322 đến 329/350.
- Cạnh NLP chỉ chiếm khoảng 2,3 % số cạnh; chủ đề lấy từ từ điển, nên bài toán, phương pháp, bộ dữ liệu ngoài từ điển không có trong đồ thị.
- Slide, video dự phòng và file PDF báo cáo chưa có trong repo.

## 14. Tài liệu liên quan

[RUN_A](docs/RUN_A.md) (phần của A), [RUN_B](docs/RUN_B.md) (phần của B), [SPEC](docs/SPEC_trend_app.md), [PLAN](docs/PLAN_trend_app.md), [R5](docs/R5_EVALUATION.md), [RAG_QUESTIONS_A](docs/RAG_QUESTIONS_A.md), [H10A_TREND](docs/H10A_TREND.md), [H7_SLM_RUN](docs/H7_SLM_RUN.md).

---

# Giai đoạn 1 (lịch sử)

Giai đoạn đầu của Đề tài 30 dựng mạng từ **350 bài CVPR 2024 và 350 bài ICCV 2023** (700 bài, snapshot A8). Phần này giữ lại để tra cứu; số liệu ở đây **không** phải số của bản nộp. A phụ trách CVPR, thu thập/làm sạch và NLP Task–Dataset; B phụ trách ICCV, Neo4j, Method và phân tích mạng. Công nghệ: Python, spaCy, Neo4j, NetworkX.

| Chỉ tiêu | Snapshot A8 (700 bài) |
| --- | ---: |
| Paper core CVPR 2024 / ICCV 2023 | 350 / 350 |
| Tổng node / cạnh duy nhất | 4.182 / 16.979 |
| Author / Institution duy nhất | 2.950 / 432 |
| Task / Method / Dataset có cạnh accepted | 14 / 28 / 14 |
| STUDIES_TASK / USES_METHOD / EVALUATED_ON | 97 / 195 / 28 |

Nguồn: [manifest graph A8](data/processed/mxh_cv_700/a8/graph/snapshot_manifest.json). Báo cáo cũ: [A7](report/a7_data_preprocessing_nlp.md), [B7](report/b7_graph_analysis.md), [metrics B6](outputs/b6/metrics.json). Tham khảo [Data Contract v2](handoff/mxh_contract_v2/docs/DATA_CONTRACT.md) và [Field Index](handoff/mxh_contract_v2/docs/FIELD_INDEX.md).

## Môi trường giai đoạn 1

Các ví dụ dùng PowerShell trên Windows. A7/A8 dùng môi trường riêng với spaCy 3.8.18 và Matplotlib 3.10.7; B6 dùng NetworkX, SciPy, NumPy, Neo4j driver và Matplotlib 3.9.2. Cài chung hai bộ sẽ xung đột phiên bản Matplotlib.

```powershell
py -3.12 -m venv .venv-a4
$aPython = ".\.venv-a4\Scripts\python.exe"
& $aPython -m pip install -r config/requirements_a7.txt

py -3.12 -m venv .venv
$bPython = ".\.venv\Scripts\python.exe"
& $bPython -m pip install -r config/requirements_b6.txt
```

## Lệnh giai đoạn 1

```powershell
& $aPython -B -X utf8 -m src.integration.a8 run
& $bPython -B -X utf8 -m src.analysis --source csv --out outputs/b6_local
& $bPython -B -X utf8 -m src.analysis --source neo4j --out outputs/b6_neo4j_local
& $aPython -B -X utf8 -m src.audit summarize --config config/a8_audit.json
& $aPython -B -X utf8 -m src.reporting.a7 --config config/a7_report.json
& $aPython -B -X utf8 -m src.clean.verify --config config/a_cvpr2024_a3.json
& $aPython -B -X utf8 -m src.clean.verify --config config/b_iccv2023_a3.json
& $aPython -B -X utf8 -m src.metadata.verify --config config/a_cvpr2024_a5.json
& $aPython -B -X utf8 -m src.nlp.verify --config config/a8_nlp_700.json --graph-manifest data/processed/mxh_cv_700/a8/graph/snapshot_manifest.json
& $aPython -B -X utf8 -m unittest discover -s quality/checks -p 'test_*.py' -v
& $bPython -B -X utf8 -m unittest src.analysis.test_analysis -v
```

Lệnh `src.integration.a8 run` mặc định không import hay xóa DB. Đầu ra A8 nằm ở `data/processed/mxh_cv_700/a8/` và `outputs/a8/`; hướng dẫn điền phiếu audit ở [outputs/a8/audit/a6_review_summary.md](outputs/a8/audit/a6_review_summary.md). Biên nhận A8 trước đợt B6/B7 ghi 170 test quality và 10 test B qua, 3 test Neo4j live bị bỏ qua. Bàn giao từng giai đoạn: [A2](handoff/a/A2_HANDOFF.md), [A3](handoff/a/A3_HANDOFF.md), [A8](report/a8_handoff.md). Các gói A1 và Contract v2 trong `handoff/` là tài liệu lịch sử.

## Neo4j pilot cục bộ

Tạo `.env` cục bộ nếu chưa có, không ghi đè cấu hình đang dùng:

```powershell
if (!(Test-Path -LiteralPath .env)) {
    Copy-Item -LiteralPath .env.example -Destination .env
}
```

| Biến | Vai trò |
| --- | --- |
| `OPENALEX_API_KEY` | Xác thực khi gọi OpenAlex; replay từ cache không cần gọi API |
| `NEO4J_URI` | URI Bolt; mẫu `.env.example` là `bolt://localhost:7687` |
| `NEO4J_USER` | Tài khoản Neo4j, mẫu là `neo4j` |
| `NEO4J_PASSWORD` | Mật khẩu cục bộ do người vận hành cấu hình |

URI phải khớp server thực tế. Môi trường B dùng Bolt port `17687`, khác port trong `.env.example`; server và thư mục `.neo4j-pilot/` không được cung cấp qua Git. Biến môi trường Neo4j trong terminal được ưu tiên so với `.env`. Kiểm DB chỉ đọc:

```powershell
& $bPython -B -X utf8 -m src.integration.a8 neo4j-check
```

Importer B thay toàn bộ phạm vi `project_id` trong một transaction. Chỉ thử import trên **instance test riêng và rỗng**: đặt `A8_NEO4J_TEST_URI`, `A8_NEO4J_TEST_USER`, `A8_NEO4J_TEST_PASSWORD` trong môi trường cục bộ rồi chạy:

```powershell
& $bPython -B -X utf8 -m src.integration.a8 test-import
```

Helper từ chối DB có dữ liệu, URI chứa credential và port `7687`/`17687`. Thiếu driver, kết nối hoặc cấu hình ghi BLOCKED_ENV, không tính là import thành công. Chi tiết: [exporter/loader B3](src/graph/B3_README.md); [pilot B](src/graph/B_PILOT.md). Biên nhận import giai đoạn 1: [last_import.json](outputs/b_iccv2023/graph/last_import.json).
