# Giao diện CV Trend Radar

## Chạy và đầu vào

Từ gốc checkout, dùng Python đã cài dependency UI và `MXH_RELEASE=v5`. Cấu hình Neo4j, runtime Windows, snapshot v5 và rollback v4 theo [bàn giao v5](../handoff/a/v5/V5_FINAL_HANDOFF.md). Demo local hiện dùng `http://127.0.0.1:8505`.

```powershell
$env:MXH_RELEASE='v5'
$env:PYTHONPATH='.;quality/checks;handoff/mxh_contract_v2'
python -m streamlit run app/Home.py --server.address 127.0.0.1 --server.port 8505
```

Đầu vào là H8, H9, H10/H11/H12 cùng snapshot. Giao diện kiểm hash trước khi ghép dữ liệu; các bộ lọc chỉ chọn kết quả hiển thị. Không sửa raw, NLP, mẫu số, ngưỡng kiểm định xu hướng hoặc chạy lại mô hình. Tiêu chí diễn giải small-world hiện hành của UI là σ > 1 trên LCC; biên nhận H9 cũ được giữ nguyên. Sau khi thay module UI, khởi động lại server và tải lại trang.


## Thiết kế giao diện

Hệ màu và widget dùng chung ở `app/lib/theme.py` + `theme.css`; cấu hình nền sáng ở `.streamlit/config.toml`. Sidebar xanh đậm, chữ sáng, trang đang chọn dùng nền xanh–tím và chữ đậm. Màu nhận diện trang: xu hướng xanh dương, kết nối/nhóm cam, chủ đề xanh lá, hỏi đáp tím. Tiêu đề nằm trong thẻ nền nhẹ; nút, tab, ô chọn có trạng thái hover/focus/disabled rõ ràng. Thẻ số liệu dùng viền màu để phân biệt, đồ thị giữ màu theo loại nút như chú giải.

Giữ widget Streamlit gốc để dùng bàn phím, tìm trong ô chọn và giữ nguyên hành vi bộ lọc. CSS tương thích cả widget BaseWeb cũ và React Aria hiện tại. Mobile cho tab cuộn ngang, sidebar thu gọn bằng nút gốc, thẻ số liệu bốn cột xuống hai; tắt chuyển động khi hệ điều hành yêu cầu. Không thêm font/CDN bên ngoài. Ảnh desktop/mobile và biên nhận kiểm tra lưu local cùng runtime demo.

## Luồng xem

| Trang | Cách xem |
| --- | --- |
| Bắt đầu | Toàn bộ nút được gom theo nhóm tác giả; mặc định chọn nút để xem kết nối, hoặc bật Hiện toàn bộ cạnh. Có tìm tên và lưu khung nhìn. Bốn chỉ số tổng quan giữ nguyên. |
| Xu hướng nghiên cứu | Hai tab Phổ biến và Tăng / giảm, mỗi tab có bộ lọc riêng. Biểu đồ biến động dùng xanh khi tăng, đỏ khi giảm, hover cho tỷ trọng trước/sau. Biểu đồ phổ biến không vẽ thanh Wilson, không hiển thị Wilson trong tooltip/bảng; giá trị gốc vẫn giữ trong CSV. Không hiển thị thẻ số biến động có bằng chứng, q hoặc kết luận kiểm định trong bảng biến động. |
| Tác giả & kết nối | Hai tab Ai nổi bật? và Khoảng cách kết nối; nhóm được xem ở trang Nhóm nghiên cứu. Đồ thị danh sách đã lọc dùng toàn chiều ngang dưới biểu đồ xếp hạng. |
| Khám phá chủ đề | Đồ thị chủ đề, tổ chức, cặp quốc gia và bài nguồn; bảng xếp hạng lấy Neo4j đúng snapshot. Ba thẻ: bài có chủ đề/đủ điều kiện, tỷ trọng, bài hợp tác quốc tế. Không hiển thị thẻ biết tổ chức hoặc khối ID/provenance trích xuất; liên kết bài nguồn còn nguyên. |
| Nhóm nghiên cứu | Bộ lọc kỳ/chủ đề/nhóm ở một hàng; bảng thành viên, chủ đề và bài của nhóm. |
| Hỏi đáp | Câu hỏi mẫu hoặc nhập tiếng Việt/Anh; bài nguồn và đồ thị hiển thị khi có dữ liệu. SLM là tùy chọn và mặc định tắt. |

