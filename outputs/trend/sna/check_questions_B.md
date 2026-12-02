Snapshot: snapshot:v2:7a1832626cf66eae52dfeeefc71efa108317366a6f46fe6bd2fb487b6803926f (đường dẫn data/processed/mxh_cv_trend/graph) · content_sha256 `95073a7c…761af6` · ngày 02/12/2026
Bảng SNA đối chiếu: `outputs/trend/sna/*.csv` và `summary.json` (H9 chạy lại trên snapshot H8); Neo4j H8 khóa, chỉ đọc.
Chạy Cypher trong Neo4j Browser hoặc `cypher-shell -a bolt://127.0.0.1:17687`; mọi truy vấn cần tham số `$project_id = "mxh_cv_trend"` (trong Browser: `:param project_id => 'mxh_cv_trend'`). Có thêm dữ liệu của project khác (`mxh_cv_700`) nên không được bỏ điều kiện `project_id`.

Cách dùng: mở app, đặt đúng các lựa chọn ở dòng "Vị trí", đọc số trên giao diện rồi ghi vào ô "Giao diện". Cột "Cypher" là đáp án độc lập đếm từ đồ thị; cột "SNA" là số trong bảng CSV/summary.json. Kết quả rà soát: 10/10 câu Cypher "khớp" với bảng SNA, không có "lệch". Giao diện đã kiểm 8/10 câu ngày 02/12 (câu 2 và 5 chưa xem trên giao diện).

Lấy danh sách `$author_ids` của một cộng đồng (ví dụ L003) từ `outputs/trend/sna/communities.csv`:

```text
awk -F, '$2=="L003"{print $1}' outputs/trend/sna/communities.csv
```

---

## Câu 1. Tác giả có PageRank cao nhất

- Trang: 3 (Mạng lưới). Vị trí: thanh bên Mạng = "Tác giả", Kỳ = "Tất cả", k-core tối thiểu = 0, Cộng đồng = "Tất cả"; mục "PageRank tác giả", dòng Hạng 1.
- Câu hỏi: Tác giả hạng 1 là ai, bậc, bậc có trọng số và số bài là bao nhiêu?
- Cypher (tham số: `$project_id`, `$author_id = "author:openalex:A5010087030"`):

```cypher
MATCH (a:Author {project_id: $project_id, id: $author_id})
OPTIONAL MATCH (a)-[r:COAUTHORED_WITH]-(b:Author {project_id: $project_id})
WITH a, count(DISTINCT b) AS degree, sum(r.weight) AS strength
OPTIONAL MATCH (a)-[:AUTHORED]->(p:Paper {project_id: $project_id})
RETURN a.name AS name, degree, strength, count(DISTINCT p) AS n_papers
```

- Đáp án Cypher: Dahua Lin · bậc 56 · bậc có trọng số 60 · 10 bài.
- SNA (`pagerank_author.csv`, rank 1): Dahua Lin · degree 56 · strength 60 · n_papers 10 · PageRank 0.0009771 → khớp.
- Giao diện: khớp (kiểm 02/12): Dahua Lin, hạng 1, bậc 56, bậc có trọng số 60, 10 bài, k-core 12, L019.

## Câu 2. Tổ chức có PageRank cao nhất

- Trang: 3. Vị trí: Mạng = "Tổ chức", Kỳ = "Tất cả"; mục "PageRank tổ chức", dòng Hạng 1.
- Câu hỏi: Tổ chức hạng 1, số tổ chức hợp tác trực tiếp (bậc), tổng trọng số cạnh và số bài?
- Cypher (tham số: `$project_id`, `$institution_id = "institution:openalex:I76130692"`):

```cypher
MATCH (i:Institution {project_id: $project_id, id: $institution_id})
OPTIONAL MATCH (i)-[r:COLLABORATED_WITH]-(j:Institution {project_id: $project_id})
WITH i, count(DISTINCT j) AS degree, sum(r.weight) AS strength
OPTIONAL MATCH (:Author {project_id: $project_id})-[f:AFFILIATED_WITH]->(i)
UNWIND coalesce(f.paper_ids, []) AS paper_id
RETURN i.name AS name, degree, strength, count(DISTINCT paper_id) AS n_papers
```

