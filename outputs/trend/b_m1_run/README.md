# Chạy SLM trên M1 (PR #27)

## Cập nhật 30/11/2026 19:20: shard 1/2 đang chạy

Quyết định: B chạy shard 1 trên M1, chấp nhận NER F1 lệch 0,0216. Ngưỡng 0,02 là ngưỡng tự đặt cho bước này, không phải cổng của SPEC.

### Commit mới của A (`3d859ae8`)

- Hai lỗi đã sửa: `compare-dev` tra response của A theo `progress.json` của A; test shard mock thẳng `platform.platform`.
- Phần khóa không đổi: `config/a_slm_inference_v1.json` (`68866ed8…`), `config/a_h7_freeze_v1.json` (`796ec5dd…`), prompt, model/digest, tham số, luật hậu xử lý, cách chia shard, hàm `run`.
- Chỉ `src/nlp/slm_shards.py` đổi, được khai trong `config/a_h7_runtime_patch_v1.json`.
- Trên M1: 89/89 test đạt, `verify_freeze` đạt.
- `compare-dev` chính thức: `outputs/trend/b_m1_run/comparison_official.json`, số trùng bản cũ (NER 148/34/101, RE 11/0/26, 6/25 giống byte).
- B không phải sửa gì.

### Tiến độ shard 1

| Mục | Giá trị |
|---|---|
| Bắt đầu | 30/11 19:12, commit `3d859ae8`, Ollama 0.40.17 |
| Đã xong | 8/875, ok 8, failed 0, retry 0 |
| Giây mỗi bài | 37,7 (8 bài đầu); dev là 54,3 |
| Ước lượng xong | 9–13 giờ, tức khoảng 04:20–08:30 ngày 01/12 |
| Thư mục | `../wt-pr27/outputs/trend/slm_runs/b_m1/` |
| Log | `../wt-pr27/b_m1_shard1.log` |

Trong lúc chạy: cắm sạc, không gập máy, giữ nguyên Wi-Fi, không đóng app, không checkout gì trong `wt-pr27`.

### Resume nếu bị ngắt

Chạy từ thư mục `wt-pr27`, cùng mạng Wi-Fi (hostname phải là `Air-cua-Son.fpt`).

Cửa sổ 1:

```bash
caffeinate -i ollama serve > ollama_serve_shard1.log 2>&1
```

Cửa sổ 2:

```bash
PYTHONPATH=".:quality/checks:handoff/mxh_contract_v2:src/graph" caffeinate -i ../FinalTerm/.venv-a4/bin/python -B -m src.nlp.slm_shards run --scope all --shard-index 1 --shard-count 2 --machine-id b-m1 --backend Metal --output-dir outputs/trend/slm_runs/b_m1 2>&1 | tee -a b_m1_shard1.log
```

### Khi chạy xong

Nén toàn bộ `b_m1/` (bundle.json, machine.json, papers/, cache/, pending/, progress.json) rồi gửi A.

### Tin nhắn gửi A (mới)

> Mình đã kiểm `3d859ae8` trên M1: 89/89 test đạt, freeze đạt, `compare-dev` chạy được và ra đúng số đã gửi. Shard 1 bắt đầu lúc 19:12 ngày 30/11 (doc ghi "đã bắt đầu" trước thời điểm đó). 8 bài đầu đều ok, ước xong sáng 01/12. Xong mình gửi cả thư mục `b_m1`; nếu bạn muốn tự tính lại điểm M1 thì mình gửi kèm `b_m1_dev`.

## Lần kiểm đầu: 25 bài dev trên M1, 30/11/2026

Phần dưới ghi trạng thái trước quyết định trên.

**Kết luận lúc đó: không đạt cổng, chưa chạy shard 1/2.** NER F1 trên M1 là 0,6868, của A là 0,7083, lệch 0,0216 (ngưỡng 0,02).

## Việc cần quyết

- Đề xuất: A chạy cả shard 1 trên CUDA (thêm khoảng 9,3 giờ), toàn bộ 1.750 bài cùng một backend.
- Phương án khác: B vẫn chạy shard 1 trên M1 (khoảng 13,2 giờ), chấp nhận lệch 0,0216 và ghi provenance. Chỉ chạy khi hai bên đồng ý.

## Cổng

| Điều kiện | M1 | A (CUDA) | Kết quả |
|---|---|---|---|
| 25/25 đầu ra hợp lệ | 25/25 | 25/25 | đạt |
| NER F1 lệch không quá 0,02 | 0,6868 | 0,7083 | **không đạt** (0,0216) |
| RE không thêm FP, TP giảm không quá 1 | 11 TP, 0 FP | 12 TP, 0 FP | đạt |

| Chỉ số | M1 TP/FP/FN | A TP/FP/FN | M1 P / R | A P / R |
|---|---|---|---|---|
| NER (249 span) | 148 / 34 / 101 | 153 / 30 / 96 | 0,813 / 0,594 | 0,836 / 0,614 |
| RE (37 khóa) | 11 / 0 / 26 | 12 / 0 / 25 | 1,000 / 0,297 | 1,000 / 0,324 |