## Đọc đồ thị và số liệu

- Đồ thị con giữ toàn bộ nút/cạnh được bộ lọc chọn, kể cả nút không có cạnh trong hình. Nút không có cạnh ở đây không đồng nghĩa cô lập trong toàn mạng.
- Bố cục dùng khoảng riêng cho từng tên, tên dài xuống tối đa ba dòng; rê chuột để xem tên đầy đủ. Chiều cao tăng theo số nút, tối đa 1.600px. Bố cục được cố định để không tụ lại sau khi vẽ; vẫn kéo nút, kéo nền và cuộn để phóng to/thu nhỏ được. Có nút Vừa khung và Toàn màn hình khi trình duyệt cho phép.
- Cạnh đồng tác giả/hợp tác tổ chức vô hướng. Số bài chung hiển thị trên cạnh theo vị trí trống, tránh đè tên nút/số khác; hình dày ưu tiên trọng số lớn. Phóng to hoặc rê chuột để xem phần còn lại. Tác giả → bài và bài → chủ đề vẫn có hướng; bấm nút bài để mở nguồn.
- Lọc kỳ giữ affiliation và cạnh đúng bài của kỳ. PageRank/k-core giữ kết quả toàn snapshot, không tính lại theo danh sách đang xem. CSV xếp hạng giữ tên trường gốc, bỏ ba cột `in_main_core`, `community_id`, `is_community_core` cùng bảng hiển thị; H9 gốc giữ đầy đủ các cột này.
- Biến động tỷ trọng là chênh lệch mô tả giữa hai kỳ, đơn vị điểm phần trăm. Màu tăng/giảm không khẳng định ý nghĩa thống kê. Các kết quả q, kiểm định và giới hạn vẫn nguyên trong artifact; việc ẩn UI không thay kết luận khoa học.
- Kết luận small-world vẫn ở tab Khoảng cách kết nối; chất lượng NLP và giới hạn mẫu nằm trong bàn giao v5. Không coi việc bỏ thông báo Home hay tab dữ liệu là đã đạt các mục tiêu này.

## Chỉ số mạng và cách tìm

Ở tab Ai nổi bật?, chọn Mạng = Tác giả và bật **Chỉ xem cụm lớn nhất (LCC)** để lọc 2.115 tác giả thuộc 38 nhóm L của snapshot v5. Hình vẫn vẽ tối đa số tác giả đang chọn (5–100), không tự vẽ cả 2.115 người. Nhóm L001–L038 là các cộng đồng Louvain bên trong LCC; C là thành phần nhỏ ngoài LCC, S là tác giả đứng riêng. Đây là nhóm suy từ đồng tác giả, không phải lab chính thức. Số sau chữ xếp theo quy mô giảm dần trong từng loại (hòa thì theo ID nhỏ nhất); không phải hạng theo kỳ.

LCC là thành phần có nhiều tác giả nhất mà mọi cặp đều có đường đi. Lõi k lại yêu cầu mỗi người có ít nhất k đối tác ngay trong lõi. Muốn xem toàn bộ lõi cao nhất v5: bỏ lọc LCC/nhóm, chọn k-core tối thiểu 35 và số tác giả ít nhất 36. Lõi này có 36 người thuộc C001, ở ngoài LCC.

