MATCH (p:Paper {project_id: $project_id})
RETURN collect(DISTINCT p.snapshot_id) AS ids
