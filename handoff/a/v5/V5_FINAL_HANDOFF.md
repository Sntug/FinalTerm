# V5: bản tích hợp candidate để demo

Ngày 11/12/2026. Nhánh `release/v5-integration` nối dữ liệu A `4538bd69` và graph/SNA/embed B `aa6a843b`. NLP giữ nguyên C2 `fb00a3f1`; không sửa theo hold-out, không gọi Ollama/Qwen. Profile mặc định là **v5 candidate**; v4 còn nguyên để rollback. Việc hợp nhất main được theo dõi tại [PR51](https://github.com/Sntug/FinalTerm/pull/51); nghiệm thu cuối của B được ghi riêng, chưa có xác nhận thay B.

## Kết quả và giới hạn

| Chỉ số | v4 | v5 |
|---|---:|---:|
| Bài có Task/Method/Dataset | 1.106/1.750 (63,2%) | 1.319/1.750 (75,4%) |
| Bài chưa có quan hệ chủ đề | 644/1.750 | 431/1.750 |
| Cạnh NLP | 1.693 | 2.374 |
| Chủ đề có cạnh | 144 | 205 |

V5 giảm 213/644 bài chưa có nhãn (33,1%). Mỗi kỳ vẫn 350 bài; số chưa có nhãn lần lượt CVPR2024:92, CVPR2025:90, CVPR2026:95, ICCV2023:77, ICCV2025:77. Metadata CVPR2026 có tác giả 319/350, tổ chức 285/350. ID, JSON null, provenance và evidence của dữ liệu khóa giữ nguyên.

Hold-out gộp 50 bài: **40 đúng, 4 sai, 2 chưa rõ trên 46 dự đoán**. Precision bảo thủ **40/46 = 87,0%**; bỏ hai ca chưa rõ là 40/44 = 90,9%. Đây là tham chiếu có hỗ trợ/một người chấm, không phải gold độc lập hay bằng chứng chính xác toàn corpus trên 90%. Hai ca chưa rõ vẫn được giữ riêng. Chọn v5 để demo theo yêu cầu ưu tiên coverage và giữ v4; chưa gọi đạt mục tiêu 90%.

Mạng: 7.301 tác giả, 817 thành phần, LCC 2.115/7.301 (29,0%), cặp có đường đi 8,50%. **Chưa đủ bằng chứng small-world**; sigma cao riêng LCC không thay thế kiểm tra tính liên thông và độ dài đường đi tương đối. Không thêm cạnh suy đoán để làm đẹp số liệu.

## Input/output khóa

- H7: `data/processed/mxh_cv_trend_v5/nlp/`; metadata `data/processed/cvpr2026/h5_metadata_v2_r2/`.
- H8: `data/processed/mxh_cv_trend_v5/graph/`; snapshot `snapshot:v2:6aa9a4162c6383b26326c0def321e069899e18ead35effb174022dc3606ba26e`, content SHA-256 `3f2602113642749838a3446ecda90f81c3ef32d321cc776fcd5c0d35cdc5eef5`.
- H10a/H10b: `outputs/trend/v5/metrics/`; H11: `outputs/trend/v5/h11_a/`. Cùng thuật toán/thống kê và mẫu số cũ. H10a có 205 chủ đề, 3/3 cặp qua cổng so sánh; 2 emerging candidate, không coi mọi mức tăng là có ý nghĩa.
- H9/H12: CSV B đã tạo; manifest mới chỉ ràng buộc đúng byte/snapshot và kiểm lại membership/đếm nhóm. A không chạy lại embedding hoặc bịa runtime benchmark.
- RAG: `outputs/trend/v5/rag/`; phiếu kiểm thực `outputs/trend/v5/finalization/`; precision `outputs/trend/v5/final_quality_summary.json`.

Adapter `src/trend/v5_release.py` dùng pin provenance tường minh vì H7 đầy đủ thiếu hai khóa legacy trong summary. Không sửa summary/manifest đã khóa, không đổi thuật toán NLP hay code v4.

## Chạy thực tế

Chạy từ gốc checkout. Dùng Python 3.12 và các dependency khóa trong `config/requirements_trend_b.txt`, `config/requirements_trend_a*.txt`. Trên máy hiện tại runtime đã chuẩn bị tại `.venv-a4/v5_finalize/runtime_env/Scripts/python.exe`; đây là môi trường local, không đưa vào Git.

Windows trên checkout hiện tại:

```powershell
.\run_v5.ps1
```

App nghe tại `http://127.0.0.1:8505`. Launcher dùng Neo4j v5 riêng tại Bolt 17688 / HTTP 17475 nếu có runtime local; đọc bí mật từ `.venv-a4/v5_finalize/runtime/env.json`. Không cần Ollama, toggle diễn giải SLM mặc định tắt. Launcher tự khởi động lại instance local khi cần; không sửa DB v4.

Máy khác: tạo môi trường và Neo4j riêng, đặt `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` theo máy, không commit mật khẩu. `python` dưới đây là Python của môi trường đó; trên PowerShell đặt `$env:PYTHONPATH='.;quality/checks;handoff/mxh_contract_v2'` và `$env:PYTHONIOENCODING='utf-8'` trước khi chạy.

```powershell
python -m src.trend.v5_release verify
python -m src.integration.v5_finalize prepare
python -m src.integration.v5_finalize load-db
python -m src.integration.v5_finalize h11 --http-url http://127.0.0.1:17475
python -m src.integration.v5_finalize rag
python -m src.integration.v5_finalize smoke
$env:MXH_RELEASE='v5'
python -m streamlit run app/Home.py --server.port 8505
```

`load-db` kiểm hash H8 trước khi kết nối/ghi; từ chối DB khác `neo4j` và mọi node thuộc project đang mang snapshot khác hoặc null, bao gồm v4: chọn instance v5 riêng. `rag` chạy đúng 10 câu A + 10 câu B, fixture tắt, SLM tắt. Mỗi truy vấn RAG v5 kiểm tag của toàn bộ node trước khi đọc; DB rỗng/lẫn phiên bản sẽ báo cần chọn đúng DB. `activate` chỉ đổi default khi receipt RAG/smoke cùng snapshot đã đạt kiểm kỹ thuật. Nếu dùng private env JSON trên máy hiện tại, thêm `--env-file .venv-a4/v5_finalize/runtime/env.json` cho các lệnh có kết nối DB. `export` tạo artifact mới, `verify` chỉ đối chiếu byte; không xóa artifact khóa để chạy lại.

Rollback: `$env:MXH_RELEASE='v4'` rồi chạy Streamlit bằng môi trường hiện hành. Ba trang Home/Xu hướng/Chủ đề với bảng lưu v4 đã smoke đạt; RAG/truy vấn trực tiếp v4 cần trỏ tới DB v4 đúng snapshot, không dùng chung DB đang nạp v5. Cách khôi phục bảng v4 có trong README mục 7.

## Kiểm chứng và bàn giao

- H10a/H11/H10b replay byte khớp; live H11 10/10 case, 171 dòng nguồn, content Neo4j trước/sau khớp H8.
- RAG thực: **19/20** tự động khớp, 20/20 không vi phạm kiểm nguồn; không fixture, không model. A05 hỏi C065 ở CVPR2026: membership đổi khi dựng lại mạng, hiện có 0 bài nên oracle dương cũ rỗng. App báo rõ 0 bài/không có chủ đề. Giữ nguyên câu và điểm 0, không nâng thành 20/20. B08 đã kiểm luồng nhóm có dữ liệu.
- `rag_evidence_review.jsonl`: lượt rà có hỗ trợ 20 câu; mọi ID bài được trích và CVF link tồn tại trong H8, file nguồn tồn tại. Không đánh dấu human hay A/B đồng xác nhận. Kiểm này không chứng minh mọi nhãn NLP trích đúng ngữ nghĩa.
- Smoke v5: 6/6 trang và một lần gửi câu hỏi thực, có câu trả lời không fixture/vi phạm; Qwen 0 lần gọi. Kiểm bằng Streamlit AppTest, chưa phải nghiệm thu giao diện thủ công toàn luồng.
- Hồi quy cuối: **138 ca, 130 đạt, 8 skip, 0 lỗi**; receipt `finalization/regression_tests.json` ghi từng lý do skip. Replay chỉ đọc xác nhận 117 file giữ nguyên hash và mtime. Bốn vấn đề review quan trọng đã sửa với test tái hiện thất bại trước/sau; phạm vi review và hai minor còn lại ở `finalization/review_notes.json`.
- Test hồi quy cũ chạy với `MXH_RELEASE=v3` vì fixture H10/H11 lịch sử là v3. Khôi phục đúng byte 12 bảng v3/v4 từ checkout gốc để chạy, không đưa dữ liệu local dư vào commit. Test shell symlink cần quyền Windows/Linux riêng; ghi phạm vi skip trong receipt kiểm thử.

B kéo `main` sau khi PR51 được hợp nhất, đọc phiếu `finalization/` và thử các câu demo/ca quan trọng; trước thời điểm đó dùng nhánh tích hợp. Không cần chạy lại NLP hay Qwen 5–6 giờ. Báo cáo/demo phải dùng số liệu v5 ở trên, giữ ghi chú 87,0% và small-world chưa đạt; không dùng kết quả RAG/v3 cũ làm kết quả v5. Main nhận thay đổi qua PR51 sau kiểm tra cuối. Phần ghép giao diện giữ đồ thị đầy đủ và cách lọc của PR49/52, kèm công bố chất lượng v5; không thay snapshot đã khóa.
