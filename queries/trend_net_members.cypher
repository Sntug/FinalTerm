MATCH (a:Author)-[:AUTHORED]->(p:Paper {project_id: $project_id})
WHERE p.conference + toString(p.conference_year) = $venue_edition
OPTIONAL MATCH (a)-[r:AFFILIATED_WITH]->(i:Institution)
WHERE p.id IN r.paper_ids
UNWIND [a.id, i.id] AS id
RETURN id, count(DISTINCT p) AS n_edition_papers
