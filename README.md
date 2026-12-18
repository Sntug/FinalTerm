# CV Trend Radar: đồ thị tri thức và phân tích xu hướng nghiên cứu Thị giác máy tính

Dự án xây dựng một đồ thị tri thức từ **1.750 bài báo chính thức (main track) thuộc CVPR và ICCV** qua năm kỳ hội nghị: CVPR 2024, CVPR 2025, CVPR 2026 và ICCV 2023, ICCV 2025 (mỗi kỳ 350 bài). Đồ thị liên kết bài báo, tác giả, tổ chức, quốc gia, kỳ hội nghị cùng ba loại chủ đề (bài toán, phương pháp, bộ dữ liệu). Chủ đề được trích xuất từ tiêu đề và tóm tắt bằng từ điển 221 khái niệm, luật ngữ cảnh spaCy 3.8.18 và mô hình ngôn ngữ nhỏ Qwen3-4B chạy cục bộ (tùy chọn Qwen3-8B diễn giải trong hỏi đáp). Trên bản chụp đã khóa toàn vẹn gồm **10.014 nút** và **45.818 cạnh**, hệ thống thực hiện phân tích mạng xã hội (khoảng cách, thế giới nhỏ, PageRank, Louvain, *k*-core), thống kê xu hướng **trong cùng hội nghị** (khoảng tin cậy Wilson, kiểm định Fisher, hiệu chỉnh Benjamini–Hochberg), nhúng đồ thị FastRP kèm chiếu UMAP hai chiều, và triển khai ứng dụng Streamlit **6 trang** tích hợp hỏi đáp GraphRAG.

- Thành viên thực hiện: **Đinh Tiến Hùng** (23020538 · TienHung229) và **Nông Sơn Tùng** (23020571 · Sntug).
- Mọi kết luận chỉ áp dụng cho mẫu cố định 1.750 bài báo này, không đại diện cho toàn bộ kỷ yếu CVPR hoặc ICCV.

## 1. Số liệu đồ thị tri thức

| Chỉ tiêu | Giá trị |
| --- | ---: |
| Nút | 10.014 |
| Cạnh duy nhất (tổng trọng số 46.800) | 45.818 |
| Loại quan hệ | 10 |
| Bài báo (5 kỳ × 350) | 1.750 |

| Nhãn nút | Số nút | Loại cạnh | Nguồn gốc | Số cạnh |
| --- | ---: | --- | --- | ---: |
| Author | 7.301 | `COAUTHORED_WITH` | Suy diễn | 21.965 |
| Paper | 1.750 | `AUTHORED` | Siêu dữ liệu | 8.437 |
| Institution | 703 | `AFFILIATED_WITH` | Siêu dữ liệu | 7.561 |
| Task | 80 | `COLLABORATED_WITH` | Suy diễn | 2.335 |
| Method | 66 | `PUBLISHED_IN` | Siêu dữ liệu | 1.750 |
| Dataset | 59 | `USES_METHOD` | NLP | 1.192 |
| Country | 50 | `STUDIES_TASK` | NLP | 932 |
| VenueEdition | 5 | `BASED_IN` | Siêu dữ liệu | 703 |
| | | `CITES` | Siêu dữ liệu | 693 |
| | | `EVALUATED_ON` | NLP | 250 |

Tầng ngôn ngữ đóng góp **2.374 / 45.818** cạnh (5,18 %), gắn câu bằng chứng và phủ **1.319 / 1.750** bài báo (75,4 %) trên **205** chủ đề có cạnh hoạt động (từ bộ từ điển **221** khái niệm: 87 bài toán, 66 phương pháp, 68 bộ dữ liệu). Hai loại cạnh suy diễn (`COAUTHORED_WITH`, `COLLABORATED_WITH`) được tính từ siêu dữ liệu tác giả/tổ chức và lưu danh sách mã bài hỗ trợ.

## 2. Kết quả phân tích mạng xã hội

Mạng đồng tác giả có **7.301** tác giả và **21.965** cạnh, phân tách thành **817** thành phần liên thông: thành phần liên thông lớn nhất (LCC) gồm **2.115** tác giả (28,97 % số tác giả, 8.121 cạnh), **798** cụm nhỏ (5.168 tác giả) và **18** tác giả đứng riêng lẻ.