- Đáp án Cypher: Zhejiang University · bậc 93 · bậc có trọng số 147 · 75 bài.
- SNA (`pagerank_institution.csv`, rank 1): Zhejiang University (CN) · degree 93 · strength 147 · n_papers 75 · PageRank 0.0201602 → khớp.
- Giao diện:

## Câu 3. Lọc theo kỳ: hạng đầu của CVPR2024 và số bài trong kỳ

- Trang: 3. Vị trí: Mạng = "Tác giả", Kỳ = "CVPR2024", Số node hạng đầu = 20; cột "Số bài trong kỳ" của bảng "PageRank tác giả" (thứ hạng giữ nguyên theo toàn snapshot, chỉ lọc node). Làm thêm: Mạng = "Tổ chức", Kỳ = "CVPR2024".
- Câu hỏi: Trong 10 tác giả hạng đầu toàn snapshot, ai có mặt ở CVPR2024 và mỗi người có bao nhiêu bài trong kỳ? Tổ chức hạng 1 có bao nhiêu bài trong kỳ?
- Cypher (tham số: `$project_id`, `$edition = "CVPR2024"`, `$author_ids` = 10 `author_id` đầu của `pagerank_author.csv` theo cột rank, `$institution_id = "institution:openalex:I76130692"`):

```cypher
UNWIND $author_ids AS id
MATCH (a:Author {project_id: $project_id, id: id})
OPTIONAL MATCH (a)-[:AUTHORED]->(p:Paper {project_id: $project_id})
WHERE p.conference + toString(p.conference_year) = $edition
RETURN a.name AS name, count(DISTINCT p) AS n_edition_papers
```

```cypher
MATCH (i:Institution {project_id: $project_id, id: $institution_id})
OPTIONAL MATCH (:Author {project_id: $project_id})-[f:AFFILIATED_WITH]->(i)
UNWIND coalesce(f.paper_ids, []) AS paper_id
MATCH (p:Paper {project_id: $project_id, id: paper_id})
WHERE p.conference + toString(p.conference_year) = $edition
RETURN i.name AS name, count(DISTINCT p) AS n_edition_papers
```

- Đáp án Cypher (hạng PageRank: bài trong CVPR2024): 1 Dahua Lin: 6 · 2 Luc Van Gool: 5 · 3 Chen Change Loy: 3 · 4 Jiangning Zhang: 1 · 5 Hengshuang Zhao: 2 · 6 Zheng-Jun Zha: 0 (không xuất hiện trong bảng khi lọc CVPR2024) · 7 Ziwei Liu: 3 · 8 Ying Shan: 2 · 9 Heng Tao Shen: 2 · 10 Marc Pollefeys: 4. Tổ chức hạng 1 Zhejiang University: 10 bài trong CVPR2024.
- SNA: CSV không có số bài theo kỳ (chỉ có `n_papers` mọi kỳ); thứ tự hạng 1 đến 10 đúng như `pagerank_author.csv` → khớp (phần thứ hạng).
- Giao diện: khớp (kiểm 02/12): Kỳ=CVPR2024, cột "Số bài trong kỳ" 6, 5, 3, 1, 2, 3, 2, 2, 4; không có Zheng-Jun Zha.

## Câu 4. Kích thước main core

- Trang: 3. Vị trí: mục "Cộng đồng và main core", ô "Tác giả main core", "k_max" và bảng "Main core" bên phải.
- Câu hỏi: Main core có bao nhiêu tác giả? Có phải mỗi người đều nối với đủ 20 người còn lại trong nhóm?
- Cypher (tham số: `$project_id`, `$author_ids` = 21 id trong `summary.json` → `kcore.main_core_authors`, cũng là các dòng `in_main_core = 1` của `kcore.csv`):

```cypher
UNWIND $author_ids AS id
MATCH (a:Author {project_id: $project_id, id: id})-[:COAUTHORED_WITH]-(b:Author {project_id: $project_id})
WHERE b.id IN $author_ids
WITH id, count(DISTINCT b) AS inside
RETURN count(*) AS authors, min(inside) AS min_inside, max(inside) AS max_inside, sum(inside) / 2 AS pairs
```

