MATCH (p:Paper {project_id: $project_id, snapshot_id: $snapshot_id})-[r:STUDIES_TASK|USES_METHOD|EVALUATED_ON]->(t {project_id: $project_id, snapshot_id: $snapshot_id, id: $topic_id})
WHERE r.project_id = $project_id AND p.validation_status = 'accepted' AND p.scope = 'core' AND t.validation_status = 'accepted'
  AND p.conference + toString(p.conference_year) = $venue_edition
  AND ((t:Task AND type(r) = 'STUDIES_TASK') OR (t:Method AND type(r) = 'USES_METHOD') OR (t:Dataset AND type(r) = 'EVALUATED_ON'))
OPTIONAL MATCH (a:Author {project_id: $project_id, snapshot_id: $snapshot_id})-[au:AUTHORED]->(p)
WHERE a.validation_status = 'accepted' AND au.project_id = $project_id AND p.id IN coalesce(au.paper_ids, [])
  AND ($author_ids IS NULL OR a.id IN $author_ids)
WITH p, r, t, a
ORDER BY p.id, a.id
WITH p, r, t, collect(a {.id, .name}) AS authors
RETURN p.id AS paper_id, p.name AS title, p.cvf_url AS cvf_url, type(r) AS relation,
       t.id AS topic_id, t.name AS topic_name, labels(t)[0] AS topic_type, authors
ORDER BY paper_id