| Nội dung | Kết quả |
| --- | --- |
| Khoảng cách ngắn nhất trung bình | **8,25** bước trong LCC (đường kính 20; 79,8 % cặp ≤ 10 bước); **8,17** bước trên mọi cặp có đường nối |
| Cặp tác giả có đường nối toàn mạng | 2.265.866 / 26.648.650 cặp (**8,50 %**) |
| Đối chiếu 5 mạng ngẫu nhiên liên thông giữ bậc (Maslov–Sneppen) | `C_LCC = 0,8994` vs `C_rand = 0,00656` (gấp ~137 lần); `L_LCC / L_rand = 8,25 / 3,82 = 2,16`; `σ = 63,44` |
| Kết luận thế giới nhỏ | **LCC đạt tiêu chí thế giới nhỏ** theo Humphries & Gurney (`σ = 63,44 > 1`); **toàn mạng chưa đủ cơ sở khái quát** vì mạng phân mảnh thành 817 thành phần và chỉ 8,50 % cặp liên thông (khoảng cách giữa các thành phần rời nhau không hữu hạn) |
| Cộng đồng Louvain (trên LCC) | **38** cộng đồng (quy mô 22–106 tác giả), modularity `Q = 0,928` |
| Lõi cực đại (*k*-core) | `k_max = 35`, **36** tác giả (thuộc cụm `C001` ngoài LCC, bắt nguồn từ một công trình có 36 đồng tác giả) |
| PageRank có trọng số (`α = 0,85`) | Top tác giả: Dahua Lin, Luc Van Gool, Chen Change Loy; top tổ chức (703 tổ chức, 2.335 cạnh hợp tác): Zhejiang University, Tsinghua University, Shanghai Jiao Tong University |

Giải thích: chỉ số `σ > 1` trên LCC chủ yếu bắt nguồn từ hệ số phân cụm rất cao (`0,8994`) khi mỗi bài báo nhiều tác giả tạo thành một đồ thị đầy đủ (clique), trong khi độ dài đường đi trung bình vẫn dài gấp **2,16** lần mạng ngẫu nhiên tương đương. Tương tự, lõi `k_max = 35` phản ánh một bài báo đông đồng tác giả chứ không đại diện cho một nhóm hợp tác lâu dài qua nhiều kỳ hội nghị.

## 3. Chất lượng trích xuất ngôn ngữ và kết quả xu hướng

### Chất lượng trích xuất và độ phủ siêu dữ liệu

| Chỉ số | Giá trị | Ghi chú |
| --- | ---: | --- |
| Độ phủ bài có quan hệ chủ đề | **1.319 / 1.750** (75,4 %) | Tăng từ 1.106 bài (63,2 %) của từ điển 155 khái niệm |
| Tập phát triển 100 bài | P 98,9 % · R 64,7 % · F1 78,2 % | Đánh giá trên bộ phát triển khóa |
| Tập kiểm thử giữ riêng 50 bài (46 dự đoán) | **40 đúng · 4 sai · 2 chưa rõ** | Precision bảo thủ **87,0 %** (bỏ 2 ca chưa rõ: **90,9 %**) |
| Phân tách theo hội nghị trên tập 50 bài | CVPR **21/23** (91,3 %) · ICCV **19/23** (82,6 %) | Phần CVPR recall tham chiếu 32,8 %; ICCV bỏ ca chưa rõ đạt 86,4 % |
| Siêu dữ liệu CVPR 2026 sau bổ sung OpenAlex | **319/350** có tác giả · **285/350** có tổ chức | Tăng từ 178 và 153 bài trước khi bổ sung |

Lượt kiểm định trên 50 bài sử dụng đánh giá một người chấm / tham chiếu có hỗ trợ sau khi đóng băng luật, chưa phải chuẩn vàng độc lập hai người chấm chéo và không phải bằng chứng chứng minh độ chính xác toàn tập đạt trên 90 %.

### Xu hướng nghiên cứu và biểu diễn chủ đề

Cả ba cặp so sánh trong cùng hội nghị (`CVPR 2024 → 2025`, `CVPR 2025 → 2026`, `ICCV 2023 → 2025`) đều vượt qua cổng kiểm tra độ phủ văn bản và tỷ lệ xử lý NLP. Kiểm định Fisher hai phía kèm hiệu chỉnh Benjamini–Hochberg trên toàn họ **205** chủ đề ghi nhận **5 biến động có ý nghĩa thống kê** (`q < 0,05`):