| Cột/chỉ số | Ý nghĩa và cách tính |
| --- | --- |
| Số đối tác | Số đồng tác giả khác nhau có ít nhất một bài chung. |
| Tổng trọng số | Cộng số bài chung trên từng cạnh. A–B có 2 bài, A–C có 3: 2 đối tác, tổng trọng số 5; số bài riêng có thể nhỏ hơn 5. |
| Số bài (mọi kỳ) | Số ID bài khác nhau có tác giả đó, trong mẫu 5 kỳ. |
| PageRank / Hạng | Điểm kết nối có trọng số, alpha 0,85; cộng tác với người có điểm cao góp nhiều hơn. Hạng sắp điểm giảm dần, không phải chất lượng công trình. |
| k-core | k lớn nhất mà tác giả còn lại sau khi lặp loại những người có dưới k đối tác trong nhóm còn lại; đếm đối tác, không dùng tổng trọng số. |
| Thuộc lõi k cao nhất (H9, ẩn ở bảng xếp hạng) | 1 nếu core_number bằng k lớn nhất toàn mạng; v5 k=35, có 36 tác giả. Đây không phải LCC. |
| Cộng đồng (H9, ẩn ở bảng xếp hạng) | Nhãn phân nhóm: Louvain có trọng số trên LCC; ngoài LCC dùng thành phần liên thông nhỏ/tác giả đơn lẻ. |
| Hạt nhân nhóm (H9, ẩn ở bảng xếp hạng) | 1 cho người đứng đầu PageRank tính riêng trên nhóm đó; khác lõi k và không xác nhận chức danh trưởng lab. |
| Modularity 0,928 | So sánh tổng kết nối nội nhóm với kỳ vọng ngẫu nhiên giữ bậc, cộng qua 38 nhóm LCC; không phải độ chính xác 92,8%. |

Bar quy mô nhóm đếm số tác giả toàn mẫu. Bảng nhóm theo kỳ đếm bài riêng (mỗi bài tính một lần/nhóm) và số thành viên có bài ở kỳ đó; nhãn nhóm/hạt nhân vẫn từ toàn mẫu. Lõi 35 hiện được tạo bởi 36 tác giả cùng có bài *Large-scale Codec Avatars: The Unreasonable Effectiveness of Large-scale Avatar Pretraining*, sinh 36×35/2=630 cặp. k-core cao vì vậy không tự chứng minh hợp tác lâu dài.

Louvain tối ưu modularity có trọng số: ưu tiên tổng trọng số cạnh nội nhóm cao hơn kỳ vọng ngẫu nhiên giữ tổng bậc có trọng số. Thuật toán thử chuyển tác giả sang nhóm lân cận để tăng Q, gom nhóm thành nút rồi lặp; không đặt trước 38 nhóm. Trên LCC 2.115 tác giả, seed=42, resolution=1, kết quả có 38 cộng đồng (22–106 người). Mục đích là nhận diện nhóm hợp tác thường xuyên, so quy mô và tìm người kết nối nổi bật; không phân theo nhãn NLP hay khẳng định lab chính thức. Các cộng đồng vẫn có đường nối với nhau trong LCC.

Small-world xét hai đặc trưng: gom cụm mạnh và đường đi ngắn so với mạng ngẫu nhiên tương đương. UI dùng quy ước phổ biến sigma=(C/C_rand)/(L/L_rand)>1 trên LCC. V5: C≈0,8994, C_rand≈0,006561; L≈8,2495, L_rand≈3,8177; sigma≈63,44 nên **LCC đạt tiêu chí small-world theo σ**. L/L_rand≈2,16 vẫn được báo cáo mô tả, không là ngưỡng loại. Không dùng ngưỡng tỷ lệ cặp liên thông để quyết định LCC.

UI gộp kết luận LCC/toàn mạng thành một thông báo ngắn. **Toàn mạng chưa kết luận small-world**: 7.301 tác giả thuộc 817 thành phần, chỉ 2.265.866/26.648.650 cặp có đường đi (8,5%). Khoảng cách trung bình mọi cặp toàn mạng không hữu hạn, nên không được dùng σ của LCC cho toàn mạng. Chỉ mở rộng kết luận khi toàn mạng liên thông và chính là LCC; hiện chưa đo σ riêng cho từng thành phần khác.

Trong tab khoảng cách: 8,25 là trung bình đường đi ngắn nhất trên 2.235.555 cặp trong LCC; 8,17 là tổng khoảng cách trên 2.265.866 cặp có đường đi của mọi thành phần chia số cặp đó. Đây là trung bình theo cặp, không phải trung bình đều giữa các cụm. Tổng cặp toàn mạng = 7.301×7.300/2 = 26.648.650, không tính cặp chính mình hoặc đếm lại B–A. 817 thành phần gồm LCC, 798 cụm nhỏ và 18 tác giả đơn lẻ. Đường kính LCC 20 là khoảng cách ngắn nhất lớn nhất giữa hai người trong LCC.