- Đầu ra trùng byte với cache của A: 6/25.
- Retry vì vượt ngân sách đầu ra/context: M1 2 bài, A 1 bài.
- NER đổi số đếm ở 6 bài. Riêng 1 bài ICCV 2025 (Autoregressive Visual Generation) mất 4 TP và thêm 2 FP.
- RE mất 1 khóa: `STUDIES_TASK task:video-generation`.
- Chỉ đo một lượt M1, nên chưa biết phần lệch do khác Metal/CUDA hay do dao động giữa hai lượt. Không sửa luật theo kết quả này.

## Tốc độ

| | M1 (Metal) | A (CUDA) |
|---|---|---|
| Giây mỗi bài (gồm retry) | 54,3 | 38,4 |
| Token đầu ra mỗi giây | 16,45 | 18,28 |
| Token đầu ra mỗi bài | 804 | 683 |
| Ước lượng 875 bài | 13,2 giờ | 9,3 giờ |

Ước lượng ngoại suy từ 25 bài dev.

## Kiểm PR trước khi chạy

- Code chỉ gọi Ollama ở localhost (không qua proxy), ghi trong thư mục output, chỉ xóa file tạm do chính nó tạo (`rmtree` trong `src/nlp/validation.py` giới hạn ở thư mục `.a4-verify-*`).
- Khóa khớp: qwen3:4b digest `359d7dd4…fae7` (trùng bản cài trên M1), temperature 0, seed 20261103, think false. `verify_freeze` đạt.
- `data/gold/adjudicated.csv` đúng sha `214071675f…3d3a`.
- Replay từ cache của A cho `predictions.jsonl` trùng byte; tự đếm lại ra NER 153/30/96 (F1 0,7083), RE 12/0/25.
- Test: 87 chạy, 86 đạt trên macOS, 1 lỗi (mục dưới).
- Không đọc abstract hay đầu ra của bài split=test.

## Hai lỗi cần báo A

1. `compare-dev` dừng với `FileNotFoundError` (`src/nlp/slm_shards.py:262`) khi đường retry khác nhau giữa hai máy: code tra cache của A bằng khóa attempt cuối của máy đang so.
2. `test_run_resume_merge_tamper_and_missing` lỗi trên macOS: test mock `subprocess.check_output`, mà `platform.platform()` cũng gọi hàm này. Gọi `platform.platform()` trước thì 9/9 test shard đạt. Lượt chạy thật không bị ảnh hưởng.

## File

- `comparison.json`: `outputs/trend/b_m1_run/comparison.json` (bản gốc ở `../wt-pr27/outputs/trend/slm_runs/b_m1_dev/comparison.json`).
- Vì `compare-dev` lỗi, file này tạo bằng `compare_fallback.py` (cùng thư mục): dùng đúng các hàm đã khóa, chỉ đổi cách tra cache của A. Script chạy lại số của A ra đúng 153/30/96 và 12/0/25.
- Cache và receipt M1: `../wt-pr27/outputs/trend/slm_runs/b_m1_dev/`.
- Log: `../wt-pr27/b_m1_dev.log`.

## Lệnh nếu quyết định vẫn chạy shard 1 trên M1

Chạy từ thư mục `wt-pr27`. Chạy lại đúng lệnh này để resume. Cắm sạc, không gập máy, dùng cùng một mạng Wi-Fi: runner khóa thư mục theo hostname (`Air-cua-Son.fpt`) và phiên bản macOS.

Cửa sổ 1:

```bash
caffeinate -i ollama serve
```

Cửa sổ 2:

```bash
PYTHONPATH=".:quality/checks:handoff/mxh_contract_v2:src/graph" caffeinate -i ../FinalTerm/.venv-a4/bin/python -B -m src.nlp.slm_shards run --scope all --shard-index 1 --shard-count 2 --machine-id b-m1 --backend Metal --output-dir outputs/trend/slm_runs/b_m1
```

## Lệnh nếu A chạy shard 1

Theo code `merge`, hai thư mục cùng một máy vẫn gộp được (chưa chạy thử):

```bash
python -B -m src.nlp.slm_shards run --scope all --shard-index 1 --shard-count 2 --machine-id a-cuda --backend CUDA --output-dir outputs/trend/slm_runs/a_cuda_shard1
```

```bash
python -B -m src.nlp.slm_shards merge --inputs outputs/trend/slm_runs/a_cuda outputs/trend/slm_runs/a_cuda_shard1 --output-dir outputs/trend/slm_runs/merged
```

## Tin nhắn gửi A

> Mình đã kiểm PR #27: số dev của bạn replay khớp (NER F1 0,7083, RE 12/12). Chạy 25 bài dev trên M1: 25/25 hợp lệ, nhưng NER F1 0,6868 (lệch 0,0216, quá ngưỡng 0,02), RE 11/0/26, nên mình chưa chạy shard 1. Bạn chạy luôn shard 1 trên CUDA được không (thêm khoảng 9–10 giờ, dùng `--output-dir` mới)? Thêm hai lỗi: `compare-dev` crash khi hai máy retry khác nhau (`slm_shards.py:262`), và 1 test shard lỗi trên macOS do mock `subprocess.check_output`. Mình gửi kèm `comparison.json`.