| Chủ đề | Cặp kỳ | Trước → Sau (trên 350 bài/kỳ) | Δ (đpt) | *q* | Kết luận |
| --- | --- | --- | ---: | ---: | --- |
| Vision-Language Model | ICCV 2023 → 2025 | 5 → 30 | +7,14 | 0,0026 | Tăng có bằng chứng |
| 3D Gaussian Splatting | ICCV 2023 → 2025 | 0 → 16 | +4,57 | 0,0026 | Tăng + Ứng viên mới nổi |
| Large Language Model | ICCV 2023 → 2025 | 3 → 19 | +4,57 | 0,0366 | Tăng + Ứng viên mới nổi |
| Neural Radiance Field | ICCV 2023 → 2025 | 12 → 0 | −3,43 | 0,0303 | Giảm có bằng chứng |
| Latent Diffusion | CVPR 2025 → 2026 | 13 → 0 | −3,71 | 0,0447 | Giảm có bằng chứng |

- **Khác biệt mô tả cùng năm 2025:** *Diffusion Model* xuất hiện nhiều hơn ở CVPR 2025 so với ICCV 2025 (52 so với 24 bài, chênh +8,00 điểm phần trăm), trong khi *Attention Mechanism* xuất hiện nhiều hơn ở ICCV 2025 (17 so với 8 bài).
- **Nhúng đồ thị chủ đề:** FastRP (8.192 chiều) trên đồ thị con 9.256 nút và 10.811 cạnh sinh **959** liên kết chủ đề gần nhất (tối đa 5 lân cận/chủ đề ở ngưỡng cosine ≥ 0,02) cùng bản đồ UMAP hai chiều phân tách rõ cụm khuếch tán/sinh ảnh, cụm 3D và cụm đa phương thức.

## 4. Hỏi đáp GraphRAG

| Nhóm câu hỏi | Đúng tự động / tổng |
| --- | ---: |
| Truy vấn 1 bước | 4 / 4 |
| Truy vấn nhiều bước | 8 / 9 |
| Tổng hợp | 3 / 3 |
| Ngoài phạm vi hoặc rỗng | 4 / 4 |
| **Toàn bộ** | **19 / 20** |

Kiểm thử chạy trực tiếp trên Neo4j (tắt dữ liệu mẫu, tắt diễn giải mô hình ngôn ngữ): **20/20** câu không vi phạm kiểm tra nguồn và không sinh mã giả; độ trễ trung bình **0,407 giây**, lớn nhất **0,720 giây**. Câu duy nhất không khớp đáp án chuẩn cũ hỏi về một nhóm nhỏ ở CVPR 2026: sau khi dựng lại mạng với siêu dữ liệu bổ sung, nhóm này không còn bài ở CVPR 2026 nên hệ thống báo rõ `0` bài thay vì suy đoán. Toàn bộ mã bài báo và đường dẫn CVF được trích xuất đều tồn tại trong bản chụp. Chế độ diễn giải tùy chọn bằng Qwen3-8B qua Ollama mặc định tắt và đi qua bộ hậu kiểm mã định danh và số liệu.

## 5. Cài đặt môi trường và chạy ứng dụng

Cần Git và **Python 3.12**. Cài đặt phụ thuộc vào môi trường ảo `.venv-a4`:

```bash
git clone https://github.com/Sntug/FinalTerm.git
cd FinalTerm
python3.12 -m venv .venv-a4
.venv-a4/bin/python -m pip install -r config/requirements_trend_b.txt
```

Tạo tệp `.env` từ [.env.example](.env.example) và cấu hình `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` (không commit `.env`). Khởi chạy ứng dụng Streamlit 6 trang:

- **macOS / Linux:** `./run_app.sh` (tự khởi động Neo4j tại `.neo4j-pilot` nếu chưa chạy; tắt bằng `./stop.sh`).
- **Windows:** `.\run_v5.ps1`.
- Xem chi tiết cách sử dụng từng trang và đọc đồ thị tại [docs/UI_GUIDE.md](docs/UI_GUIDE.md).

## 6. Báo cáo

Thư mục `report/trend/` chứa báo cáo bản nộp hoàn chỉnh: tệp gốc [main.tex](report/trend/main.tex), sáu mục nội dung (`sections/01_intro.tex` đến `sections/06_conclusion.tex`), thư viện [references.bib](report/trend/references.bib), các hình vector PDF trong `report/trend/figures/` và bản PDF đã biên dịch [report/trend/main.pdf](report/trend/main.pdf). Để biên dịch lại PDF cục bộ, chạy `latexmk -pdf main.tex` bên trong `report/trend/` hoặc tải toàn bộ thư mục lên Overleaf.

## 7. Cấu trúc thư mục