- Đáp án Cypher: 21 tác giả, mỗi người có đúng 20 người đồng tác giả trong nhóm, 210 cặp (đồ thị đầy đủ K21, nên k-core tối thiểu là 20).
- SNA: `main_core_size` = 21, `k_max` = 20 (`summary.json`, `kcore.csv`) → khớp.
- Giao diện: khớp (kiểm 02/12): k_max 20, tác giả main core 21.

## Câu 5. Số thành viên của một cộng đồng và tác giả hạng đầu trong cộng đồng

- Trang: 3. Vị trí: Mạng = "Tác giả", Kỳ = "Tất cả"; mở ô "Cộng đồng" và đọc nhãn "L002 · N tác giả · hạt nhân"; chọn L002 rồi xem dòng đầu của bảng "PageRank tác giả".
- Câu hỏi: Cộng đồng L002 có bao nhiêu tác giả, hạt nhân là ai, tác giả hạng PageRank cao nhất trong cộng đồng có bậc, bậc có trọng số, số bài bao nhiêu?
- Cypher (tham số: `$project_id`, `$author_ids` = các `author_id` có `community_id = L002` trong `communities.csv`, `$top_author_id = "author:openalex:A5005626854"`):

```cypher
UNWIND $author_ids AS id
MATCH (a:Author {project_id: $project_id, id: id})
OPTIONAL MATCH (a)-[:COAUTHORED_WITH]-(b:Author {project_id: $project_id})
WHERE b.id IN $author_ids
WITH a, count(DISTINCT b) AS inside
RETURN count(a) AS members, sum(CASE WHEN inside > 0 THEN 1 ELSE 0 END) AS members_with_inside_coauthor, sum(inside) / 2 AS internal_pairs
```

```cypher
MATCH (a:Author {project_id: $project_id, id: $top_author_id})
OPTIONAL MATCH (a)-[r:COAUTHORED_WITH]-(b:Author {project_id: $project_id})
WITH a, count(DISTINCT b) AS degree, sum(r.weight) AS strength
OPTIONAL MATCH (a)-[:AUTHORED]->(p:Paper {project_id: $project_id})
RETURN a.name AS name, degree, strength, count(DISTINCT p) AS n_papers
```

- Đáp án Cypher: 95 thành viên đều có trong đồ thị, 95/95 có đồng tác giả trong cộng đồng, 484 cặp nội bộ; Chen Change Loy (hạng chung 3) · bậc 54 · bậc có trọng số 61 · 9 bài.
- SNA: 95 dòng `L002` trong `communities.csv`; hạt nhân (`is_community_core = 1`) Chen Change Loy; `pagerank_author.csv`: degree 54, strength 61, n_papers 9 → khớp.
- Giao diện:

## Câu 6. Số liệu "Thế giới nhỏ": số tác giả, số cạnh, tác giả đứng riêng

- Trang: 3. Vị trí: mục "Thế giới nhỏ", dòng chữ "… tác giả, … cạnh, … thành phần liên thông. LCC: …".
- Câu hỏi: Mạng đồng tác giả có bao nhiêu tác giả, bao nhiêu cạnh (cặp đồng tác giả), bao nhiêu tác giả không có đồng tác giả nào?
- Cypher (tham số: `$project_id`):

```cypher
MATCH (a:Author {project_id: $project_id})
WITH count(a) AS nodes
CALL () {
  MATCH (x:Author {project_id: $project_id})-[:COAUTHORED_WITH]->(y:Author {project_id: $project_id})
  RETURN count(*) AS edges
}
CALL () {
  MATCH (z:Author {project_id: $project_id})
  WHERE NOT (z)-[:COAUTHORED_WITH]-()
  RETURN count(z) AS isolated
}
RETURN nodes, edges, isolated
```

