CALL () {
  MATCH (p:Paper {project_id: $project_id})
  WHERE p.conference + toString(p.conference_year) = $venue_edition
  RETURN collect(p.id) AS edition_papers
}
UNWIND $ids AS id
MATCH (a:Author|Institution {project_id: $project_id, id: id})
OPTIONAL MATCH (a)-[r:COAUTHORED_WITH|COLLABORATED_WITH]->(b)
WHERE b.id IN $ids AND ($venue_edition IS NULL OR any(x IN r.paper_ids WHERE x IN edition_papers))
RETURN a, r, b
