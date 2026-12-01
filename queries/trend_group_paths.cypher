MATCH path = (a:Author {project_id: $project_id})-[:AUTHORED]->(p:Paper)-[:STUDIES_TASK|USES_METHOD|EVALUATED_ON]->(t {project_id: $project_id, id: $topic_id})
WHERE a.id IN $author_ids AND p.id IN $paper_ids
RETURN path
