# Nghiệm thu chạy thật phần B (CV Trend Radar)

Ngày chạy lịch sử: 2026-12-06 (giờ máy), máy demo Apple M1, nhánh `Tung`, **commit đã nghiệm thu `c3f138d`** (trước khi hợp nhất PR #44 `c7930b3d`). Chạy trên dữ liệu thật, không dùng fixture.

> Ghi chú hậu PR #44: Các ảnh chụp (`00`–`18`), bảng kết quả (`h8_db_check*.json`, `c3_crosscheck.json`, `d4_identity_B.csv`) và các receipt RAG lịch sử (`outputs/trend/rag_20_check/receipt.json`, `outputs/trend/quality/r6_rag_h8_check_v1/source_hashes.json`) được giữ nguyên làm **bằng chứng lịch sử tại commit `c3f138d`**. Thay đổi hiện hành sau khi hợp nhất PR #44 (`c7930b3d`) và chỉnh sửa review PR #45 xem ở **Mục 7**.

Môi trường:

- Neo4j `/private/tmp/finalterm-neo4j-pilot`, Neo4j Kernel 2026.10.1, Bolt `127.0.0.1:17687`.
- App: `.venv-a4/bin/python` (Python 3.12.7, neo4j 5.28.8, streamlit 1.67.0) chạy `streamlit run app/Home.py` ở cổng 8531.
- `/opt/homebrew/bin/python3.12` không có gói `neo4j` và `streamlit` nên không chạy được app.
- Trình duyệt: Chromium 156 (Chrome for Testing), điều khiển bằng `agent-browser`.
- Ollama không chạy trong lượt này.

Cách đọc: **Đã cài đặt** nghĩa là có code hoặc dữ liệu. **Đã nghiệm thu** nghĩa là đạt trên lượt chạy thật này, có bằng chứng kèm theo.

## Tệp bằng chứng

| Tệp | Nội dung |
|---|---|
| `check_h8.py`, `h8_db_check.json`, `h8_db_check_after_restart.json`, `h8_db_check_after_fix.json` | Đối chiếu Neo4j với lock H8, chạy trước và sau khi tắt/bật lại Neo4j, và sau khi sửa B-1..B-3 |
| `crosscheck_c3_d4.py`, `c3_crosscheck.json` | 21 phép đối chiếu C3 (số trên UI so với tệp và Cypher trực tiếp) |
| `d4_identity_B.csv` | Kiểm định danh 48 thực thể (35 tác giả, 13 tổ chức) |
| `screenshots/` | 17 ảnh chụp UI lượt đầu (`00`–`14`) và 4 ảnh sau khi sửa (`15`–`18`, `.jpg`). Ảnh `--full` chỉ chụp vùng đang hiển thị vì Streamlit cuộn trong khung riêng. `01b` chụp với khung cao 2600 px |

Chạy lại (cần Neo4j đang bật):

```bash
.venv-a4/bin/python -B -X utf8 outputs/trend/acceptance_B/check_h8.py
.venv-a4/bin/python -B -X utf8 outputs/trend/acceptance_B/crosscheck_c3_d4.py
```

## 1. Neo4j giữ đúng snapshot H8

| Mục | Kỳ vọng | Thực tế | Bằng chứng | Kết quả |
|---|---|---|---|---|
| snapshot_id của mọi node `project_id='mxh_cv_trend'` | `snapshot:v2:7a1832626cf6…926f` | đúng một giá trị, trùng | `h8_db_check.json` | PASS |
| content hash (tính lại từ Neo4j) | `95073a7c04488af7…61af6` | `95073a7c04488af7…61af6`, trùng hash của CSV | `h8_db_check.json` | PASS |
| Số node / cạnh | 9.141 / 39.359 | 9.141 / 39.359 | `h8_db_check.json` (recount) | PASS |
| Số theo nhãn và theo loại cạnh | bằng manifest | bằng manifest | `h8_db_check.json` | PASS |
| Sau khi tắt rồi bật lại Neo4j | như trên | như trên | `h8_db_check_after_restart.json` | PASS |

Ghi chú:

- DB còn `mxh_cv_700` với 4.182 node. Mọi truy vấn kiểm đều lọc `project_id='mxh_cv_trend'`.
- Không cần nạp lại vì DB đã khớp.

## 2. Các trang B trên trình duyệt

| Trang / mục | Kỳ vọng | Thực tế | Ảnh | Đã cài đặt | Đã nghiệm thu |
|---|---|---|---|---|---|
| Home *(bản trước PR #44, commit `c3f138d`)* | Hiện snapshot H8 và trạng thái Neo4j | Lượt đầu: bảng đếm là của **mxh_cv_700** (Paper 700, Author 2950), không hiện content hash (B-1). Sau khi sửa tại `c3f138d`: hiện project_id `mxh_cv_trend`, snapshot_id H8, content_sha256 `95073a7c…761af6`, "Neo4j: kết nối được", "Project mxh_cv_trend: 9.141 node, 39.359 cạnh", bảng có Author 6555, Paper 1750 *(bằng chứng lịch sử trước PR #44; hiện hành sau PR #44 xem Mục 7)* | `00_home.png` (trước), `15_home_fixed_B1.jpg` (sau, `c3f138d`) | có | PASS lịch sử tại `c3f138d` (sau sửa B-1) |
| Nhóm (2b): H10b nhóm theo chủ đề | Bảng nhóm khớp `topic_leaders.csv` | 5 nhóm C065, C213, C516, L020, L035, đúng số | `01`, `01b` | có | PASS |
| Nhóm (2b): thành viên, hạng, Q1b, bằng chứng, đồ thị con | Số khớp tệp và Cypher | C065: hạng 77/145, 1 bài, 5 tác giả hoạt động, 12 thành viên. Q1b: 1/1/350. Bằng chứng và đường đi thật 5 tác giả → 1 bài → chủ đề | `01b` | có | PASS |
| Mạng lưới (3): toàn snapshot | Số liệu khớp `summary.json` | 37 cộng đồng Louvain, modularity 0,93, 733 nhóm C, k_max 20, main core 21; 6.555 tác giả, 18.798 cạnh | `04` | có | PASS |
| Mạng lưới (3): lọc kỳ + cộng đồng | CVPR2026 + C065 cho đúng 5 tác giả hoạt động | 5 tác giả (Sebe, Lepri, Xing, Zhao, Wang), mỗi người 1 bài trong kỳ | `05` | có | PASS |
| Hỏi đáp (4): xu hướng, nhóm, tổ chức, ngoài phạm vi | Trả lời có ID và số khớp dữ liệu | Xem mục 3 (T1, T2r, T6) và mục 4 | `02`, `03`, `12` | có | PASS (không có SLM) |
| Hỏi đáp (4): diễn giải bằng SLM | Có đoạn diễn giải | Ollama tắt. Mỗi câu ghi "SLM không sẵn sàng (URLError)", phần số liệu vẫn trả lời | `02`, `03` | có | **chưa nghiệm thu** |
| Đường truy vấn Cypher có chạy live | Tắt Neo4j thì phần đồ thị phải tắt | 2b hiện "Neo4j không khả dụng… Connection refused" và "Cần Neo4j đúng snapshot để chạy truy vấn Q1b". Hỏi đáp ghi "Chưa liệt kê được bài nguồn… (ServiceUnavailable)". Bật lại thì có số như cũ | `13`, `14_…answer` | có | PASS |

Bằng chứng truy vấn live:

- Hộp "Bảng và truy vấn đã dùng" của Hỏi đáp liệt kê `queries/trend_q1b.cypher` với tham số 12 tác giả, core `author:openalex:A5030948871`, CVPR2026 (ảnh `03`).
- Số trên UI trùng kết quả chạy trực tiếp `trend_q1b.cypher` (T2c, T3b).
- Không có bảng cache hay fixture nào thay cho Neo4j: `use_fixtures=false`, và tắt Neo4j làm mất phần đồ thị.

## 3. C3 end-to-end (phía B): xu hướng → chủ đề → nhóm → bài/bằng chứng → GraphRAG

Đường demo: chủ đề `task:3d-reconstruction`, cặp CVPR2025 → CVPR2026. Tất cả phép kiểm nằm trong `c3_crosscheck.json`.

| ID | Bước | Kỳ vọng (UI) | Đối chiếu với | Kết quả |
|---|---|---|---|---|
| T1 | Xu hướng: chủ đề tăng mạnh nhất CVPR | `task:3d-reconstruction` 4/350 → 7/350, +0,86 pp, "chưa đủ bằng chứng" | `metrics/topic_change.csv` | PASS |
| T1c | Tử số / mẫu số | 4/350, 7/350 | Cypher đếm `STUDIES_TASK` | PASS |
| T2 | Chủ đề → nhóm (2b) | (C065 1/1), (C213 1/1), (C516 1/1), (L020 1/2), (L035 1/1) | `metrics/topic_leaders.csv` | PASS |
| T2c | Tử số / mẫu số nhóm | như T2 | Q1b live cho từng nhóm | PASS |
| T2e | Paper ID nguồn của từng nhóm | bằng nhau | `metrics/topic_leader_evidence.jsonl` và Q1b | PASS |
| T2u | Bài của các nhóm nằm trong 7 bài của chủ đề | đúng | Cypher | PASS |
| T2r | GraphRAG "Nhóm nào đang làm chủ đề đó?" | C065, C213, C516 (3 hạng đầu H10b) | `topic_leaders.csv` | PASS |
| T3a | Nhóm C065 / CVPR2026 | hạng 77/145, 1 bài, 5 tác giả hoạt động, 12 thành viên | `sna/group_ranking.csv`, `sna/communities.csv` | PASS |
| T3b | Tổng của Q1b | 1 bài nhóm, 1 bài đủ văn bản, 350 bài kỳ, core A5030948871 | Q1b live | PASS |
| T3c | Nhóm → bài | `cvf:CVPR2026:Wang_PoInit-of-View_Poisoning_Initialization_of_Views_Transfers_Across_Multiple_3D_Reconstruction_CVPR_2026` | Cypher | PASS |
| T3d | Bài → bằng chứng | evidence ID trỏ đúng bài, câu "3D reconstruction" | `graph/evidence.jsonl` | PASS |
| T3f | Nhóm L020 / CVPR2026 | hạng 18/145, 2 bài, 10 tác giả hoạt động, 48 thành viên, bài `cvf:CVPR2026:Han_Emergent_Outlier_View_Rejection_in_Visual_Geometry_Grounded_Transformers_CVPR_2026` | `group_ranking.csv` và Q1b | PASS |
| T6 | GraphRAG "Tổ chức nào làm NeRF?" | ETH Zurich 2/9, Google 1/9, KAIST 1/9; độ phủ 8/9 | Cypher `USES_METHOD` + `AFFILIATED_WITH` | PASS |

Bảy bài của chủ đề ở CVPR2026 (Cypher):

- Chen_GIFSplat
- Ernst_Rewis3d
- Fan_SMVRT
- Han_Emergent_Outlier_View_Rejection
- Wang_PoInit-of-View
- Yang_RAP
- Yu_SE3-Equivariance

ID đầy đủ ở `c3_crosscheck.json`.

Đối chiếu bản phát hành:

- `h10a_release/verify.json`: `passed: true`, cùng snapshot_id H8.
- `h10b_release/neo4j_parity.json`: `passed: true`, content hash `95073a7c…`.

### Trường hợp biên

| ID | Trường hợp | Kỳ vọng | Thực tế | Ảnh | Kết quả |
|---|---|---|---|---|---|
| T4d | Lọc chủ đề không tồn tại (2b) | thông báo, không lỗi | "H10b chưa có nhóm nào cho chủ đề task:does-not-exist ở CVPR2026." | `07` | PASS |
| T4e | Lọc rỗng (Mạng lưới, C065 + k-core ≥ 20) | 0 node | "Không có node nào khớp bộ lọc." | `06` | PASS |
| — | Hỏi đáp: chủ đề không tồn tại | báo chưa xác định | "Chưa xác định được: chưa rõ chủ đề nào…" | `12` | PASS |
| — | Hỏi đáp: ngoài phạm vi | từ chối, nêu phạm vi | "câu hỏi nằm ngoài phạm vi…" | `12` | PASS |
| T5a | Một tác giả có hai tổ chức trên một bài | Weijie Wang trên PoInit-of-View: I193223587 (Univ. Trento) + I2277624104 (FBK) | Neo4j `AFFILIATED_WITH.paper_ids` khớp raw OpenAlex `W7155052475` | — | PASS |
| T5b | Một bài có nhiều tổ chức | PoInit-of-View: Trento, FBK, Xi'an Jiaotong (I87445476) | Neo4j | — | PASS |
| T3e | Nhiều thành viên nhóm cùng viết một bài | 5 thành viên C065 cùng là tác giả PoInit-of-View, bài đếm 1 lần | Cypher: 5 tác giả, n_group_papers = 1. UI: 5 tác giả hoạt động, 1 bài; đồ thị con 5 → 1 | `01b`, `05` | PASS |
| T4a | Nhóm ít bài | C065 / ICCV2023: hạng 80/218, 1 bài, 6 tác giả, không có chủ đề trích được | "Không có Task/Method/Dataset nào…" | `08` | PASS |
| T4b | Nhóm không có bài trong kỳ | C065 / CVPR2024: "Không có bài", Q1b 0 bài | đúng | `09` | PASS |
| T4c | Nhóm một tác giả (mã S) | S004 / CVPR2025: hạng 246/250, 1 thành viên | đúng | `10` | PASS |
| — | Neo4j tắt | UI tắt phần đồ thị và báo rõ | đúng, nhưng chậm (lỗi B-2) | `13`, `14_…answer` | PASS (có lỗi phụ) |

## 4. D4 định danh (phía B)

`d4_identity_B.csv` có 48 dòng, gồm 35 tác giả và 13 tổ chức. Kết quả: **48 PASS, 0 WARN, 0 FAIL**.

Phạm vi:

- 12 thành viên C065.
- Hạt nhân của C065, C213, C516, L020, L035.
- Mọi tác giả đã định danh của 7 bài 3D Reconstruction CVPR2026.
- Mọi tổ chức của các bài đó.
- 3 tổ chức trong câu trả lời NeRF.

Mỗi dòng được kiểm như sau:

- Tác giả:
  - graph ID trùng `openalex_id` trong `nodes.csv`.
  - Tên trong Neo4j trùng `nodes.csv`.
  - Author ID có trong bản ghi OpenAlex thô trên đĩa (`data/raw/<kỳ>/openalex/*.json.gz`, theo `identity_source_record_id`).
  - `display_name` OpenAlex trùng tên trong đồ thị.
  - Tập tổ chức OpenAlex của tác giả trên bài đó trùng `AFFILIATED_WITH` của đồ thị cho bài đó.
- Tổ chức:
  - Tên trùng `display_name` OpenAlex.
  - Quốc gia `BASED_IN` trùng `country_code`; ghi kèm ROR.

Không gọi API mới; chỉ đọc tệp đã có.

Giới hạn: 8/37 authorship của 7 bài không có author ID và tổ chức định danh (`authorships.csv`). Các authorship này không vào mạng và không có trong D4. Đây là giới hạn độ phủ đã biết, không phải lỗi định danh.

## 5. Lỗi và vấn đề phát hiện

| Mã | Mức | Mô tả | Tệp (chủ sở hữu) |
|---|---|---|---|
| B-1 | Trung bình (demo), **đã sửa** | Home hiện bảng đếm của `mxh_cv_700` (`queries/count_by_type.cypher` cố định project này) ngay dưới snapshot_id H8, nên người xem thấy Paper 700, Author 2950 thay vì 1.750 và 6.555. Home đọc khóa `content_hash`, còn `snapshot_check.json` dùng `content_sha256`, nên hash không hiện | `app/Home.py`, `queries/count_by_type.cypher` (B) |
| B-2 | Thấp, **đã sửa** | Khi Neo4j tắt, không có timeout kết nối ngắn. Trang 2b mất khoảng 37 s mới hiện cảnh báo; một câu Hỏi đáp mất 88,5 s (spinner treo hơn 80 s) | `app/lib/data.py`, `src/rag` (B) |
| B-3 | Thấp, **đã sửa** | Câu trả lời "nhóm làm chủ đề" chỉ nêu 3 nhóm đầu. H10b có 5 nhóm nhưng câu trả lời không báo còn nhóm khác (câu xu hướng thì có "(+2)") | `src/rag/engine.py` (B) |
| B-4 | Môi trường | Python Homebrew 3.12 thiếu `neo4j`/`streamlit`; app chỉ chạy được bằng `.venv-a4`. Không tạo được `.claude/launch.json` do quyền môi trường, nên app được chạy trong tab terminal | — |
| B-5 | Chưa nghiệm thu | Diễn giải SLM trên UI chưa kiểm vì Ollama không chạy. Toggle SLM bật mặc định; khi không có Ollama, mỗi câu có dòng "SLM không sẵn sàng" | `app/pages/4_Hoi_dap.py` (B) |

Lượt đầu không sửa lỗi nào. B-1, B-2, B-3 được sửa và chạy lại ở mục 5.1. Không đụng tệp của A.

### 5.1 Sửa B-1, B-2, B-3 và chạy lại (06/12/2026)

Thay đổi:

| Mã | Sửa | Tệp |
|---|---|---|
| B-1 | Home tại `c3f138d` đếm bằng truy vấn mới `trend_count_by_type.cypher` với `$project_id` lấy từ `snapshot_check.json` (`mxh_cv_trend`), hiện tổng node/cạnh và khóa `content_sha256`. Sau PR #44 (`c7930b3d`), `app/Home.py` chuyển sang trang tổng quan phân tích offline (không gọi Neo4j; xem Mục 7). Giữ nguyên `count_by_type.cypher` của Đề tài 30 (không còn chỗ nào khác gọi nó ngoài kiểm thử tồn tại tệp) | `app/Home.py`, `queries/trend_count_by_type.cypher` (mới) |
| B-2 | Tại `c3f138d`, driver dùng chung đặt `connection_timeout=3`, `connection_acquisition_timeout=3`, `max_transaction_retry_time=1` (giây). Sau PR #44 (`c7930b3d`), `app/lib/data.py` hiện đặt `connection_timeout=3`, `connection_acquisition_timeout=5`, `max_transaction_retry_time=5` (giây). `src/rag` dùng cùng `_driver` này | `app/lib/data.py` |
| B-3 | Câu "nhóm làm chủ đề" thêm dòng "(+N nhóm khác, tổng M nhóm)" khi bảng H10b có nhiều hơn `top_k` nhóm; số N, M được đăng ký vào kiểm số liệu nên dòng không bị lọc | `src/rag/engine.py` |

Kiểm thử thêm: `app/test_pages_b.py` (Home gọi `trend_count_by_type` với `mxh_cv_trend`, hiện tổng và hash), `app/lib/test_lib.py` (driver có timeout ≤ 5 s, tệp truy vấn mới tồn tại), `src/rag/test_rag.py` (5 nhóm, top 3 → "(+2 nhóm khác, tổng 5 nhóm)"; 1 nhóm thì không có dòng này).

Kết quả chạy (`.venv-a4/bin/python -B -X utf8`):

- Bộ kiểm thử B (lệnh trong `docs/RUN_B.md`): 138/138 OK.
- Bộ kiểm thử A `quality/checks` (gồm `test_rag_acceptance.py`): 271 OK, 7 bỏ qua.

Chạy lại trên UI (app mới ở cổng 8532, Neo4j thật):

| Mục | Trước | Sau | Ảnh | Kết quả |
|---|---|---|---|---|
| Home | Bảng `mxh_cv_700`, không có hash | 9.141 node, 39.359 cạnh; Paper 1.750, Author 6.555; content_sha256 hiện đủ | `15_home_fixed_B1.jpg` | PASS |
| 2b khi tắt Neo4j (driver đã cache) | khoảng 37 s | khoảng 1,6 s đến khi có cảnh báo "Neo4j không khả dụng…" và "Cần Neo4j đúng snapshot để chạy truy vấn Q1b" | `16_nhom_neo4j_stopped_B2.jpg` | PASS |
| Một câu Hỏi đáp khi tắt Neo4j (driver đã cache) | 88,5 s | 5,4 s (3 lần gọi Q1b lỗi); vẫn có số liệu bảng và ghi chú "Chưa liệt kê được bài nguồn… (ServiceUnavailable)" | `18_hoidap_neo4j_stopped_B2.jpg` | PASS |
| Câu "Nhóm nào đang làm 3D reconstruction ở CVPR 2026?" | chỉ 3 nhóm, không báo còn nhóm | 3 nhóm C065, C213, C516 và "(+2 nhóm khác, tổng 5 nhóm)" | `17_hoidap_groups_plus_N_B3.jpg` | PASS |
| `check_h8.py` sau khi bật lại Neo4j | — | giống hệt `h8_db_check.json` | `h8_db_check_after_fix.json` | PASS |
| `crosscheck_c3_d4.py` | — | 48 PASS, 0 WARN, 0 FAIL; `c3_crosscheck.json` giống từng byte bản trước | `c3_crosscheck.json` | PASS |

Ảnh hưởng tới kết quả RAG đã khóa: chạy bộ 20 câu vào thư mục tạm trước và sau khi sửa. Điểm tự động giữ 20/20, `scores.csv` không đổi. Văn bản câu trả lời đổi ở hai câu: **A08** thêm "(+18 nhóm khác, tổng 21 nhóm)" và **B02** thêm "(+2 nhóm khác, tổng 5 nhóm)". Không ghi đè `outputs/trend/rag/`, `rag_20_B/`, `rag_20_B_slm/`, `rag_20_check/`; `questions_B.jsonl` và `config/b_rag.json` không đổi nên manifest hash vẫn khớp. `docs/RUN_B.md` không yêu cầu chạy lại sau khi sửa code, nên chưa chạy lại vào các thư mục chính. Cần B quyết định: có tạo lượt mới (ví dụ `outputs/trend/rag_20_B_lai`) cho văn bản A08, B02 mới hay giữ kết quả cũ. Receipt cũ (`rag_20_check/receipt.json`, `quality/r6_rag_h8_check_v1/source_hashes.json`) ghi hash `src/rag/engine.py` và `app/lib/data.py` tại thời điểm chạy, nay khác bản hiện tại; không có kiểm thử nào so lại các hash này.

## 6. Tổng hợp

| Hạng mục | Đã cài đặt | Đã nghiệm thu |
|---|---|---|
| Neo4j = H8 | có | PASS (6/6 điều kiện, cả sau khi khởi động lại) |
| Trang Nhóm (2b) | có | PASS |
| Trang Mạng lưới (3) | có | PASS |
| Trang Hỏi đáp (4), phần dữ liệu | có | PASS |
| Trang Hỏi đáp (4), diễn giải SLM | có | chưa (Ollama tắt) |
| Đường Cypher live | có | PASS |
| Home *(lịch sử `c3f138d`)* | có | PASS tại `c3f138d` (sau sửa B-1; bản hiện hành xem Mục 7) |
| C3 phía B | có | PASS 21/21 (tại `c3f138d`) |
| D4 phía B | có | PASS 48/48 (tại `c3f138d`; checker đã bổ sung WARN/FAIL ở Mục 7) |

Chưa kiểm trong lượt này:

- Trang 1 Xu hướng và 2a Chủ đề (phần A kiểm).
- Link "Mở trang Chủ đề cho chủ đề này".
- Phần C3/D4 phía A.

## 7. Trạng thái hiện hành sau khi hợp nhất PR #44 (`c7930b3d` → PR #45)

| Mục | Thay đổi hiện hành sau `c7930b3d` và review PR #45 | Tệp | Trạng thái nghiệm thu |
|---|---|---|---|
| Home | Chuyển sang trang tổng quan hướng phân tích: đọc bảng H10a đã kiểm hash và `outputs/trend/sna/summary.json` cùng `snapshot_id`, không cần kết nối Neo4j (hiển thị 1.750 bài, 5 kỳ, 6.555 tác giả, 18.798 kết nối đồng tác giả, 3 thẻ điều hướng). Ảnh `00_home.png` và `15_home_fixed_B1.jpg` giữ nguyên làm bằng chứng lịch sử của bản trước PR #44 (`c3f138d`) | `app/Home.py` | Đã kiểm tự động (`app/test_ui_experience.py`, `app/test_pages_b.py`); nghiệm thu trực quan bản sau PR #44 giữ phạm vi theo `ui_experience_browser_check.py` |
| Neo4j timeout (`B-2`) | Driver dùng chung đặt `connection_timeout=3`, `connection_acquisition_timeout=5`, `max_transaction_retry_time=5` giây (thay cho `3/3/1` ở `c3f138d`) | `app/lib/data.py`, `app/lib/test_lib.py` | Đạt kiểm thử đơn vị (timeout ≤ 5 s) |
| Tắt app an toàn | `stop.sh` bỏ `pkill -f`, chuyển sang kiểm tra PID trong `.streamlit_app.pid` kèm đường dẫn checkout của `app/Home.py` và kiểm tra symlink Neo4j trỏ đúng `.neo4j-pilot` trước khi dừng | `run_app.sh`, `stop.sh`, `.gitignore`, `docs/RUN_B.md` | Đạt kiểm thử đơn vị (`app/lib/test_lib.py`) |
| Checker D4 (`crosscheck_c3_d4.py`) | Tách hàm `evaluate_author` và `evaluate_institution`: thiếu affiliation ở tác giả hoặc thiếu `BASED_IN` ở tổ chức (khi raw OpenAlex có `country_code`) trả `WARN` thay vì `PASS`; affiliation/country bịa hoặc mâu thuẫn trả `FAIL`. Không làm thay đổi 48 dòng `d4_identity_B.csv` đã ghi tại `c3f138d` | `outputs/trend/acceptance_B/crosscheck_c3_d4.py`, `test_crosscheck_d4.py` | Đạt 10 kiểm thử đơn vị (offline) |
| Receipt RAG lịch sử | Giữ nguyên `outputs/trend/rag_20_check/receipt.json` và `outputs/trend/quality/r6_rag_h8_check_v1/source_hashes.json` theo code tại thời điểm chạy; nếu kiểm lại sau merge sẽ xuất vào thư mục/lượt mới kèm hash commit tương ứng | `outputs/trend/rag_20_check/`, `outputs/trend/quality/r6_rag_h8_check_v1/` | Giữ nguyên lịch sử |
| SLM live & phiếu chấm tay | Giữ nguyên trạng thái **chưa nghiệm thu** đối với diễn giải SLM live (B-5) và các phiếu chấm tay chưa ký | `app/pages/4_Hoi_dap.py`, `outputs/trend/rag_manual_B/` | **Chưa nghiệm thu** |
