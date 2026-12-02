MATCH (p:Paper {project_id: $project_id})-[r:STUDIES_TASK|USES_METHOD|EVALUATED_ON]->(t {project_id: $project_id, id: $topic_id})
WHERE p.conference + toString(p.conference_year) = $venue_edition
OPTIONAL MATCH (a:Author)-[:AUTHORED]->(p)
WHERE $author_ids IS NULL OR a.id IN $author_ids
WITH p, r, t, a
ORDER BY p.id, a.id
WITH p, r, t, collect(a {.id, .name}) AS authors
RETURN p.id AS paper_id, p.name AS title, p.cvf_url AS cvf_url, type(r) AS relation,
       t.id AS topic_id, t.name AS topic_name, labels(t)[0] AS topic_type, authors
ORDER BY paper_id
