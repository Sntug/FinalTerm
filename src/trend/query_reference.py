"""Independent file-based reference for H11 Q1/Q3; never executes Cypher."""
from collections import defaultdict

from src.clean.text import canonical_json

TOPIC_TYPES = {"Task": "STUDIES_TASK", "Method": "USES_METHOD", "Dataset": "EVALUATED_ON"}


class QueryGraph:
    def __init__(self, nodes, edges, project_id, snapshot_id):
        self.project_id, self.snapshot_id = project_id, snapshot_id
        self.nodes = {p["id"]: dict(p, label=label) for label, p in nodes
                      if p.get("project_id") == project_id and p.get("snapshot_id") == snapshot_id
                      and p.get("validation_status") == "accepted"}
        self.incoming, self.outgoing = defaultdict(list), defaultdict(list)
        for src, kind, dst, props in edges:
            if src in self.nodes and dst in self.nodes and props.get("project_id") == project_id:
                edge = dict(props, src=src, dst=dst, type=kind)
                self.incoming[dst, kind].append(edge)
                self.outgoing[src, kind].append(edge)

    def parameters(self, topic_id, venue_edition, limit, editions):
        if not isinstance(topic_id, str) or not topic_id.strip():
            raise ValueError("topic_id must be a nonempty exact ID")
        if venue_edition is not None and venue_edition not in editions:
            raise ValueError("venue_edition is not one of the five locked editions")
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError("limit must be an integer in 1..1000")
        return dict(project_id=self.project_id, snapshot_id=self.snapshot_id,
                    topic_id=topic_id, venue_edition=venue_edition, limit=limit)

    def paper_sources(self, topic_id, venue_edition):
        topic = self.nodes.get(topic_id)
        if not topic or topic["label"] not in TOPIC_TYPES:
            return None, {}
        sources = {}
        for edge in sorted(self.incoming[topic_id, TOPIC_TYPES[topic["label"]]], key=lambda e: e["edge_id"]):
            p = self.nodes[edge["src"]]
            edition = str(p.get("conference")) + str(p.get("conference_year"))
            if (p["label"] != "Paper" or p.get("scope") != "core" or not p.get("name", "").strip()
                    or not (p.get("abstract") or "").strip() or venue_edition not in (None, edition)):
                continue
            if p["id"] not in sources:
                sources[p["id"]] = dict(paper_id=p["id"], title=p["name"], venue_edition=edition,
                                         cvf_url=p.get("cvf_url"), topic_edges=[])
            item = dict(edge_id=edge["edge_id"], type=edge["type"], evidence_ids=edge.get("evidence_ids"))
            if item not in sources[p["id"]]["topic_edges"]:
                sources[p["id"]]["topic_edges"].append(item)
        return topic, sources

    def paths(self, sources):
        authorships, affiliations, countries = set(), [], []
        for pid in sorted(sources):
            for au in self.incoming[pid, "AUTHORED"]:
                a = self.nodes[au["src"]]
                if a["label"] != "Author" or pid not in (au.get("paper_ids") or []):
                    continue
                authorships.add((pid, a["id"]))
                for af in self.outgoing[a["id"], "AFFILIATED_WITH"]:
                    i = self.nodes[af["dst"]]
                    if i["label"] != "Institution" or pid not in (af.get("paper_ids") or []):
                        continue
                    base = dict(paper_id=pid, author_id=a["id"], author_name=a["name"],
                                institution_id=i["id"], institution_name=i["name"], authored_edge_id=au["edge_id"],
                                affiliation_edge_id=af["edge_id"], affiliation_source_origin=af.get("source_origin"))
                    affiliations.append(base)
                    for bi in self.outgoing[i["id"], "BASED_IN"]:
                        c = self.nodes[bi["dst"]]
                        if c["label"] == "Country":
                            countries.append(dict(base, country_id=c["id"], country_name=c["name"], based_in_edge_id=bi["edge_id"]))
        return authorships, affiliations, countries

    @staticmethod
    def witness(path, country=False):
        nodes = [path["paper_id"], path["author_id"], path["institution_id"]]
        edges = [path["authored_edge_id"], path["affiliation_edge_id"]]
        kinds, directions = ["AUTHORED", "AFFILIATED_WITH"], ["in", "out"]
        if country:
            nodes.append(path["country_id"])
            edges.append(path["based_in_edge_id"])
            kinds.append("BASED_IN")
            directions.append("out")
        result = dict(author_id=path["author_id"], author_name=path["author_name"])
        if country:
            result["institution_id"] = path["institution_id"]
        result.update(node_ids=nodes, edge_ids=edges, edge_types=kinds, directions=directions,
                      affiliation_source_origin=path["affiliation_source_origin"])
        return result

    def expected(self, kind, params):
        if kind not in ("Q1", "Q3"):
            raise ValueError("Expected Q1 or Q3")
        if (params["project_id"], params["snapshot_id"]) != (self.project_id, self.snapshot_id):
            raise ValueError("Query project/snapshot differs from validated H8")
        topic, sources = self.paper_sources(params["topic_id"], params["venue_edition"])
        authorships, affiliations, countries = self.paths(sources)
        base = {k: params[k] for k in ("project_id", "snapshot_id", "venue_edition", "topic_id")}
        base.update(topic_name=topic["name"] if topic else None, topic_exists=topic is not None)
        n, na = len(sources), len(authorships)
        grouped = defaultdict(lambda: defaultdict(list))
        names = {}

        def append(group, pid, witness):
            if witness not in grouped[group][pid]:
                grouped[group][pid].append(witness)

        if kind == "Q1":
            paths = sorted(affiliations, key=lambda p: (p["institution_id"], p["paper_id"], p["author_id"], p["authored_edge_id"], p["affiliation_edge_id"]))
            for path in paths:
                key = path["institution_id"]
                names[key] = path["institution_name"]
                append(key, path["paper_id"], self.witness(path))
            covered = len({p["paper_id"] for p in paths})
            covered_auth = len({(p["paper_id"], p["author_id"]) for p in paths})
            totals = dict(n_topic_papers=n, n_topic_papers_with_affiliation=covered,
                          n_topic_papers_without_affiliation=n - covered, affiliation_coverage=covered / n if n else None,
                          n_authorships=na, n_authorships_with_affiliation=covered_auth,
                          authorship_affiliation_coverage=covered_auth / na if na else None)
        else:
            by_paper = defaultdict(list)
            for path in countries:
                by_paper[path["paper_id"]].append(path)
            pairs = []
            for pid, paths in by_paper.items():
                pairs.extend((l, r) for l in paths for r in paths
                             if l["author_id"] != r["author_id"] and l["country_id"] < r["country_id"])
            pairs.sort(key=lambda pair: (pair[0]["country_id"], pair[1]["country_id"], pair[0]["paper_id"],
                       pair[0]["author_id"], pair[0]["institution_id"], pair[1]["author_id"], pair[1]["institution_id"],
                       pair[0]["authored_edge_id"], pair[0]["affiliation_edge_id"], pair[0]["based_in_edge_id"],
                       pair[1]["authored_edge_id"], pair[1]["affiliation_edge_id"], pair[1]["based_in_edge_id"]))
            for left, right in pairs:
                key = (left["country_id"], right["country_id"])
                names[key] = (left["country_name"], right["country_name"])
                append(key, left["paper_id"], dict(left=self.witness(left, True), right=self.witness(right, True)))
            covered = len(by_paper)
            covered_auth = len({(p["paper_id"], p["author_id"]) for p in countries})
            totals = dict(n_topic_papers=n, n_topic_papers_with_country=covered,
                          n_topic_papers_with_international_pair=len({l["paper_id"] for l, _ in pairs}),
                          country_coverage=covered / n if n else None, n_authorships=na,
                          n_authorships_with_country=covered_auth, authorship_country_coverage=covered_auth / na if na else None)
        ranked = sorted(grouped, key=lambda k: (-len(grouped[k]), k))[:params["limit"]]
        result = []
        for key in ranked or [None]:
            row = dict(base)
            if kind == "Q1":
                row.update(institution_id=key, institution_name=names.get(key))
            else:
                row.update(country_a_id=key[0] if key else None, country_a_name=names[key][0] if key else None,
                           country_b_id=key[1] if key else None, country_b_name=names[key][1] if key else None)
            papers = [dict(sources[pid], witness_paths=grouped[key][pid]) for pid in sorted(grouped[key])] if key else []
            row.update(n_papers=len(papers), **totals, source_papers=papers)
            result.append(row)
        return result


def normalized_rows(rows):
    """Canonical value comparison; field order in nested maps is immaterial."""
    return [canonical_json(row) for row in rows]