```text
FinalTerm/
├── app/                # Ứng dụng Streamlit 6 trang: Home.py, pages/ (5 trang), lib/ và a/
├── config/             # Cấu hình phát hành, khóa chọn mẫu 5 kỳ, lược đồ contracts/v2/, requirements
├── data/
│   ├── raw/            # Phản hồi nguồn lưu đệm theo kỳ
│   └── processed/      # Bản chụp đồ thị và kết quả trích xuất NLP đã khóa (mxh_cv_trend_v5/)
├── docs/               # UI_GUIDE.md, SPEC_trend_app.md
├── handoff/            # Thư viện lược đồ dữ liệu dùng lúc chạy (mxh_contract_v2/contract_v2/) và ghi chú cuối
├── outputs/trend/v5/   # Kết quả SNA, nhúng chủ đề, chỉ số xu hướng, đánh giá chất lượng và GraphRAG
├── quality/            # Bộ câu hỏi kiểm thử GraphRAG và kịch bản kiểm tra ứng dụng
├── queries/            # Các truy vấn Cypher đa bước và kiểm tra ràng buộc bản chụp
├── report/trend/       # Báo cáo LaTeX hoàn chỉnh và main.pdf
└── src/                # Mã nguồn vận hành: clean/, collect/, graph/, integration/, rag/, slm/, trend/
```

## 8. Phân công

| Thành viên | Phần phụ trách |
| --- | --- |
| Đinh Tiến Hùng (23020538 · TienHung229) | Thu thập CVPR (2024, 2025, 2026), bổ sung siêu dữ liệu CVPR 2026, từ điển và trích xuất ngôn ngữ, kiểm định chất lượng, chỉ số xu hướng và nhóm dẫn đầu, truy vấn tổ chức/quốc gia, trang Xu hướng và Khám phá chủ đề, bộ câu hỏi kiểm thử GraphRAG |
| Nông Sơn Tùng (23020571 · Sntug) | Thu thập ICCV (2023, 2025), mô hình ngôn ngữ nhỏ cục bộ, đóng gói và khóa bản chụp đồ thị Neo4j, phân tích mạng xã hội, nhúng chủ đề FastRP/UMAP, hệ thống hỏi đáp GraphRAG, trang Bắt đầu, Nhóm nghiên cứu, Phân tích mạng xã hội, Hỏi đáp và báo cáo |

## 9. Giới hạn đã biết

- **Phạm vi mẫu cố định:** Mọi con số chỉ phản ánh 350 bài mỗi kỳ trong mẫu đã chọn, không đại diện cho toàn bộ kỷ yếu CVPR hoặc ICCV. Các cộng đồng Louvain là cụm hợp tác suy ra từ đồng tác giả trên mẫu 5 kỳ, không đồng nhất với phòng thí nghiệm hay nhóm nghiên cứu chính thức.
- **Độ chính xác và độ bao phủ trích xuất ngôn ngữ:** Độ chính xác bảo thủ 87,0 % trên 50 bài kiểm định vẫn thấp hơn mục tiêu 90 %, và lượt chấm do từng người chấm đơn lẻ thực hiện nên chưa phải chuẩn vàng độc lập hai người chấm chéo. Còn 431/1.750 bài (24,6 %) chưa có cạnh chủ đề do từ điển 221 khái niệm chưa bao phủ hết thuật ngữ mới hoặc cách diễn đạt gián tiếp trong tóm tắt.
- **Thiếu khuyết siêu dữ liệu và độ thưa trích dẫn:** Dù đã bổ sung cho CVPR 2026, vẫn còn 65/350 bài của kỳ này thiếu thông tin tổ chức và 31 bài thiếu tác giả định danh, làm thứ hạng tổ chức ở CVPR 2026 thấp hơn thực tế. Mạng trích dẫn nội bộ chỉ có 693 cạnh (19,5 % số bài được bài khác trong mẫu trích dẫn), chưa đủ dày để xếp hạng bài báo theo trích dẫn.
- **Phạm vi kiểm chứng hỏi đáp và mô hình ngôn ngữ:** Kết quả 19/20 câu trên GraphRAG được đo ở chế độ tắt diễn giải SLM để kiểm tra định lượng không phụ thuộc mô hình sinh. Chất lượng diễn đạt tự nhiên của Qwen3-8B và luồng hỏi đáp toàn cục (tóm tắt cấp cộng đồng) chưa được chấm định lượng đầy đủ trên bản chụp hiện tại.