- Đáp án Cypher: 6555 tác giả · 18798 cạnh · 17 tác giả đứng riêng. Trong `communities.csv` mỗi người là một nhóm riêng S001–S017 (theo thứ tự id).
- SNA (`summary.json` → `coauthor`): nodes 6555 · edges 18798 · isolated_authors 17 → khớp. Số trên giao diện còn có: 751 thành phần liên thông, LCC 1959 tác giả (29.9%), 7392 cạnh, đường kính 21, khoảng cách trung bình LCC 8.42, hệ số gom cụm LCC 0.8994. Cypher không tính được các số này; đã tính lại bằng Python từ chính các cạnh trong Neo4j (networkx, không đọc CSV): 751 thành phần, LCC 1959 tác giả và 7392 cạnh, L = 8.422875, đường kính 21, hệ số gom cụm 0.899435 (toàn mạng 0.912912) → khớp.
- Giao diện: khớp (kiểm 02/12): 6555 tác giả, 18798 cạnh, 751 thành phần; LCC 1959 (29.9%), 7392 cạnh, đường kính 21; L_LCC 8.42.

## Câu 7. Độ phủ theo kỳ

- Trang: 3. Vị trí: mục "Độ phủ và giới hạn", bảng 5 kỳ (cột "Số bài", "Có tác giả định danh", "Có tổ chức").
- Câu hỏi: Mỗi kỳ có bao nhiêu bài, bao nhiêu bài có tác giả định danh, bao nhiêu bài có tổ chức?
- Cypher (tham số: `$project_id`):

```cypher
MATCH (p:Paper {project_id: $project_id})
WITH p.conference + toString(p.conference_year) AS edition, p
RETURN edition, count(p) AS papers,
  sum(CASE WHEN EXISTS { (:Author {project_id: $project_id})-[:AUTHORED]->(p) } THEN 1 ELSE 0 END) AS with_resolved_author,
  sum(CASE WHEN EXISTS { (:Author {project_id: $project_id})-[r:AFFILIATED_WITH]->(:Institution {project_id: $project_id}) WHERE p.id IN r.paper_ids } THEN 1 ELSE 0 END) AS with_affiliation
ORDER BY edition
```

- Đáp án Cypher và SNA (`summary.json` → `coverage`) → khớp ở cả 5 kỳ:

| Kỳ | Số bài | Có tác giả định danh | Có tổ chức |
|---|---|---|---|
| ICCV2023 | 350 | 332 (94.9%) | 327 (93.4%) |
| CVPR2024 | 350 | 327 (93.4%) | 322 (92.0%) |
| CVPR2025 | 350 | 335 (95.7%) | 329 (94.0%) |
| ICCV2025 | 350 | 331 (94.6%) | 327 (93.4%) |
| CVPR2026 | 350 | 178 (50.9%) | 153 (43.7%) |

- Giao diện: khớp (kiểm 02/12): ICCV2023 332/327, CVPR2024 327/322, CVPR2025 335/329, ICCV2025 331/327, CVPR2026 178/153, mỗi kỳ 350 bài.

## Câu 8. Nhóm hạng 1 của một kỳ: số bài, tác giả hoạt động, hạt nhân

- Trang: 2b (Nhóm). Vị trí: Kỳ = "CVPR2024"; ô "Cộng đồng" chọn mục đầu "L003 · hạng 1 · 12 bài · Luc Van Gool"; bốn ô số liệu "Hạng trong kỳ", "Bài trong kỳ", "Tác giả hoạt động trong kỳ", "Thành viên" và dòng chú thích "Hạt nhân".
- Câu hỏi: Nhóm hạng 1 của CVPR2024 có bao nhiêu bài, bao nhiêu tác giả hoạt động, bao nhiêu thành viên, hạt nhân là ai, và nhóm hạng 2?
- Cypher (tham số: `$project_id`, `$edition = "CVPR2024"`, `$groups` = danh sách `{id, author_ids}` cho L003 và L002 lấy từ `communities.csv`, `$core_author_id = "author:openalex:A5001254143"`):

