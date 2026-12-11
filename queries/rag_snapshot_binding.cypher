// Every scoped node must carry the selected snapshot; includes non-Paper nodes and null tags.
MATCH (n {project_id: $project_id})
RETURN count(n) AS total,
       count(CASE WHEN n.snapshot_id = $snapshot_id THEN 1 END) AS matching
