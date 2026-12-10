# CVPR2026 — metadata bổ sung cho B dựng lại mạng

Ngày 10/12/2026; profile `a-cvpr2026-metadata-supplement-1.0.1`. Phần A độc lập với hòa giải NLP của B, theo [kế hoạch rút gọn](PLAN_TOPIC_COVERAGE_AB.md). Đây là metadata ứng viên mới; chưa thay graph/app hiện hành.

## Kết quả trên 350 bài cố định

| Chỉ số | H5 cũ | Bản bổ sung |
|---|---:|---:|
| Bài có ít nhất một tác giả định danh | 178/350 (50,9%) | 319/350 (91,1%) |
| Bài có ít nhất một tổ chức theo tác giả–bài | 153/350 (43,7%) | 285/350 (81,4%) |
| Lượt tác giả–bài đã định danh | 1.016/2.350 (43,2%) | 1.870/2.350 (79,6%) |
| Lượt tác giả–bài có tổ chức | 802/2.350 (34,1%) | 1.482/2.350 (63,1%) |

Bổ sung 854 liên kết định danh tác giả–bài; 680 lượt tác giả–bài có tổ chức. Đây không phải 854 người mới. Chỉ 196/350 bài đã định danh đủ mọi tác giả; số 319 là có ít nhất một tác giả. Còn 31 bài chưa có tác giả định danh, 65 bài chưa có tổ chức.

Nguồn số chuẩn: `data/processed/cvpr2026/h5_metadata_v2_r2/supplement_summary.json`. Snapshot mới `snapshot:v2:dbbb5daa7e1311221309fed6faf309b5edcacb7fc641f02116b55645165923b9`; nguồn H5 cũ `snapshot:v2:43ba5a5e4faebb3d4c21527749fa6a43d2439a4adb98ff16d186c8be9b5ca848`.

## Cách bổ sung và giới hạn

- Tìm lại 155 bài chưa ghép Work, cập nhật Work ứng viên và Work thiếu metadata: 345 request OpenAlex, không có lỗi fetch; 173 Work observations được kiểm, chọn 172 Work theo quy tắc có bằng chứng.
- Chỉ nhận tiêu đề khớp chính xác cùng đầy đủ byline, hoặc có liên kết phiên bản arXiv từ CVF và tác giả khớp duy nhất từng occurrence. 150 Work theo nhánh đầy đủ byline, 22 theo nhánh liên kết phiên bản/byline khác.
- Giữ nguyên 350 Paper ID, title/abstract/text versions, DOI hội nghị, thứ tự và tên byline CVF. Chỉ điền phần thiếu; không ghi đè Author/Institution đã có, không gộp người theo tên.
- Kiểm xung đột cả nguồn cũ và mới, OpenAlex ID, ORCID/ROR và tên profile. Tổ chức lấy từ authorship của Work cụ thể, không lấy affiliation hiện tại của profile để áp cho bài.
- Affiliation của preprint mô tả phiên bản Work đó; không tự coi là affiliation đã được xác minh trên PDF conference. Đây là liên kết tự động có bằng chứng, chưa có số đo precision danh tính qua chấm tay độc lập.
- Chưa thay NLP, chưa dùng kết quả hòa giải B, chưa mở hold-out để chấm/tuning. Graph/H9 chưa được dựng lại, chưa có số reachable/small-world mới. Các review lịch sử trong H5 giữ nguyên.

## Chạy và kiểm lại

Dùng Python 3.12 tại repo; checkpoint và raw đi kèm ZIP metadata. CLI đã chạy thực tế, không gọi mạng khi export/replay:

```powershell
$env:PYTHONPATH='.;quality/checks'
python -m unittest quality.checks.test_cvpr2026_metadata_supplement quality.checks.test_a3_clean quality.checks.test_a5_metadata -q
python -m src.metadata.cvpr2026_supplement --observations .venv-a4/cvpr2026_metadata_v2_work/fetch_checkpoint.json --output-dir data/processed/cvpr2026/h5_metadata_v2_r2 --verify
```

64 test liên quan đạt; Contract v2 kiểm 12 bảng, 31.948 records, 1.169 raw sources, 700 text versions. Replay phải trả `deterministic_replay=true`. Kiểm bổ sung tại `outputs/trend/quality/cvpr2026_metadata_v2/source_verification.json`: giữ liên kết cũ, text/byline và phát lại tên từ raw CVF/Work cho 988 nhóm authorship thay đổi. Kiểm cơ học không chứng minh toàn bộ ngữ nghĩa danh tính.

## B nhận và làm gì

ZIP `outputs/trend/quality/cvpr2026_metadata_v2/cvpr2026_metadata_A_for_B_v2.zip` chứa đủ bảng/raw được manifest tham chiếu, checkpoint fetch, code bổ sung, bảng độ phủ và danh sách còn thiếu. Giải nén vào thư mục mới; khi nhập vào checkout chỉ chép file chưa có, file đã có phải cùng hash, không ghi đè dữ liệu khác. Gói H5 cũ/v4 giữ nguyên. Không dùng bản thử `h5_metadata_v2/` trước review; chỉ dùng `h5_metadata_v2_r2/` trong bàn giao này.

B dùng schema `editions` của `config/b_graph_v5.json` (trường `h5_dir`, không phải `a3_dir` của exporter cũ). Giữ đúng năm kỳ, không sửa config v4; entry CVPR2026 trong **config ứng viên mới** là:

```json
{
  "name": "CVPR2026",
  "venue_id": "venue:CVPR:2026:main",
  "snapshots_dir": "data/processed/cvpr2026/h5_metadata_v2_r2/paper_snapshots",
  "h5_dir": "data/processed/cvpr2026/h5_metadata_v2_r2"
}
```

B dựng H8 rồi tính lại SNA từ đầu. Khi ghép H7, dùng đúng 350 Paper ID/text hash; nếu công cụ yêu cầu rebinding manifest thì A xuất gói H7 ứng viên mới từ cùng cache, không sửa manifest H7 đã khóa. B không cần chờ các affiliation còn thiếu để kiểm mạng ứng viên; báo độ phủ thực tế kèm kết quả.

`paper_coverage.csv` là bảng 350 bài; `remaining_papers.csv` có 65 bài cần rà thêm. Trạng thái bàn giao hiện hành và NLP v5 cùng đầu vào nằm tại [A_V5_DATA_FOR_B.md](../handoff/a/v5/A_V5_DATA_FOR_B.md). Gói metadata ngày 10/12 giữ nguyên như hồ sơ đã kiểm; chưa tự chuyển app sang snapshot mới.
