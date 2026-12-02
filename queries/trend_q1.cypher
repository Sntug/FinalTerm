// H11 Q1. Required: project_id, snapshot_id, topic_id, venue_edition (nullable), limit.
// Read-only. Coverage is computed before LIMIT; an empty ranking retains one summary row.
OPTIONAL MATCH (t {project_id: $project_id, snapshot_id: $snapshot_id, id: $topic_id})
WHERE t.validation_status = 'accepted' AND (t:Task OR t:Method OR t:Dataset)
CALL (t) {
  MATCH (p:Paper {project_id: $project_id, snapshot_id: $snapshot_id})-[r:STUDIES_TASK|USES_METHOD|EVALUATED_ON]->(t)
  WHERE r.project_id = $project_id AND p.validation_status = 'accepted' AND p.scope = 'core'
    AND trim(coalesce(p.name, '')) <> '' AND trim(coalesce(p.abstract, '')) <> ''
    AND ($venue_edition IS NULL OR p.conference + toString(p.conference_year) = $venue_edition)
    AND ((t:Task AND type(r) = 'STUDIES_TASK') OR (t:Method AND type(r) = 'USES_METHOD') OR (t:Dataset AND type(r) = 'EVALUATED_ON'))
  WITH p, r ORDER BY p.id, r.edge_id
  WITH p, collect(DISTINCT {edge_id: r.edge_id, type: type(r), evidence_ids: r.evidence_ids}) AS topic_edges
  ORDER BY p.id
  RETURN collect({paper: p, topic_edges: topic_edges}) AS topic_papers
}
CALL (topic_papers) {
  UNWIND topic_papers AS item
  WITH item.paper AS p
  MATCH (a:Author {project_id: $project_id, snapshot_id: $snapshot_id})-[au:AUTHORED]->(p)
  WHERE a.validation_status = 'accepted' AND au.project_id = $project_id AND p.id IN coalesce(au.paper_ids, [])
  RETURN count(DISTINCT [p.id, a.id]) AS n_authorships
}
CALL (topic_papers) {
  UNWIND topic_papers AS item
  WITH item, item.paper AS p
  MATCH (a:Author {project_id: $project_id, snapshot_id: $snapshot_id})-[au:AUTHORED]->(p)
  MATCH (a)-[af:AFFILIATED_WITH]->(i:Institution {project_id: $project_id, snapshot_id: $snapshot_id})
  WHERE a.validation_status = 'accepted' AND i.validation_status = 'accepted'
    AND au.project_id = $project_id AND af.project_id = $project_id
    AND p.id IN coalesce(au.paper_ids, []) AND p.id IN coalesce(af.paper_ids, [])
  RETURN collect({paper: p, topic_edges: item.topic_edges, institution_id: i.id, institution_name: i.name,
                  author_id: a.id, author_name: a.name, authored_edge_id: au.edge_id, affiliation_edge_id: af.edge_id,
                  affiliation_source_origin: af.source_origin}) AS paths
}
CALL (paths) {
  UNWIND paths AS path
  RETURN count(DISTINCT path.paper.id) AS n_topic_papers_with_affiliation,
         count(DISTINCT [path.paper.id, path.author_id]) AS n_authorships_with_affiliation
}
CALL (paths) {
  UNWIND paths AS path
  WITH path ORDER BY path.institution_id, path.paper.id, path.author_id, path.authored_edge_id, path.affiliation_edge_id
  WITH path.institution_id AS institution_id, path.institution_name AS institution_name, path.paper AS p,
       path.topic_edges AS topic_edges,
       collect(DISTINCT {author_id: path.author_id, author_name: path.author_name,
                        node_ids: [path.paper.id, path.author_id, path.institution_id],
                        edge_ids: [path.authored_edge_id, path.affiliation_edge_id],
                        edge_types: ['AUTHORED', 'AFFILIATED_WITH'], directions: ['in', 'out'],
                        affiliation_source_origin: path.affiliation_source_origin}) AS witness_paths
  ORDER BY institution_id, p.id
  WITH institution_id, institution_name,
       collect({paper_id: p.id, title: p.name, venue_edition: p.conference + toString(p.conference_year),
                cvf_url: p.cvf_url, topic_edges: topic_edges, witness_paths: witness_paths}) AS source_papers
  ORDER BY size(source_papers) DESC, institution_id
  LIMIT $limit
  RETURN collect({id: institution_id, name: institution_name, papers: source_papers}) AS ranked
}
UNWIND CASE WHEN size(ranked) = 0 THEN [null] ELSE ranked END AS institution
RETURN $project_id AS project_id, $snapshot_id AS snapshot_id, $venue_edition AS venue_edition,
       $topic_id AS topic_id, t.name AS topic_name, t IS NOT NULL AS topic_exists,
       institution.id AS institution_id, institution.name AS institution_name,
       size(coalesce(institution.papers, [])) AS n_papers, size(topic_papers) AS n_topic_papers,
       n_topic_papers_with_affiliation,
       size(topic_papers) - n_topic_papers_with_affiliation AS n_topic_papers_without_affiliation,
       CASE WHEN size(topic_papers) = 0 THEN null ELSE 1.0 * n_topic_papers_with_affiliation / size(topic_papers) END AS affiliation_coverage,
       n_authorships, n_authorships_with_affiliation,
       CASE WHEN n_authorships = 0 THEN null ELSE 1.0 * n_authorships_with_affiliation / n_authorships END AS authorship_affiliation_coverage,
       coalesce(institution.papers, []) AS source_papers
ORDER BY n_papers DESC, institution_id
