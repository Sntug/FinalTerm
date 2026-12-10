# B → A: H8 Graph, H9 SNA, H12 Embed v5 & tổng hợp hold-out 50 bài

Trạng thái: **B đã xong Đợt 4 (H8 + H9) và H12.** `config/active_release.json` vẫn giữ `"default": "v4"` (bảo toàn rollback v4). Chưa chạy RAG 20 câu / app smoke v5 vì `outputs/trend/v5/metrics/` (H10a/H10b của A) chưa có.

## 1. Đồng bộ phiên bản (`snapshot_id` & `content_sha256`)
- H7 NLP v5 (`data/processed/mxh_cv_trend_v5/nlp/snapshot_manifest.json`): `snapshot:v2:23eb490f73369c2352419732fa8e4c8c66a4dbfd831beb04583533d235e84c32` (1.750 bài, 1.319 có nhãn / 431 chưa có nhãn, 2.374 cạnh, 205 nút).
- H5 CVPR2026 (`data/processed/cvpr2026/h5_metadata_v2_r2/snapshot_manifest.json`): `snapshot:v2:dbbb5daa7e1311221309fed6faf309b5edcacb7fc641f02116b55645165923b9` (319/350 có tác giả định danh, 285/350 có tổ chức).
- **H8 Graph v5 (`data/processed/mxh_cv_trend_v5/graph/`):**
  - `snapshot_id`: `snapshot:v2:6aa9a4162c6383b26326c0def321e069899e18ead35effb174022dc3606ba26e`
  - `content_sha256`: `3f2602113642749838a3446ecda90f81c3ef32d321cc776fcd5c0d35cdc5eef5`
  - Kiểm tra: `status="ĐÃ KHÓA"`, `contract=true` (248.273 bản ghi, 12 bảng), `double_load=true`, `recount=true` (Neo4j khớp manifest: 10.014 nút, 45.818 cạnh, tổng trọng số 46.800).
- **H9 SNA v5 (`outputs/trend/v5/sna/summary.json`):** khớp `snapshot_id` + `content_sha256` của H8; tính lại từ đầu (`reuse_allowed=false`, `seed=42`, `reference_networks=5`).
- **H12 Embed v5 (`outputs/trend/v5/embed/{similar_topics.csv,topic_umap.csv}`):** dựng trực tiếp từ `data/processed/mxh_cv_trend_v5/graph` (9.256 nút, 10.811 cạnh, 205 chủ đề; 0 chủ đề không có cạnh).

## 2. So sánh v4 → v5 (đo thực tế)

| Chỉ số | v4 | v5 |
|---|---:|---:|
| Bài có nhãn / chưa có nhãn (1.750) | 1.106 / 644 | **1.319 / 431** |
| Cạnh chủ đề H7 | — | 2.374 (932 Task, 1.192 Method, 250 Dataset) |
| CVPR2026 tác giả định danh / tổ chức (/350) | 178 / 153 | **319 / 285** |
| Tác giả / Thành phần mạng đồng tác giả | 6.555 / 751 | **7.301 / 817** |
| Cạnh đồng tác giả / Tổ chức | 18.798 / 660 | **21.965 / 703** |
| LCC | 1.959 (29,89%) | **2.115 (28,97%)** |
| Cặp liên thông | 1.940.829 / 21.480.735 (9,04%) | **2.265.866 / 26.648.650 (8,50%)** |
| `L_lcc` / `L_rand` / `L/L_rand` | 8,423 / 3,815 / 2,21 | **8,249 / 3,818 / 2,161** |
| `C_lcc` / `C_rand` / `sigma` | ~0,913 / ~0,0066 / 61,02 | **0,8994 / 0,00656 / 63,44** |
| Kết luận small-world | Chưa đủ bằng chứng | **Chưa đủ bằng chứng** (LCC: L/L_rand=2,16 > 1,5; toàn mạng: 8,5% < 50%) |

## 3. Tổng hợp hold-out 50 bài (ứng viên `fb00a3f1`)
Chấm riêng từng phần (single annotator, chưa đọc chéo, `official_gold=false`, chưa đo recall trên 20 ICCV):

| Phần | Số bài | Đúng / Tổng dự đoán | Precision bảo thủ | Ghi chú |
|---|---:|---:|---:|---|
| A — CVPR hold-out | 30 | 21 / 23 | 91,3% | theo `data_delivery_verification.json` |
| B — ICCV hold-out | 20 | 19 / 23 | 82,6% | 3 sai, 1 chưa rõ (86,4% bỏ chưa rõ) |
| **Gộp 50 hold-out** | **50** | **40 / 46** | **87,0%** | **88,9% (40/45)** nếu bỏ 1 ca chưa rõ |

Giới hạn: 87,0% bảo thủ (88,9% bỏ uncertain) nằm dưới ngưỡng 90% (sát ngưỡng demo/candidate 88% khi bỏ uncertain); không sửa luật theo hold-out.

## 4. Lệnh đã chạy & test
- `python -m src.graph.snapshot lock --config config/b_graph_v5.json` → `ĐÃ KHÓA`.
- `python -m src.analysis.sna --config config/b_sna_v5.json` → pass.
- `python -m src.embed.embed --config config/b_embed_v5.json` → pass.
- `python -m unittest src.graph.test_v5_readiness src.graph.test_snapshot src.embed.test_paper_text src.embed.test_embed src.rag.test_rag app.lib.test_lib -q` → **73 tests, OK (1 skipped trong sandbox vì Neo4j socket; kiểm Neo4j thật đã chạy ở lệnh `lock`).**

## 5. Còn lại Đợt 5
1. **A:** chạy H10a/H10b trên `data/processed/mxh_cv_trend_v5/graph` để tạo `outputs/trend/v5/metrics/` (và H11a nếu dùng).
2. **B:** sau khi có `outputs/trend/v5/metrics/`, chạy `src.rag.eval` (20 câu) + kiểm tay câu sai/thiếu nguồn + smoke app v5, rồi mới chốt giữ v4 mặc định hay bật profile v5 (vẫn giữ rollback v4).
