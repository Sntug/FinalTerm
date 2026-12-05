# RUN_A — CV Trend Radar trên snapshot đã khóa

Phạm vi: chạy kiểm offline và hai trang A trên H8 hiện hành; tham chiếu `main` commit `400887c71b583cac3eb79b6d3ffb34a6499a5f49` (PR 39 đã merge). Lệnh chạy từ **gốc repo**, dùng Python 3.12. H7/H8, từ điển, prompt và luật đã khóa; luồng dưới không gọi model hoặc chấm lại R5. Không reset/clean/pull đè workspace có thay đổi local.

## 1. Đầu vào và trạng thái hiện hành

| Đầu vào/đầu ra | Đường dẫn chuẩn | Trạng thái |
|---|---|---|
| H3/H4/R0 | `config/*350*selection.json`, `data/gold/gold_set.csv`, `data/gold/test_subset_25.csv` | 5 kỳ × 350 bài; 100 gold = 25 dev + 75 test; tập con test khóa 25/75 |
| H7 thật | `data/processed/mxh_cv_trend/nlp/snapshot_manifest.json` | `fixture=false`, 1.750 abstract, 906 cạnh NLP; cấu hình `h7-nlp-v1` |
| H8 và R1 | `data/processed/mxh_cv_trend/graph/snapshot_manifest.json`, `outputs/trend/snapshot_check.json` | `locked=true`, 9.141 nút/39.359 cạnh/10 loại quan hệ; không dùng fixture A8/700 bài |
| H10a/H10b | `outputs/trend/metrics/` | Bảng xu hướng, leader, evidence và manifest cùng H8 |
| H11 | `outputs/trend/h11_a/` | Kết quả Q1/Q3 tham chiếu offline và manifest; khác bộ 20 câu RAG |
| H9/H12 của B | `outputs/trend/sna/`, `outputs/trend/embed/` | Đã có đầu ra gắn H8; trang A kiểm binding trước khi dùng |
| R5 và báo cáo A | [R5_EVALUATION.md](R5_EVALUATION.md), [gói báo cáo A](../outputs/trend/quality/r7_a_sections_v1/README.md) | Có điểm thật theo ủy quyền và preview 8 trang; chưa phải nghiệm thu nhóm cuối |

H8 snapshot: `snapshot:v2:7a1832626cf66eae52dfeeefc71efa108317366a6f46fe6bd2fb487b6803926f`; content SHA256: `95073a7c04488af7afaa906f135fe5d693a54a81990268d75f0ed7c787761af6`. Bộ nạp kiểm manifest, toàn bộ hash bảng, R1, H7 và listing/lock H3. Không lấy file từ snapshot khác để lấp chỗ thiếu.

Các mốc “PR đang mở”, “H8 dryrun”, “chưa có điểm thật” trong tài liệu bàn giao cũ mô tả thời điểm ghi hồ sơ, không phải trạng thái hiện tại. Protocol và lệnh chuyên biệt vẫn dẫn tới tài liệu chuẩn; không sửa các gói lịch sử để đồng bộ câu chữ.

## 2. Môi trường

Tạo **môi trường UI riêng**, không cài thêm vào môi trường NLP đã khóa. Nếu đã có UI Python 3.12 phù hợp thì dùng interpreter đó và bỏ hai lệnh tạo/cài đầu. Các lệnh cài cần mạng; kiểm offline ở mục 4 không cần mạng hay Ollama.

```powershell
py -3.12 -m venv .venv-trend-ui
$aPython = Join-Path (Get-Location) '.venv-trend-ui/Scripts/python.exe'
& $aPython -m pip install -r config/requirements_trend_a.txt
$env:PYTHONPATH='.;quality/checks;handoff/mxh_contract_v2;src/graph'
& $aPython --version
```

`requirements_trend_a.txt` là bộ UI, không phải bộ inference. Môi trường NLP dùng Python 3.12/spaCy 3.8.18 và protocol đã khóa trong [H7_SLM_RUN.md](H7_SLM_RUN.md); không dùng môi trường UI để xuất lại H7. Trên macOS, interpreter venv là `bin/python`, `PYTHONPATH` dùng dấu `:`; không chép đường dẫn `.venv-a4/python.exe` local của người khác làm yêu cầu chung.

