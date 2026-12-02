// H11 Q3. Required: project_id, snapshot_id, topic_id, venue_edition (nullable), limit.
// Two distinct authors on the same paper; unordered country pair; one paper per pair.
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
  MATCH (i)-[bi:BASED_IN]->(c:Country {project_id: $project_id, snapshot_id: $snapshot_id})
  WHERE a.validation_status = 'accepted' AND i.validation_status = 'accepted' AND c.validation_status = 'accepted'
    AND au.project_id = $project_id AND af.project_id = $project_id AND bi.project_id = $project_id
    AND p.id IN coalesce(au.paper_ids, []) AND p.id IN coalesce(af.paper_ids, [])
  RETURN collect({paper: p, topic_edges: item.topic_edges, author_id: a.id, author_name: a.name,
                  institution_id: i.id, institution_name: i.name, country_id: c.id, country_name: c.name,
                  authored_edge_id: au.edge_id, affiliation_edge_id: af.edge_id, based_in_edge_id: bi.edge_id,
                  affiliation_source_origin: af.source_origin}) AS country_paths
}
CALL (country_paths) {
  UNWIND country_paths AS path
  RETURN count(DISTINCT path.paper.id) AS n_topic_papers_with_country,
         count(DISTINCT [path.paper.id, path.author_id]) AS n_authorships_with_country
}
CALL (country_paths) {
  UNWIND country_paths AS path
  WITH path.paper.id AS paper_id, collect(path) AS paper_paths
  UNWIND paper_paths AS left_path
  UNWIND paper_paths AS right_path
  WITH left_path AS l, right_path AS r
  WHERE l.paper.id = r.paper.id AND l.author_id <> r.author_id AND l.country_id < r.country_id
  RETURN collect({left_path: l, right_path: r}) AS pairs
}
CALL (pairs) {
  UNWIND pairs AS pair
  RETURN count(DISTINCT pair.left_path.paper.id) AS n_topic_papers_with_international_pair
}
CALL (pairs) {
  UNWIND pairs AS pair
  WITH pair.left_path AS l, pair.right_path AS r
  ORDER BY l.country_id, r.country_id, l.paper.id, l.author_id, l.institution_id, r.author_id, r.institution_id,
           l.authored_edge_id, l.affiliation_edge_id, l.based_in_edge_id, r.authored_edge_id, r.affiliation_edge_id, r.based_in_edge_id
  WITH l.country_id AS country_a_id, l.country_name AS country_a_name,
       r.country_id AS country_b_id, r.country_name AS country_b_name, l.paper AS p, l.topic_edges AS topic_edges,
       collect(DISTINCT {
         left: {author_id: l.author_id, author_name: l.author_name, institution_id: l.institution_id,
                node_ids: [l.paper.id, l.author_id, l.institution_id, l.country_id],
                edge_ids: [l.authored_edge_id, l.affiliation_edge_id, l.based_in_edge_id],
                edge_types: ['AUTHORED', 'AFFILIATED_WITH', 'BASED_IN'], directions: ['in', 'out', 'out'],
                affiliation_source_origin: l.affiliation_source_origin},
         right: {author_id: r.author_id, author_name: r.author_name, institution_id: r.institution_id,
                 node_ids: [r.paper.id, r.author_id, r.institution_id, r.country_id],
                 edge_ids: [r.authored_edge_id, r.affiliation_edge_id, r.based_in_edge_id],
                 edge_types: ['AUTHORED', 'AFFILIATED_WITH', 'BASED_IN'], directions: ['in', 'out', 'out'],
                 affiliation_source_origin: r.affiliation_source_origin}}) AS witness_paths
  ORDER BY country_a_id, country_b_id, p.id
  WITH country_a_id, country_a_name, country_b_id, country_b_name,
       collect({paper_id: p.id, title: p.name, venue_edition: p.conference + toString(p.conference_year),
                cvf_url: p.cvf_url, topic_edges: topic_edges, witness_paths: witness_paths}) AS source_papers
  ORDER BY size(source_papers) DESC, country_a_id, country_b_id
  LIMIT $limit
  RETURN collect({a_id: country_a_id, a_name: country_a_name, b_id: country_b_id, b_name: country_b_name, papers: source_papers}) AS ranked
}
UNWIND CASE WHEN size(ranked) = 0 THEN [null] ELSE ranked END AS countries
RETURN $project_id AS project_id, $snapshot_id AS snapshot_id, $venue_edition AS venue_edition,
       $topic_id AS topic_id, t.name AS topic_name, t IS NOT NULL AS topic_exists,
       countries.a_id AS country_a_id, countries.a_name AS country_a_name,
       countries.b_id AS country_b_id, countries.b_name AS country_b_name,
       size(coalesce(countries.papers, [])) AS n_papers, size(topic_papers) AS n_topic_papers,
       n_topic_papers_with_country, n_topic_papers_with_international_pair,
       CASE WHEN size(topic_papers) = 0 THEN null ELSE 1.0 * n_topic_papers_with_country / size(topic_papers) END AS country_coverage,
       n_authorships, n_authorships_with_country,
       CASE WHEN n_authorships = 0 THEN null ELSE 1.0 * n_authorships_with_country / n_authorships END AS authorship_country_coverage,
       coalesce(countries.papers, []) AS source_papers
ORDER BY n_papers DESC, country_a_id, country_b_id