```cypher
UNWIND $groups AS g
UNWIND g.author_ids AS author_id
MATCH (a:Author {project_id: $project_id, id: author_id})-[:AUTHORED]->(p:Paper {project_id: $project_id})
WHERE p.conference + toString(p.conference_year) = $edition
RETURN g.id AS community_id, size(g.author_ids) AS members, count(DISTINCT p) AS n_papers, count(DISTINCT a) AS n_active_authors
ORDER BY n_papers DESC, n_active_authors DESC, community_id
```

```cypher
MATCH (a:Author {project_id: $project_id, id: $core_author_id})
RETURN a.name AS core_name
```

- Đáp án Cypher: L003 · 86 thành viên · 12 bài · 48 tác giả hoạt động · hạt nhân Luc Van Gool; L002 · 95 thành viên · 10 bài · 46 tác giả hoạt động (hạng 2). Giao diện hiển thị "Hạng trong kỳ" = 1/237 (237 nhóm, gồm 1 nhóm tác giả đơn lẻ S013).
- SNA (`group_ranking.csv`, CVPR2024, L003): n_papers 12 · n_active_authors 48 · core Luc Van Gool; L002: 10 bài, 46 tác giả; `kcore.csv` hạt nhân L003 = Luc Van Gool → khớp. Đã chạy thêm cùng cách đếm cho cả 1112 dòng của `group_ranking.csv` (5 kỳ): 0 dòng lệch.
- Giao diện: khớp (kiểm 02/12): hạng 1/237, 12 bài, 48 tác giả hoạt động, 86 thành viên, hạt nhân Luc Van Gool.

## Câu 9. Q1b: tổng số bài của nhóm và chủ đề đứng đầu (xem được an toàn)

- Trang: 2b. Vị trí: Kỳ = "CVPR2024", Cộng đồng = "L003 · hạng 1 · 12 bài · Luc Van Gool", thanh trượt "Số chủ đề mỗi loại" = 8 (mặc định); dòng chú thích "Nhóm có … bài (… bài đủ văn bản) trên … bài của CVPR2024" và bảng chủ đề. Nếu mở mục "Xem bằng chứng cho chủ đề", chỉ chọn "Bài toán: Image Restoration" (xem mục "Tổ hợp an toàn" ở cuối).
- Câu hỏi: Nhóm có bao nhiêu bài, bao nhiêu bài đủ văn bản, trên tổng số bao nhiêu bài của kỳ? Chủ đề nào có nhiều bài nhất và bao nhiêu bài?
- Cypher (tham số: `$project_id`, `$edition = "CVPR2024"`, `$author_ids` = 86 tác giả L003 từ `communities.csv`):

```cypher
MATCH (a:Author {project_id: $project_id})-[:AUTHORED]->(p:Paper {project_id: $project_id})
WHERE a.id IN $author_ids AND p.conference + toString(p.conference_year) = $edition
WITH DISTINCT p
WITH collect(p) AS papers
WITH size(papers) AS n_group_papers, [p IN papers WHERE trim(coalesce(p.abstract, '')) <> ''] AS text_papers
UNWIND text_papers AS p
MATCH (p)-[:STUDIES_TASK|USES_METHOD|EVALUATED_ON]->(t)
RETURN labels(t)[0] AS kind, t.id AS topic_id, t.name AS topic_name, count(DISTINCT p) AS n_topic_papers, n_group_papers, size(text_papers) AS n_group_text_papers
ORDER BY n_topic_papers DESC, kind, topic_id
```

```cypher
MATCH (p:Paper {project_id: $project_id})
WHERE p.conference + toString(p.conference_year) = $edition
RETURN count(p) AS n_total_papers
```

- Đáp án Cypher: `n_group_papers` = 12, `n_group_text_papers` = 12, `n_total_papers` = 350. Chủ đề đứng đầu: Task Image Restoration (`task:image-restoration`) 2/12 bài (16.7%). Các chủ đề còn lại đều 1/12: Method 3D Gaussian Splatting, Diffusion Model, Neural Radiance Field; Task 3D Generation, Depth Estimation, Image Editing; không có Dataset (bảng giao diện hiện 7 dòng: 4 Bài toán, 3 Phương pháp).
- SNA/Q1b: `group_ranking.csv` cho 12 bài của L003 ở CVPR2024, khớp `n_group_papers`; chạy `queries/trend_q1b.cypher` với cùng tham số cho đúng các số trên → khớp.
- Giao diện: khớp (kiểm 02/12): 12 bài (12 đủ văn bản) trên 350; 7 dòng, Image Restoration 2/12 (16.7%), các chủ đề khác 1/12 (8.3%).

