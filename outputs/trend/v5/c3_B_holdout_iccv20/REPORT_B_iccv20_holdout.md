# B — ICCV hold-out 20 (candidate `fb00a3f1`)

Single annotator (B). `official_gold=false`. CVPR hold-out not opened. No rule/dictionary change after viewing.

| | v4 | v5 |
|---|---:|---:|
| Papers with ≥1 relation (/20) | 10 | 13 |
| Papers with Task (/20) | 5 | 8 |
| Relations | 17 | 23 |

| Precision of v5 predictions | correct | wrong | uncertain | total | conservative |
|---|---:|---:|---:|---:|---:|
| Overall | 19 | 3 | 1 | 23 | **82,6%** (86,4% bỏ uncertain) |
| STUDIES_TASK | 6 | 1 | 1 | 8 | 75,0% |
| USES_METHOD | 7 | 2 | 0 | 9 | 77,8% |
| EVALUATED_ON | 6 | 0 | 0 | 6 | 100% |

**Chưa đạt 88%** (ngưỡng demo/candidate của PLAN §5), chưa nói gì tới 90%. n = 23, nên một lỗi đổi ~4 điểm.

## Ca sai / chưa rõ
- ParCNetV2 `method:transformer`, `method:vision-transformer` — **wrong**: chỉ là so sánh/nguồn cảm hứng; mô hình là CNN. (v4 cũng sai `transformer`.)
- Free4D `task:video-generation` — **wrong**: image-to-video là bước trung gian; task là 4D scene generation. Cùng kiểu FP với P3 dev (`image-generation` ở Action Detection).
- Amara `task:image-generation` — **uncertain**: T2I là bối cảnh phân tích concept erasure.

## Mẫu lỗi chung (gợi ý cho A, không dùng để sửa rồi gọi là độc lập)
1. Method/task xuất hiện trong mệnh đề so sánh hoặc "bridging/inspired by" bị nhận là dùng.
2. Task là bước trung gian (diffusion/video/image generation) bị nhận là task chính.

Nếu A sửa luật dựa trên các ca này, 20 bài ICCV này thành mẫu phát triển, không còn là hold-out độc lập.

## Giới hạn
Một người chấm; chưa kiểm chéo; chỉ precision của quan hệ đã dự đoán, không đo recall; 20 bài ICCV, không suy ra toàn corpus.
