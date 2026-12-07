MATCH (n {project_id: $project_id})
RETURN 'node' AS kind, labels(n)[0] AS type, count(*) AS count
UNION ALL
MATCH ()-[r {project_id: $project_id}]->()
RETURN 'edge' AS kind, type(r) AS type, count(*) AS count;
