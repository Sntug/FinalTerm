# H10a — bảng xu hướng từ H8 thật

Phạm vi: M1, M2, M4, M5 theo [SPEC §6.3](SPEC_trend_app.md#63-chỉ-số-xu-hướng). Đọc H8/H7/R1 offline; không cần Neo4j, spaCy hay Ollama để tính bảng, không gọi lại model, không sửa cấu hình NLP, từ điển hoặc luật. H10b, Q1/Q3, trang 1/2a và đánh giá test/audit là các phần tiếp theo.

## Nguồn và cấu hình

- PR [#30](https://github.com/Sntug/FinalTerm/pull/30) đã merge bằng merge commit `b7ada8e9904abf99a429120522bc5a6252bc53c5`; mốc phiếu trắng `84e2c50a39b9a16770b8aa5f95c8ac6b0130d840` còn nguyên trong lịch sử.
- Snapshot H8: `snapshot:v2:7a1832626cf66eae52dfeeefc71efa108317366a6f46fe6bd2fb487b6803926f`.
- Graph content SHA256: `95073a7c04488af7afaa906f135fe5d693a54a81990268d75f0ed7c787761af6`.
- Hash manifest H8/H7 và receipt R1 được ghim trong [trend_metrics.json](../config/trend_metrics.json). Bộ nạp kiểm fingerprint, toàn bộ hash file trong hai manifest, graph content, ba điều kiện R1, liên kết H7→H8, provenance NLP và abstract từng bài. Không dùng H8 thử hoặc kết quả SNA từ snapshot cũ.
- Bộ nạp phát lại listing H3 từ raw đã lưu: kiểm hash listing, thứ hạng theo seed `20261103`, tập 350 bài mỗi kỳ, ID/URL, registry và lock. So tập ID, không suy luận từ câu mô tả thuật toán trong lock lịch sử.
- **Giới hạn quy trình:** file `trend_metrics.json` được tạo ngày 02/12 sau khi H8 đã khóa; chưa được tạo/khóa đúng C0. Các ngưỡng được chép nguyên từ SPEC/PLAN đã có: coverage văn bản/NLP ≥95%, lệch coverage ≤5 điểm phần trăm, q<0,05, M4 `<1%` → `≥3%` và `x_sau≥15`. Không điều chỉnh theo kết quả lần chạy này. Giới hạn số dòng UI/truy vấn thuộc H11/trang app; bộ xuất H10a không cắt top-k.

## Chạy

Dùng Python 3.12, thư viện chuẩn và code trong repo; H10a không cần cài thêm gói. Tại thư mục gốc project trên PowerShell:

```powershell
$env:PYTHONPATH='.;quality/checks;handoff/mxh_contract_v2;src/graph'
.venv-a4/python.exe -m unittest quality.checks.test_trend_metrics -v
.venv-a4/python.exe -m src.trend export
.venv-a4/python.exe -m src.trend verify
```

Trên M1 dùng `python3` thay `.venv-a4/python.exe` và `export PYTHONPATH=.:quality/checks:handoff/mxh_contract_v2:src/graph`. `--config` chọn cấu hình; `--output-dir outputs/trend/<thư_mục_mới>` dùng để kiểm xuất độc lập. `verify` tính lại toàn bộ và so từng byte, không ghi file. `export` chỉ tạo file mới hoặc chấp nhận file đã có giống byte; gặp file khác byte thì dừng trước khi ghi bất kỳ đầu ra nào. Manifest được xuất cuối.

Checkout sạch cần khôi phục các bảng H8 chưa lưu rời trong Git từ [gói H8 đã khóa](../outputs/trend/h8_lock_7a183262.zip), SHA256 `cb516cdfc27866822185ca4d6b14fb4a6be4cc1be18738ce7e4589455ee718f5`. Giải nén vào thư mục tạm mới; với mỗi đường dẫn trong ZIP, chỉ chép nếu đích chưa có, hoặc kiểm hash nếu đích đã có. Không ghi đè file khác byte. Đặt đủ 12 bảng ở `data/processed/mxh_cv_trend/graph/`; manifest và receipt phải khớp cấu hình. H7 và raw listing H3 đã có trong Git. H10a chỉ đọc hash các sidecar dự đoán H7, không đọc nhãn gold test để lựa chọn luật/ngưỡng.

## Đầu ra và cách đọc

Thư mục [outputs/trend/metrics](../outputs/trend/metrics/): CSV UTF-8 BOM, kết thúc dòng LF; số thực dùng dấu chấm; ô rỗng là null/N/A; boolean `True`/`False`; mảng lý do là JSON. Mỗi dòng có `snapshot_id`.

| File | Số dòng | Nội dung |
|---|---:|---|
| `topic_share.csv` | 605 = 5 × 121 | M1: `x`, `n`, `selected_count`, `share`, Wilson 95%, `analyzable_fraction=n/selected_count` |
| `topic_change.csv` | 363 = 3 × 121 | M2: hai x/n, `delta_pp`, gate/lý do, p Fisher hai phía, q BH và nhãn |
| `emerging.csv` | 363 = 3 × 121 | M4: giữ mọi chủ đề; lọc `is_candidate=True` khi hiển thị ứng viên |
| `venue_gap_2025.csv` | 121 | M5: `left=CVPR2025`, `right=ICCV2025`, chênh CVPR−ICCV; chỉ mô tả |
| `comparability.csv` | 3 | Mẫu số, coverage, kiểm chọn mẫu, gate và lý do của từng cặp cùng hội nghị |

`share` và Wilson dùng thang 0–1. `delta_pp` là **100 × chênh tỷ trọng**, đơn vị điểm phần trăm. `n` đếm paper ID lõi riêng biệt, accepted trong H8, registry verified/main/core, có title+abstract và receipt NLP thành công; **bài không có cạnh chủ đề vẫn nằm trong n**. `x` đếm mỗi paper ID/chủ đề đúng một lần, không nhân theo tác giả, số lần nhắc hoặc trọng số cạnh.

Tập chủ đề cố định của lần xuất là 121 nút Task/Method/Dataset accepted trong H8 (49/49/23), không phải toàn bộ 137 mục từ điển. Mọi chủ đề đều có dòng ở mọi kỳ, kể cả x=0; BH xét đủ 121 chủ đề trong từng cặp, trước bộ lọc UI. Cặp không qua gate vẫn có x/n và Δ, nhãn `chỉ mô tả`, p/q null và không có ứng viên M4. Khi n=0, share/CI/Δ null. `0 ở kỳ trước` chỉ là chưa thấy trong mẫu.

`summary.json` giữ tổng đếm, mẫu số, số bài có/không có cạnh theo kỳ và giới hạn. `metrics_manifest.json` giữ hash đầu ra cùng hash code/config, H8/H7/R1, H3 và schema đã dùng. Hash nguồn là byte gốc, ngoại trừ các file Python cùng policy/lock/registry đầu vào H3 được liệt kê trong `lf_normalized_sources`: chuẩn hóa CRLF→LF khi tính hash để đối chiếu Windows/M1; không sửa file nguồn. Hash bảng H8/H7 và receipt luôn theo byte gốc.

## Kết quả lần xuất trên H8 đã khóa

- Mỗi kỳ có 350/350 bài đủ văn bản và NLP thành công; cả 3/3 cặp qua gate. Số bài có ít nhất một cạnh theo CVPR2024/2025/2026, ICCV2023/2025: 138/350, 143/350, 116/350, 153/350, 131/350. Tổng 681/1.750 bài có cạnh; **1.069/1.750 bài không có cạnh vẫn thuộc mẫu số**.
- Sau BH: 362/363 dòng M2 `chưa đủ bằng chứng`, 1/363 `giảm có bằng chứng`. Dòng đó là Diffusion Model, CVPR2025→2026: 21/350→2/350, Δ=−5,4286 điểm phần trăm, p≈0,0000511893, q≈0,00619391.
- M4 có 0/363 dòng đạt tiêu chí ứng viên. Không nới ngưỡng để tạo kết quả tăng/mới nổi.
- 23/23 test H10a đạt, gồm fixture 14/350→28/350 (+4 điểm phần trăm), đếm lặp, gate fail, n=0, Fisher/BH, ngưỡng M4 và kiểm bất biến đầu ra. Receipt xuất/verify: [h10a_release](../outputs/trend/h10a_release/).

Các kết luận trên chỉ áp dụng cho mẫu và NLP đã khóa. Wilson/Fisher/BH không bao gồm lỗi trích xuất; kết quả không chứng minh xu hướng của toàn bộ hội nghị hoặc sự mới lạ trong tài liệu. R3/R4 và chấm test chính thức vẫn theo [QUALITY_PLAN_A.md](QUALITY_PLAN_A.md), độc lập với H10a.

## Bàn giao B

Checkout nhánh H10a, khôi phục H8 từ ZIP nếu cần, chạy test rồi `src.trend verify`; đối chiếu hash manifest H10a với receipt xuất. Dùng `topic_share/topic_change/emerging/venue_gap_2025` cho app/RAG, đọc `comparability.csv` trước khi diễn giải M2/M4. B tiếp tục H9/H12 trên H8 thật; A làm H10b sau khi nhận H9 đúng snapshot, đồng thời có thể triển khai Q1/Q3 và trang 1/2a. Không đổi mốc phiếu trắng hay coi H10a là đã hoàn tất đánh giá chất lượng.