## Câu 10. Trang 4 (Hỏi đáp): "Nhóm L003 đang nghiên cứu gì ở CVPR 2024?"

- Trang: 4 (Hỏi đáp). Vị trí: gõ đúng câu "Nhóm L003 đang nghiên cứu gì ở CVPR 2024?" vào ô chat (có thể tắt "Diễn giải bằng SLM" ở thanh bên để câu trả lời là bản dữ liệu thuần); ý định hiển thị "Nhóm làm gì". Số chủ đề mỗi loại tối đa 3 (`top_k` = 3 trong `config/b_rag.json`).
- Câu hỏi: Câu trả lời nêu nhóm L003 có bao nhiêu bài ở CVPR2024, hạt nhân là ai và các chủ đề kèm số bài là gì?
- Cypher: dùng đúng truy vấn của Câu 9 (cùng tham số, `$author_ids` = L003) và lấy tối đa 3 chủ đề mỗi loại theo thứ tự `n_topic_papers` giảm dần, rồi `topic_id` tăng dần. Kiểm tra thêm cho trường hợp không nêu kỳ:

```cypher
MATCH (a:Author {project_id: $project_id})-[:AUTHORED]->(p:Paper {project_id: $project_id})
WHERE a.id IN $author_ids
RETURN count(DISTINCT p) AS n_group_papers_all_editions
```

- Đáp án Cypher: Nhóm L003 (hạt nhân Luc Van Gool) ở CVPR2024: 12 bài. Method: 3D Gaussian Splatting 1/12, Diffusion Model 1/12, Neural Radiance Field 1/12. Task: Image Restoration 2/12, 3D Generation 1/12, Depth Estimation 1/12 (Image Editing bị cắt vì đã đủ 3 Task). Không có Dataset. Không nêu kỳ (hỏi "Nhóm L003 đang nghiên cứu gì?"): 30 bài ở mọi kỳ, và các chủ đề cũng tính trên 30.
- SNA/RAG: bộ máy trả lời (`src/rag/engine.py`, không SLM) cho kết quả y hệt: "12 bài", cùng 6 chủ đề và cùng các tỷ lệ, không báo "Đối soát lệch" → khớp. Các bài được trích của câu này không có bài test.
- Giao diện: khớp (kiểm 02/12, Ollama không chạy nên không có phần diễn giải): 12 bài, 3 Method và 3 Task như đáp án, mỗi dòng đúng tỷ lệ.

---

## Tổ hợp (kỳ, cộng đồng, chủ đề) trên trang 2b: an toàn và không an toàn khi mở bảng bằng chứng

Bảng bằng chứng của mục "Xem bằng chứng cho chủ đề" chỉ liệt kê các bài nguồn của đúng chủ đề đã chọn; vì vậy "an toàn" nghĩa là các bài nguồn của chủ đề đó không chứa bài test nào.

Chỉ mở bảng bằng chứng ở các tổ hợp sau (đã kiểm: không có bài test trong nguồn): kỳ CVPR2024, cộng đồng L003, chủ đề `task:image-restoration` (2 bài, dùng cho Câu 9); kỳ CVPR2026, cộng đồng L005; kỳ ICCV2025, cộng đồng L003.

Các tổ hợp khác có thể chứa bài thuộc tập test; không ghi chi tiết ở đây để giữ việc gán nhãn tập test (R4) độc lập. Nếu cần mở, chỉ chấm theo metadata của đồ thị.

Lưu ý: mục "Nhóm nào đang làm chủ đề?" của trang 2b chỉ hiện thông báo thiếu `outputs/trend/metrics/topic_leaders.csv`, nên không có câu hỏi nào dựa vào mục đó.