Chạy từng lệnh và dừng khi mã thoát khác 0. Không sửa hash, manifest hay ngưỡng để bỏ qua lỗi.

## 3. Checkout sạch: khôi phục H8 nếu thiếu bảng

Manifest và receipt đã có trong Git; một số bảng H8 được đóng trong [ZIP H8](../outputs/trend/h8_lock_7a183262.zip). Hướng dẫn chuẩn và điều kiện ghi ở [H10A_TREND.md — Chạy](H10A_TREND.md#chạy).

1. Kiểm ZIP có SHA256 `cb516cdfc27866822185ca4d6b14fb4a6be4cc1be18738ce7e4589455ee718f5`.
2. Giải nén vào **thư mục mới**; không giải nén thẳng đè repo:

```powershell
$h8Zip = 'outputs/trend/h8_lock_7a183262.zip'
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $h8Zip).Hash.ToLowerInvariant() -ne 'cb516cdfc27866822185ca4d6b14fb4a6be4cc1be18738ce7e4589455ee718f5') { throw 'Sai hash ZIP H8' }
$h8Restore = Join-Path (Get-Location) '.venv-trend-ui/h8_restore'
if (Test-Path -LiteralPath $h8Restore) { throw 'Chọn thư mục khôi phục mới' }
& $aPython -B -m zipfile -e $h8Zip $h8Restore
```

3. Đối chiếu đủ 12 bảng trong `files` của manifest H8 đã commit với hash byte gốc ở thư mục giải nén. Chỉ chép bảng thiếu vào đúng đường dẫn tương đối repo. Nếu đích tồn tại, chỉ so hash; khác byte thì dừng, không ghi đè. Không thay manifest/receipt đã commit bằng file trong ZIP. Chạy mục 4 sau khi đủ bảng.

H7 và raw listing H3 đã có trong gói Git. H7 thiếu hoặc sai hash thì kiểm checkout/gói bàn giao, không chạy lệnh luật cũ để tạo H7 thay thế. Thiếu cache/raw được tham chiếu phải khôi phục đúng nguồn, không thêm vào ignore để bỏ lỗi.

## 4. Kiểm offline hiện hành — chỉ đọc

```powershell
& $aPython -B -X utf8 -m src.gold --check
& $aPython -B -X utf8 -m src.gold.test_subset --check
& $aPython -B -X utf8 -m src.trend verify
& $aPython -B -X utf8 -m src.trend.leaders verify
& $aPython -B -X utf8 -m src.trend.query_check verify
```

| Lệnh | Input/điều kiện | Kết quả mong đợi |
|---|---|---|
| `src.gold --check` | H3 và policy H4 | CSV khóa khớp 100/1.750 ID; không sinh/gán lại nhãn |
| `test_subset --check` | H4, rank/ID và manifest tập con | 25/75 test, 5/kỳ; không đọc văn bản/đầu ra model để chọn lại mẫu |
| `src.trend verify` | H8/H7/R1, H3, config H10a | So byte 605 M1, 363 M2, 363 M4, 121 M5, 3 comparability |
| `leaders verify` | Các nguồn trên và H9 đúng binding | 6.574 hàng leader (831 Group, 1.717 Institution, 4.026 Author) |
| `query_check verify` | H8/H10a, template Q1/Q3 | 10 ca tham chiếu offline; không mở kết nối Neo4j |

Ba lệnh trend `verify` tính lại kết quả từ file để so byte, không ghi đè đầu ra, không inference hoặc đọc nhãn test để tune. Chúng không đo chất lượng NLP mới. Hai lệnh gold chỉ kiểm lựa chọn đã khóa. Lượt rà 05/12/2026 đã chạy đủ 5/5 lệnh thành công; bằng chứng tại [verification.json](../outputs/trend/quality/run_a_spec_review_v1/verification.json).

Chi tiết schema, null, công thức và cách đọc: [H10a](H10A_TREND.md), [H10b](H10B_TOPIC_LEADERS.md), [H11](H11_QUERIES_A.md). `export` là chế độ tạo đầu ra, không thuộc lượt kiểm này. Không dùng CLI audit `--check-only` như một lệnh chỉ đọc: nó còn ghi `integrity_check.json`.

## 5. Mở app và kiểm phần A

Sau khi đủ dữ liệu và các lệnh verify đạt:

```powershell
& $aPython -m streamlit run app/Home.py --server.address 127.0.0.1 --server.port 18501 --browser.gatherUsageStats false
```

Mở `http://127.0.0.1:18501/Xu_huong` hoặc `/a_Chu_de`, chọn nguồn **Bản lưu H8 đã khóa**. Trang 1 dùng H10a; trang 2a dùng Q1/Q3 tham chiếu, evidence, H9/H12 cùng snapshot và link sang 2b. Top-5 chủ đề tương tự dùng cosine của embedding gốc; hình UMAP nằm trong báo cáo A, không phải thuật toán xếp hạng.

Home của B có thử kết nối Neo4j và có thể báo chưa kết nối. File mode của trang A không tự import/xóa DB; thiếu DB không được coi là Cypher live đã đạt. Muốn dùng nguồn Neo4j, B phải có instance đúng H8 và cấu hình credential local theo [RUN_B.md](RUN_B.md). Trang A kiểm content và parity trước hiển thị; mismatch phải dừng, không quay sang snapshot thử. Không đưa password vào URL/Git.

Ca cần đối chiếu khi nghiệm thu chung: x/n và đơn vị điểm phần trăm; chủ đề → nhóm → paper/evidence; mẫu số 0/ca rỗng; affiliation đúng bài; bài nhiều thành viên không đếm trùng; nhóm ít bài. H9/H12 thiếu hoặc sai binding là lỗi dữ liệu, không diễn giải thành “0 nhóm/0 tương tự”. Các thao tác, thông báo và kiểm browser ở [A_PAGES.md](A_PAGES.md), [H10B_TOPIC_LEADERS.md](H10B_TOPIC_LEADERS.md). Hồ sơ cũ trong A_PAGES có đoạn chờ H9/H12; trạng thái hiện hành dùng manifest H9/H12 đã có và cấu hình `a_pages_v1.json`.

Lượt sửa tài liệu này không khởi động app, Neo4j hoặc GraphRAG. RAG có bộ A riêng tại [RAG_QUESTIONS_A.md](RAG_QUESTIONS_A.md): 20/20 tự động không thay chấm tay nguồn, lượt có SLM hay C3 chung. Không gọi model chỉ để đọc/chạy file mode của phần A.

## 6. H7, R5 và báo cáo: đọc đúng nguồn

- **H7:** nguồn hiện hành là `h7_export` từ cache hai shard đã khóa, không phải `src.nlp --config config/trend_nlp.json` dùng đường luật cũ. Xem [protocol H7](H7_SLM_RUN.md). Chỉ khi cần đối chiếu H7 và có đúng môi trường NLP/cache đã khóa mới dùng `python -B -m src.nlp.h7_export verify --cache-dir <cache-merged-đã-kiểm>`; đây là replay hậu xử lý offline, không phải lệnh inference. Không chạy `slm_shards run`, pilot hoặc candidate discovery trong luồng kiểm tài liệu.
- **R5:** đọc [kết quả và giới hạn](R5_EVALUATION.md), không chạy lại `score` hoặc sửa receipt. Có điểm thật theo `user_authorized_assisted_audit`, nhưng `strict_official_AB_complete=false`, `project_quality_claim=false`. Đính chính provenance R4 ở [gói A](../outputs/trend/quality/r7_a_sections_v1/provenance_correction.json); không gọi nhãn có bản nháp model là hai lượt gán độc lập. Giữ nhãn, tracking, quyết định và receipt gốc.
- **Báo cáo:** [hướng dẫn ghép 5 mục A và a.bib](../outputs/trend/quality/r7_a_sections_v1/README.md), kèm coverage 5 kỳ, ví dụ R5 và preview 8 trang. [Script UMAP](../report/trend/figures/a_topic_umap.py) chỉ vẽ 121 tọa độ đã khóa; cần môi trường vẽ riêng có Matplotlib/NumPy nếu muốn dựng lại hình, không cài vào môi trường NLP. Không chạy lại embedding của B.
- **SPEC:** [đối chiếu phần A](SPEC_REVIEW_A.md) ghi bằng chứng và phần còn chờ; không tự thay xác nhận A/B/giảng viên trong SPEC chung.

## 7. Lỗi và bàn giao

| Lỗi | Xử lý |
|---|---|
| Thiếu H8/raw/cache | Kiểm clone/gói khôi phục và hash; không sinh dữ liệu mới để thay |
| `Input hash mismatch` / `replay mismatch` | Dừng, đối chiếu manifest/code/config đúng main và newline policy; không sửa hash hoặc rule |
| `ModuleNotFoundError` | Kiểm interpreter/PYTHONPATH; UI và NLP là hai môi trường; không nâng thư viện NLP để chữa UI |
| H9/H12 khác snapshot hoặc không có dữ liệu | Bàn giao lại nguồn đúng hash; A không tính thay kết quả B |
| Neo4j không khả dụng | Dùng file mode để đọc phần A; phối hợp B nếu cần Cypher live; ghi rõ chưa đo/kiểm live |

B nhận main có phần A đã merge qua PR 39, khôi phục H8 khi cần, chạy 5 lệnh kiểm, ghép báo cáo và cùng nghiệm thu. Dữ liệu chỉ đại diện mẫu 1.750 bài; số bài có chủ đề khác số bài NLP thành công. Không suy từ verify cấu trúc hoặc P_graph thành chất lượng toàn dự án >90%.

## 8. Lịch sử và ghi chú local được bảo toàn

H1/H3 → H4 → H5 → khai thác ứng viên/dev → khóa H7 → khóa H8 là thứ tự xây dựng đã thực hiện. Collector/cleaner có thể tạo timestamp/snapshot mới nên không replay vào thư mục khóa chỉ để mở app. Hướng dẫn gán nhãn/schema ở [TEST_ANNOTATION.md](TEST_ANNOTATION.md); protocol inference/export ở H7_SLM_RUN. Các gói A1/v2/A8 và fixture là lịch sử, không dùng CLI đó làm tuyến hiện hành.

Khối dưới là thay đổi local có sẵn, được giữ nguyên văn để bảo toàn công việc đang làm. Nó tham chiếu `src/nlp/h7_candidates.py` hiện còn untracked; không phải bước bắt buộc của bản chạy H8 và không được dùng để gọi model hoặc đổi từ điển đã khóa trong lượt này.

## Đề xuất ứng viên từ điển bằng SLM

Chạy sau khi checkout có `src/slm`, cấu hình Ollama và đủ năm manifest H5 từ PR #24. Dùng local Ollama với model và digest trong `config/trend_slm.json`.

```powershell
py -3.12 -B -m src.nlp.h7_candidates --output-dir outputs/trend/nlp/candidate_review
```

Script đối chiếu H4 và loại 100 ID gold trước khi đọc HTML từng bài. Prompt lấy ví dụ từ một bài CVPR 2024 ngoài gold, kiểm đúng span và ghi ID cùng hash prompt vào `summary.json`. Tập ứng viên tối đa 330 bài mỗi kỳ. Có thể thêm `--per-edition 5` và dùng thư mục đầu ra riêng để chạy thử 5 bài mỗi kỳ.

`candidates.csv` đếm mỗi tên chuẩn hóa một lần mỗi bài và giữ ví dụ có ID, phiên bản văn bản, span cùng số bài theo kỳ. Cột `existing_entity_ids` gợi ý tên trùng từ điển cũ. Lọc `passes_min_five=true` để tìm tên có ít nhất năm bài trong lượt chạy. Khi duyệt, gộp alias cùng khái niệm, xác định ID chuẩn và điền `decision`, `canonical_id`, `review_notes`. Chỉ đưa mục hai người duyệt vào v3. Xem số bài thành công, lỗi và số cụm bị loại do thiếu span trong `summary.json`. Khi chạy lại, client dùng cache theo model và prompt. Giữ bản CSV đang duyệt ở thư mục riêng để bảo toàn quyết định.

Nguồn đối chiếu hiện hành vẫn là các mục 1–7 ở trên.