Quy tắc hiển thị nằm ở `app/lib/sna.py::small_world_assessment`; không dùng trường `conclusion` lịch sử trong summary. `outputs/trend/v5/sna/summary.json`, config và biên nhận H9 khóa vẫn giữ ngưỡng bổ sung cũ để replay/kiểm hash; chúng không phải tiêu chí UI hiện hành. Đây là thay cách đánh giá, không cải thiện dữ liệu hay tính lại chỉ số. Với 5 mạng tham chiếu và phép chiếu mỗi bài thành clique, σ>1 là bằng chứng theo thước đo đã chọn, không phải chứng minh tuyệt đối hoặc suy rộng ra toàn lĩnh vực.

Muốn kiểm tốt hơn: rà ID tác giả/thiếu tác giả và cầu nối có nguồn, mở rộng lịch sử bài đồng tác giả, rồi tạo snapshot phân tích mới. Mỗi bài nhiều tác giả tạo clique nên C và k-core có thể cao chỉ từ một đội lớn; cần diễn giải hoặc dùng thêm đối chứng tác giả–bài. NLP chủ đề không đổi mạng đồng tác giả. Không có bảo đảm dữ liệu đầy đủ hơn sẽ làm mọi chỉ số đẹp hơn.

Tham khảo định nghĩa: [k-core](https://networkx.org/documentation/stable/reference/algorithms/generated/networkx.algorithms.core.core_number.html), [modularity](https://networkx.org/documentation/stable/reference/algorithms/generated/networkx.algorithms.community.quality.modularity.html), [sigma](https://networkx.org/documentation/stable/reference/algorithms/generated/networkx.algorithms.smallworld.sigma.html). Số liệu cụ thể lấy từ `outputs/trend/v5/sna/summary.json`, `kcore.csv` và H8; không sửa artifact khóa khi dọn UI.


## Ví dụ trang Nhóm nghiên cứu

Với v5, chọn CVPR2026, không lọc chủ đề, nhóm L024:

| Hiển thị | Cách hiểu |
| --- | --- |
| Hạng 1/256 | Đứng đầu 256 nhóm có bài trong CVPR2026, theo số bài giảm dần, hòa thì xét số tác giả hoạt động rồi mã nhóm. Không phải xếp hạng chất lượng. |
| 5 bài trong kỳ | 5 ID bài riêng biệt có ít nhất một thành viên L024; bài có nhiều thành viên vẫn đếm một lần. |
| 23 tác giả hoạt động | 23 người trong nhóm có ít nhất một bài ở kỳ đó. |
| 47 thành viên | Toàn bộ thành viên L024 trong mẫu 5 kỳ; không thay bằng số người có bài riêng CVPR2026. |
| Gerard Pons-Moll | Người đứng đầu PageRank nội bộ, không tự xác nhận chức danh trưởng nhóm. |

Ví dụ đơn giản về Louvain: A–B–C thường viết chung, D–E thường viết chung và C có bài với D. Louvain có thể tách hai cộng đồng L trong cùng một LCC. Nếu X–Y chỉ viết với nhau và không nối tới LCC thì đó là cụm C riêng. L024 là nhóm L số 024; C001 là cụm ngoài LCC số 001. V5 C001 có 80 thành viên và người nổi bật Ehsan Adeli.

Bộ chọn chủ đề cung cấp bảng nhóm liên quan và có thể chọn sẵn nhóm phù hợp; các thẻ bài/hạng/thành viên vẫn là thống kê nhóm theo kỳ, không đổi thành số bài chỉ có chủ đề đó. Bảng H10b ở dưới đếm riêng bài của chủ đề.

## Dùng chatbot

Trên demo đã cấu hình Neo4j v5, giữ **SLM tắt** để dùng ngay. Bấm “Chủ đề nào tăng mạnh nhất ở CVPR?”, rồi bấm “Nhóm nào đang làm chủ đề đó?”; câu thứ hai lấy chủ đề từ lượt trước. Ví dụ độc lập: “Tổ chức nào làm NeRF?”. Mở Bài được trích để đối chiếu, bấm Xóa hội thoại khi muốn bỏ ngữ cảnh cũ. Phạm vi là dữ liệu CVPR2024–2026 và ICCV2023/2025 của dự án, không phải tìm kiếm web tổng quát.

Chế độ tắt SLM truy xuất bảng và Neo4j theo luật, không gọi Ollama. Khi chuyển sang máy khác, cấu hình `MXH_RELEASE=v5`, `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` cùng bảng/snapshot v5 theo bàn giao. Không cần API key cho Ollama local.

Bật SLM chỉ khi muốn thêm diễn giải hoặc hỗ trợ nhận dạng câu hỏi khó. Code đọc `config/trend_slm.json`: host `http://127.0.0.1:11434`, model `qwen3:8b`, kiểm digest khớp cấu hình. Không tự động tải/chọn model 4b cho chatbot dù file có trường fallback. Ollama phải đang chạy và có model đúng; xem `ollama list`, sau đó bật tùy chọn trên trang. Có thể chậm khi nạp/sinh câu trả lời; timeout hiện 600 giây/lần và tối đa 2 lần thử lại. Mỗi câu chỉ truy xuất/diễn giải kết quả, không chạy lại NLP cho 1.750 bài. Nếu SLM lỗi, câu trả lời theo luật vẫn có thể được giữ cùng thông báo thiếu diễn giải.

## Cache graph tổng thể

Graph tổng thể giữ đủ ID/nút/cạnh; chỉ đổi cách vẽ. Tác giả dùng membership H9 đã kiểm hash, bài báo đặt theo nhóm tác giả chiếm nhiều nhất, các loại nút khác được gom riêng. Đây là bố cục hiển thị, không đổi kết quả phân nhóm. Nếu không có membership cùng snapshot, bố cục dùng thành phần đồng tác giả của graph.

Vị trí được tính sẵn và tắt mô phỏng vật lý. HTML được cache ở server; trong phiên trình duyệt, khung nhìn/zoom/nút chọn/vị trí nút đã kéo được lưu riêng theo chữ ký snapshot và phiên bản bố cục. Khi chuyển trang quay lại không tính lại bố cục hay chạy mô phỏng; iframe vẫn phải dựng lại. Storage bị chặn thì bỏ qua cache phía trình duyệt, các vị trí cố định vẫn dùng được.

Mặc định không vẽ toàn bộ cạnh để tránh lớp đường che kín nút. Chọn một nút sẽ hiện các cạnh nối trực tiếp; checkbox cho phép bật toàn bộ. Dòng số cạnh ở Home ghi tổng trong dữ liệu, không khẳng định mọi cạnh luôn đang hiện.

## Kiểm tra

Chạy `python -m unittest app.test_graph_cache_ui app.test_ui_readability app.test_ui_experience app.test_pages_b quality.checks.test_v5_demo_merge` với cấu hình v5/Neo4j phù hợp. Test mật độ dùng 100 tổ chức và đồ thị sao 62 bài để kiểm không mất nút/cạnh, tên có khoảng riêng và liên kết bài còn nguyên. Chạy thêm `node app/test_graph_ui.js` để kiểm khôi phục camera, thay nút chọn A→B và tránh chồng nhãn số cạnh. Phiếu chạy thực lưu local cùng bản demo; không xem kiểm UI là nghiệm thu ngữ nghĩa nhãn, Qwen hoặc toàn bộ đồ án.


Kiểm browser hiện hành (Edge đã cài, cần `playwright` trong môi trường kiểm riêng):

```powershell
python quality/checks/ui_demo_browser_check.py --url http://127.0.0.1:8505 --out .venv-a4/v5_finalize/ui_refresh/browser_current
```

Script dùng phiên headless mới, chụp sáu trang, kiểm dropdown/tab và màn hình 390px, không dùng phiên duyệt cá nhân. `a_pages_browser_check.py` và `ui_experience_browser_check.py` giữ làm lịch sử selector cũ; không dùng để nghiệm thu UI hiện tại.

## Lịch sử

Các biên nhận UI ngày 06–07/12, PR32 và kết quả trước v5 giữ ở lịch sử Git/[A_PAGES](A_PAGES.md). Bản 11/12 nối UI `Tung` sau PR51/52, sau đó tinh gọn tab/thông báo và giãn đồ thị theo yêu cầu xem demo. Dữ liệu khóa và khả năng chọn lại profile v4 giữ nguyên.
