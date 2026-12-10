"""Unit tests for v5 preprocessing improvements while preserving locked v3/v4 behavior."""
import csv
import json
from pathlib import Path
import tempfile
import unittest

from src.analysis.sampling_sensitivity import analyze_graph
from src.clean.normalize import clean_latex_text, clean_text
from src.clean.resolution import resolve
from src.clean.ror_lookup import parse_ror_affiliation_response
from src.clean.verify import validate_integrity
from src.collect.export import export_records
from src.collect.openalex import (
    RULE_VERSION_V2,
    assessment,
    collect_work,
    comparable_ascii,
    enrich,
    match_byline_bipartite,
    name_tokens_match,
)
from src.collect.common import REPO_ROOT
from src.collect.v5_rescue import rescue_paper
from src.graph.export_graph import build
from src.nlp.rules import Extractor
from src.nlp.slm_shards import verify_freeze
from src.nlp.v5_rules import V5Extractor

STAMP = "2026-12-09T00:00:00Z"


def _author(name, order, raw=None):
    return {"name": name, "name_raw": raw or name, "author_order": order}


def _observation(pid="cvf:CVPR2024:v5_fixture", names=("Alice Smith", "Bob Jones"), arxiv_url=None):
    return dict(
        paper_id=pid,
        owner="A",
        scope="core",
        track="main",
        conference="CVPR",
        conference_year=2024,
        venue_id="venue:CVPR:2024:main",
        title="A Unified Framework for Vision",
        title_raw="A Unified Framework for Vision",
        abstract="An abstract.",
        abstract_raw="An abstract.",
        doi=None,
        cvf_url=f"https://openaccess.thecvf.com/content/CVPR2024/html/{pid.split(':')[-1]}_paper.html",
        pdf_url=None,
        arxiv_url=arxiv_url,
        publication_date="2024-06",
        date_precision="month",
        citation_publication_date_raw="2024",
        source_record_id=f"source:cvf:{pid}",
        captured_at=STAMP,
        authors=[_author(n, i) for i, n in enumerate(names, 1)],
        openalex_id=None,
        openalex_status="not_collected",
        citation_count=None,
        referenced_works=None,
        references_status="not_collected",
    )


def _source(sid, pid, kind="CVF"):
    return dict(
        schema_version="2.0.0",
        source_record_id=sid,
        paper_id=pid,
        source=kind,
        source_kind="detail" if kind == "CVF" else "work_detail",
        source_id=sid,
        source_version=None,
        url=f"https://openaccess.thecvf.com/{sid}" if kind == "CVF" else f"https://api.openalex.org/works/{sid}",
        fetched_at=STAMP,
        http_status=200,
        content_sha256="a" * 64,
        content_type="application/json",
        etag=None,
        last_modified=None,
        raw_path="data/raw/fixture.json.gz",
    )


class NameMatchingAndWorkTests(unittest.TestCase):
    def test_comparable_ascii_and_name_tokens_match(self):
        self.assertEqual(comparable_ascii("Marko Mihajlović"), "markomihajlovic")
        self.assertTrue(name_tokens_match(_author("Marko Mihajlovic", 1), "Marko Mihajlović"))
        self.assertTrue(name_tokens_match(_author("Jose Dolz", 1), "José Dolz"))
        self.assertTrue(name_tokens_match(_author("Leonidas Guibas", 1), "Leonidas J. Guibas"))
        self.assertTrue(name_tokens_match(_author("Manmohan Chandraker", 1), "Manmohan Krishna Chandraker"))
        self.assertTrue(name_tokens_match(_author("Yang Wei", 1), "Wei Yang"))
        self.assertFalse(name_tokens_match(_author("J. Smith", 1), "John Smith", allow_initial_anchor=False))
        self.assertTrue(name_tokens_match(_author("J. Smith", 1), "John Smith", allow_initial_anchor=True))
        # Different people must still be rejected
        self.assertFalse(name_tokens_match(_author("Alice Smith", 1), "Bob Smith", allow_initial_anchor=True))
        self.assertFalse(name_tokens_match(_author("Wei Zhang", 1), "Lei Zhang"))

    def test_bipartite_and_assessment_v2_recovers_missing_or_swapped_byline(self):
        cvf_authors = [_author(f"Author{i} Test", i) for i in range(1, 9)]
        # OpenAlex missing Author8 and swaps Author2/Author3
        oa_authorships = [
            {"raw_author_name": "Author1 Test", "author": {"display_name": "Author1 Test"}},
            {"raw_author_name": "Author3 Test", "author": {"display_name": "Author3 Test"}},
            {"raw_author_name": "Author2 Test", "author": {"display_name": "Author2 Test"}},
            {"raw_author_name": "Author4 Test", "author": {"display_name": "Author4 Test"}},
            {"raw_author_name": "Author5 Test", "author": {"display_name": "Author5 Test"}},
            {"raw_author_name": "Author6 Test", "author": {"display_name": "Author6 Test"}},
            {"raw_author_name": "Author7 Test", "author": {"display_name": "Author7 Test"}},
        ]
        paper = {
            "title": "A Unified Framework",
            "conference": "CVPR",
            "conference_year": 2024,
            "cvf_url": "https://openaccess.thecvf.com/content/CVPR2024/html/x_paper.html",
            "doi": "10.1109/cvpr.2024.0001",
            "authors": cvf_authors,
        }
        work = {
            "id": "https://openalex.org/W999",
            "display_name": "A Unified Framework",
            "doi": "https://doi.org/10.1109/cvpr.2024.0001",
            "publication_year": 2024,
            "locations": [{"source": {"display_name": "CVPR"}}],
            "authorships": oa_authorships,
        }
        self.assertFalse(assessment(paper, work)["accepted"])
        v2_check = assessment(paper, work, version=RULE_VERSION_V2)
        self.assertTrue(v2_check["accepted"])
        mapping = match_byline_bipartite(cvf_authors, oa_authorships)
        self.assertEqual(len(mapping), 7)
        self.assertEqual(mapping[1], 2)
        self.assertEqual(mapping[2], 1)

    def test_collect_work_v2_accepts_unique_strong_id_even_when_truncated(self):
        paper = _observation(names=("Alice Smith", "Bob Jones"), arxiv_url="https://arxiv.org/abs/2401.12345")
        work_item = {
            "id": "https://openalex.org/W12345",
            "display_name": paper["title"],
            "doi": "https://doi.org/10.48550/arXiv.2401.12345",
            "publication_year": 2024,
            "locations": [],
            "authorships": [
                {"raw_author_name": "Alice Smith", "author": {"id": "https://openalex.org/A1", "display_name": "Alice Smith"}},
                {"raw_author_name": "Bob Jones", "author": {"id": "https://openalex.org/A2", "display_name": "Bob Jones"}},
            ],
        }

        class FakeCache:
            def get(self, url):
                if "works?" in url:
                    return {"meta": {"count": 25}, "results": [work_item]}, {"url": url, "fetched_at": STAMP, "http_status": 200, "content_sha256": "b" * 64, "raw_path": "data/raw/s.json.gz", "source_record_id": "source:oa:search"}
                return work_item, {"url": url, "fetched_at": STAMP, "http_status": 200, "content_sha256": "c" * 64, "raw_path": "data/raw/d.json.gz", "source_record_id": "source:oa:detail"}

        _, _, v1_audit = collect_work(FakeCache(), paper)
        self.assertEqual(v1_audit["status"], "needs_review")
        work, _, v2_audit = collect_work(FakeCache(), paper, version=RULE_VERSION_V2)
        self.assertEqual(v2_audit["status"], "matched")
        self.assertEqual(work["id"], "https://openalex.org/W12345")


class ResolutionV2Tests(unittest.TestCase):
    def test_resolve_v2_rescues_institutions_when_author_id_none_and_partial_byline(self):
        old = _observation(names=("Marko Mihajlovic", "Bob Jones", "Missing Author"))
        src = _source(old["source_record_id"], old["paper_id"])
        listing = _source("source:listing", None)
        records = export_records([old], [src, listing], listing)
        inst = {"id": "https://openalex.org/I42", "display_name": "ETH Zurich", "ror": "https://ror.org/05a28rw58", "country_code": "CH"}
        work = {
            "id": "https://openalex.org/W777",
            "display_name": old["title"],
            "doi": "https://doi.org/10.1234/test",
            "publication_year": 2024,
            "locations": [{"source": {"display_name": "CVPR"}}],
            "referenced_works": [],
            "cited_by_count": 0,
            "authorships": [
                {
                    "raw_author_name": "Marko Mihajlovic",
                    "author": {"id": "https://openalex.org/A10", "display_name": "Marko Mihajlović", "orcid": None},
                    "institutions": [inst],
                    "raw_affiliation_strings": ["ETH Zurich"],
                    "affiliations": [{"raw_affiliation_string": "ETH Zurich", "institution_ids": ["https://openalex.org/I42"]}],
                },
                {
                    "raw_author_name": "Bob Jones",
                    "author": {"id": None, "display_name": "Bob Jones", "orcid": None},
                    "institutions": [inst],
                    "raw_affiliation_strings": ["ETH Zurich"],
                    "affiliations": [{"raw_affiliation_string": "ETH Zurich", "institution_ids": ["https://openalex.org/I42"]}],
                },
            ],
        }
        osrc = _source("source:openalex:w777", old["paper_id"], "OpenAlex")
        records["source_records.jsonl"].append(osrc)
        enrich(records, records["papers.jsonl"][0], work, [osrc], {"status": "matched"})
        records["paper_registry.csv"][0]["doi"] = records["papers.jsonl"][0]["doi"]

        # Legacy v1 drops entire paper due to byline length mismatch
        v1 = resolve(records, {"source:openalex:w777": json.dumps(work).encode()}, "snapshot:fix", STAMP, v2=False)
        self.assertTrue(all(r["identity_status"] == "needs_review" for r in v1["authorships.csv"]))
        self.assertTrue(all(r["institution_id"] is None for r in v1["authorships.csv"]))

        # v2 resolves Marko, rescues Bob's verified ETH Zurich institution, and quarantines only Missing Author
        v2 = resolve(records, {"source:openalex:w777": json.dumps(work).encode()}, "snapshot:fix", STAMP, v2=True)
        validate_integrity(v2, allow_unlinked_affiliations=True)
        by_order = {r["author_order"]: r for r in v2["authorships.csv"]}
        self.assertEqual(by_order[1]["author_id"], "author:openalex:A10")
        self.assertEqual(by_order[1]["affiliation_status"], "verified")
        self.assertIsNone(by_order[2]["author_id"])
        self.assertEqual(by_order[2]["identity_status"], "needs_review")
        self.assertEqual(by_order[2]["institution_id"], "institution:openalex:I42")
        self.assertEqual(by_order[2]["affiliation_status"], "verified")
        self.assertEqual(by_order[3]["identity_status"], "needs_review")
        self.assertIsNone(by_order[3]["institution_id"])


class CrossEditionReconcileTests(unittest.TestCase):
    def _write_edition(self, root: Path, ed_name: str, paper_id: str, author_id: str, author_name: str, orcid_val: str, inst_id: str, country_code: str, unlinked_author: bool = False):
        snap_dir = root / f"snaps_{ed_name}" / "cur"
        a3_dir = root / f"a3_{ed_name}"
        snap_dir.mkdir(parents=True)
        a3_dir.mkdir(parents=True)

        paper = _observation(pid=paper_id, names=(author_name,))
        paper["openalex_id"] = f"https://openalex.org/W{ed_name}"
        paper["openalex_status"] = "matched"
        src = _source(paper["source_record_id"], paper_id)
        listing = _source("source:listing", None)
        records = export_records([paper], [src, listing], listing)
        records["papers.jsonl"][0]["openalex_id"] = paper["openalex_id"]
        records["papers.jsonl"][0]["openalex_status"] = "matched"

        auth_row = records["authorships.csv"][0]
        auth_row.update(
            author_id=None if unlinked_author else author_id,
            identity_status="needs_review" if unlinked_author else "resolved",
            institution_id=inst_id,
            affiliation_status="verified",
            identity_source_record_id=None if unlinked_author else src["source_record_id"],
            affiliation_source_record_id=src["source_record_id"],
        )
        nodes = [
            dict(
                id=inst_id,
                label="Institution",
                name="Example Inst",
                owner="A",
                source_origin=json.dumps(["OpenAlex"]),
                source_record_ids=json.dumps([src["source_record_id"]]),
                validation_status="accepted",
                project_id="mxh_cv_700",
                properties_json=json.dumps({"openalex_id": "https://openalex.org/" + inst_id.split(":")[-1], "ror": None, "country_code": country_code, "aliases": ["Example Inst"]}),
            )
        ]
        if not unlinked_author:
            nodes.append(
                dict(
                    id=author_id,
                    label="Author",
                    name=author_name,
                    owner="A",
                    source_origin=json.dumps(["OpenAlex"]),
                    source_record_ids=json.dumps([src["source_record_id"]]),
                    validation_status="accepted",
                    project_id="mxh_cv_700",
                    properties_json=json.dumps({"openalex_id": "https://openalex.org/" + author_id.split(":")[-1], "orcid": orcid_val, "aliases": [author_name]}),
                )
            )
        (snap_dir / "papers.jsonl").write_text(json.dumps(records["papers.jsonl"][0]) + "\n", encoding="utf-8")
        with (snap_dir / "paper_registry.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(records["paper_registry.csv"][0].keys()))
            w.writeheader()
            for r in records["paper_registry.csv"]:
                w.writerow(r)
        (snap_dir / "snapshot_manifest.json").write_text(json.dumps({"snapshot_id": f"snap:{ed_name}", "created_at": STAMP, "parser_versions": ["p1"], "rule_versions": {}, "dictionary_versions": {}, "applied_decision_ids": []}), encoding="utf-8")
        (a3_dir / "snapshot_manifest.json").write_text(json.dumps({"snapshot_id": f"a3:{ed_name}", "created_at": STAMP, "parser_versions": ["p1"], "rule_versions": {}, "dictionary_versions": {}, "applied_decision_ids": []}), encoding="utf-8")
        (a3_dir / "evidence.jsonl").write_text("", encoding="utf-8")
        with (a3_dir / "authorships.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(auth_row.keys()))
            w.writeheader()
            w.writerow({k: json.dumps(v) if isinstance(v, list) else ("" if v is None else v) for k, v in auth_row.items()})
        with (a3_dir / "nodes.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(nodes[0].keys()))
            w.writeheader()
            for n in nodes:
                w.writerow(n)

    def test_reconcile_merges_orcid_quarantines_conflicts_and_keeps_unlinked_inst(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Same person split across 2 editions sharing ORCID
            self._write_edition(root, "e1", "cvf:CVPR2024:p1", "author:openalex:A100", "Ming-Ming Cheng", "0000-0001-5550-8758", "institution:openalex:I1", "CN")
            self._write_edition(root, "e2", "cvf:CVPR2025:p2", "author:openalex:A200", "Ming-Ming Cheng", "0000-0001-5550-8758", "institution:openalex:I1", "CN")
            # Conflicting ORCID on same Author ID + conflicting country_code on same Inst ID + unlinked author inst
            self._write_edition(root, "e3", "cvf:ICCV2023:p3", "author:openalex:A999", "Xin Wen", "0009-0008-3960-3606", "institution:openalex:I2", "US")
            self._write_edition(root, "e4", "cvf:ICCV2025:p4", "author:openalex:A999", "Xin Wen", "0000-0003-3898-0406", "institution:openalex:I2", "DE")
            self._write_edition(root, "e5", "cvf:CVPR2026:p5", "author:openalex:A0", "No Id", None, "institution:openalex:I3", "VN", unlinked_author=True)

            cfg = {
                "project_id": "mxh_cv_trend",
                "reconcile_cross_edition": True,
                "inputs": [
                    {"name": f"e{i}", "snapshots_dir": f"snaps_e{i}", "a3_dir": f"a3_e{i}"}
                    for i in range(1, 6)
                ],
            }
            nodes, edges, _, _, report = build(cfg, root)
            node_ids = {n["id"]: n for n in nodes}
            # A100 and A200 merged into A100
            self.assertIn("author:openalex:A100", node_ids)
            self.assertNotIn("author:openalex:A200", node_ids)
            self.assertEqual(report["merged_orcid_authors"], {"author:openalex:A200": "author:openalex:A100"})
            # A999 quarantined due to conflicting ORCID
            self.assertNotIn("author:openalex:A999", node_ids)
            self.assertIn("author:openalex:A999", report["quarantined_authors"])
            # I2 country_code quarantined -> no BASED_IN for I2
            self.assertIn("institution:openalex:I2", report["quarantined_institution_countries"])
            self.assertFalse(any(e["type"] == "BASED_IN" and e["src"] == "institution:openalex:I2" for e in edges))
            # Unlinked author institution I3 still produces BASED_IN -> country:VN
            self.assertTrue(any(e["type"] == "BASED_IN" and e["src"] == "institution:openalex:I3" and e["dst"] == "country:VN" for e in edges))


class TextAndSentenceOptInTests(unittest.TestCase):
    def test_clean_latex_text_preserves_custom_macros_and_cleans_formatting(self):
        self.assertEqual(clean_latex_text(r"\underline{L4D-Track} using \mathcal{O}(1)"), "L4D-Track using O(1)")
        self.assertEqual(clean_latex_text(r"\href{https://example.com}{Project Page}"), "Project Page")
        self.assertEqual(clean_latex_text(r"$\oslash$ Source Models $\nrightarrow$ Unlearning"), "∅ Source Models ↛ Unlearning")
        self.assertEqual(clean_latex_text(r"\alphaMatte and $\alpha$ $\ge$ 0"), r"\alphaMatte and α ≥ 0")
        self.assertEqual(clean_latex_text(r"\alphaMatte and $\alpha \ge 0$"), r"\alphaMatte and $α ≥ 0$")
        # Real CVF unbraced LaTeX artifacts
        self.assertEqual(clean_latex_text(r"\href https://example.com github.POCE ."), "github.POCE .")
        self.assertEqual(clean_latex_text(r"\mathcal O (n^3) and \texttt [CLS]"), "O (n^3) and [CLS]")
        self.assertEqual(clean_latex_text(r"$\alpha$ and $\gamma$ with $\downarrow$"), "α and γ with ↓")
        # Default clean_text unchanged
        self.assertEqual(clean_text(r"\underline{x}"), r"\underline{x}")

    def test_spacy_preserve_abbreviations(self):
        ext_default = Extractor({"version": "v3"}, "blank")
        ext_v5 = V5Extractor({"version": "v3"}, "blank", preserve_abbreviations=True)

        samples = [
            "The results depicted in Fig. 1 rendered at full HD resolution.",
            "We exploit the invariance of SDF w.r.t. local deformation.",
            "It prefers one demographic subgroup vs others (eg. female vs male).",
            "Different viewpoints and lighting conditions etc. but discriminate unrelated backgrounds.",
            "We evaluate on ImageNet-21K. We propose a new baseline.",
        ]
        # Default breaks mid-sentence on Fig. 1 and w.r.t.
        self.assertEqual(len(list(ext_default.nlp(samples[0]).sents)), 2)
        self.assertEqual(len(list(ext_default.nlp(samples[1]).sents)), 2)
        # Opt-in keeps all 4 abbreviation sentences intact, while still splitting ImageNet-21K. We
        for s in samples[:4]:
            self.assertEqual(len(list(ext_v5.nlp(s).sents)), 1, msg=f"Unexpected split in: {s}")
        self.assertEqual(len(list(ext_v5.nlp(samples[4]).sents)), 2)


class Phase2RescueAndSensitivityTests(unittest.TestCase):
    def test_ror_affiliation_parsing_and_resolve_ror_map(self):
        blocklist = {"research", "university"}
        payload_v2 = {
            "items": [
                {
                    "chosen": False,
                    "score": 0.9,
                    "organization": {"id": "https://ror.org/01zbnvs85", "names": [{"value": "Meta (United States)", "types": ["ror_display"]}]},
                },
                {
                    "chosen": True,
                    "score": 1.0,
                    "matching_type": "EXACT",
                    "organization": {
                        "id": "https://ror.org/05a28rw58",
                        "names": [{"value": "ETH Zurich", "types": ["ror_display"]}],
                        "locations": [{"geonames_details": {"country_code": "CH"}}],
                    },
                },
            ]
        }
        self.assertIsNone(parse_ror_affiliation_response(payload_v2, "Research", blocklist))
        self.assertIsNone(parse_ror_affiliation_response({"items": [payload_v2["items"][0]]}, "Meta", blocklist))
        parsed = parse_ror_affiliation_response(payload_v2, "ETH Zurich", blocklist)
        self.assertEqual(parsed["ror"], "05a28rw58")
        self.assertEqual(parsed["name"], "ETH Zurich")
        self.assertEqual(parsed["country_code"], "CH")

        old = _observation(names=("Alice Smith",))
        src = _source(old["source_record_id"], old["paper_id"])
        listing = _source("source:listing", None)
        records = export_records([old], [src, listing], listing)
        work = {
            "id": "https://openalex.org/W888",
            "display_name": old["title"],
            "doi": "https://doi.org/10.1234/test888",
            "publication_year": 2024,
            "locations": [{"source": {"display_name": "CVPR"}}],
            "referenced_works": [],
            "cited_by_count": 0,
            "authorships": [{
                "raw_author_name": "Alice Smith",
                "author": {"id": "https://openalex.org/A1", "display_name": "Alice Smith", "orcid": None},
                "institutions": [],
                "raw_affiliation_strings": ["ETH Zurich", "Meta AI Research"],
                "affiliations": [],
            }],
        }
        osrc = _source("source:openalex:w888", old["paper_id"], "OpenAlex")
        records["source_records.jsonl"].append(osrc)
        enrich(records, records["papers.jsonl"][0], work, [osrc], {"status": "matched"})
        records["paper_registry.csv"][0]["doi"] = records["papers.jsonl"][0]["doi"]

        ror_map = {
            "eth zurich": {"ror": "05a28rw58", "name": "ETH Zurich", "country_code": "CH", "openalex_id": None},
            "meta ai research": {"ror": "01zbnvs85", "name": "Meta (United States)", "country_code": "US", "openalex_id": "https://openalex.org/I4210114444"},
        }
        res = resolve(records, {"source:openalex:w888": json.dumps(work).encode()}, "snapshot:fix", STAMP, v2=True, ror_map=ror_map)
        validate_integrity(res, allow_unlinked_affiliations=True)
        inst_ids = {r["institution_id"] for r in res["authorships.csv"]}
        self.assertEqual(inst_ids, {"institution:ror:05a28rw58", "institution:openalex:I4210114444"})
        self.assertTrue(all(r["affiliation_status"] == "verified" for r in res["authorships.csv"]))

    def test_v5_rescue_arxiv_doi_path(self):
        paper = _observation(names=("Alice Smith", "Bob Jones"), arxiv_url="https://arxiv.org/abs/2501.00001")
        work = {
            "id": "https://openalex.org/W555",
            "display_name": paper["title"],
            "doi": "https://doi.org/10.48550/arXiv.2501.00001",
            "publication_year": 2025,
            "locations": [],
            "authorships": [
                {"raw_author_name": "Alice Smith", "author": {"id": "https://openalex.org/A1", "display_name": "Alice Smith"}},
                {"raw_author_name": "Bob Jones", "author": {"id": "https://openalex.org/A2", "display_name": "Bob Jones"}},
            ],
        }

        class MockCache:
            def get(self, url):
                if "filter=doi%3A10.48550%2Farxiv.2501.00001" in url:
                    return {"meta": {"count": 1}, "results": [work]}, {
                        "url": url, "fetched_at": STAMP, "http_status": 200, "content_sha256": "d" * 64, "raw_path": "data/raw/s.json.gz"
                    }
                if url.endswith("/W555"):
                    return work, {
                        "url": url, "fetched_at": STAMP, "http_status": 200, "content_sha256": "e" * 64, "raw_path": "data/raw/d.json.gz"
                    }
                return {"meta": {"count": 0}, "results": []}, {
                    "url": url, "fetched_at": STAMP, "http_status": 200, "content_sha256": "f" * 64, "raw_path": "data/raw/z.json.gz"
                }

        via, rescued_work, sources, audit = rescue_paper(MockCache(), paper, [], {}, fetch=True)
        self.assertEqual(via, "pass_b_arxiv_doi")
        self.assertEqual(rescued_work["id"], "https://openalex.org/W555")
        self.assertEqual(audit["status"], "matched")
        self.assertEqual(len(sources), 2)

    def test_sampling_sensitivity_calculations(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "config").mkdir()
            (root / "graph").mkdir()
            for fname, cand in [
                ("b_iccv2023_trend_350_selection.json", 2000),
                ("a_cvpr2024_350_selection.json", 2000),
                ("a_cvpr2025_350_selection.json", 2000),
                ("b_iccv2025_350_selection.json", 2000),
                ("a_cvpr2026_350_selection.json", 4000),
            ]:
                (root / "config" / fname).write_text(json.dumps({"candidate_count": cand}), encoding="utf-8")

            edges = []
            for v in ("venue:ICCV:2023:main", "venue:CVPR:2024:main", "venue:CVPR:2025:main", "venue:ICCV:2025:main", "venue:CVPR:2026:main"):
                for i in range(4):
                    pid = f"{v}:p{i}"
                    edges.append({"edge_id": f"pub:{pid}", "src": pid, "dst": v, "type": "PUBLISHED_IN", "weight": 1, "paper_ids": "[]"})
                    edges.append({"edge_id": f"au:{pid}:a1", "src": f"{v}:a1", "dst": pid, "type": "AUTHORED", "weight": 1, "paper_ids": "[]"})
                    edges.append({"edge_id": f"au:{pid}:a2", "src": f"{v}:a2", "dst": pid, "type": "AUTHORED", "weight": 1, "paper_ids": "[]"})
            with (root / "graph/edges.csv").open("w", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(edges[0].keys()))
                w.writeheader()
                w.writerows(edges)

            rows = analyze_graph(root, root / "graph", draws=5, seed=1)
            by_ed = {r["edition"]: r for r in rows}
            self.assertAlmostEqual(by_ed["ICCV 2023"]["subsample_p_min"], 0.001, places=4)
            self.assertEqual(by_ed["CVPR 2026"]["subsample_k"], 4)
            self.assertEqual(by_ed["ICCV 2023"]["subsample_k"], 2)

    def test_sampling_sensitivity_per_paper_affiliation_no_leak(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "config").mkdir()
            (root / "graph").mkdir()
            for fname, cand in [
                ("b_iccv2023_trend_350_selection.json", 2000),
                ("a_cvpr2024_350_selection.json", 2000),
                ("a_cvpr2025_350_selection.json", 2000),
                ("b_iccv2025_350_selection.json", 2000),
                ("a_cvpr2026_350_selection.json", 2000),
            ]:
                (root / "config" / fname).write_text(json.dumps({"candidate_count": cand}), encoding="utf-8")

            edges = [
                {"edge_id": "pub:p1", "src": "p1", "dst": "venue:CVPR:2024:main", "type": "PUBLISHED_IN", "weight": 1, "paper_ids": "[]"},
                {"edge_id": "pub:p2", "src": "p2", "dst": "venue:CVPR:2024:main", "type": "PUBLISHED_IN", "weight": 1, "paper_ids": "[]"},
                {"edge_id": "au:p1:a1", "src": "a1", "dst": "p1", "type": "AUTHORED", "weight": 1, "paper_ids": "[]"},
                {"edge_id": "au:p2:a1", "src": "a1", "dst": "p2", "type": "AUTHORED", "weight": 1, "paper_ids": "[]"},
                {"edge_id": "aff:a1:I1", "src": "a1", "dst": "I1", "type": "AFFILIATED_WITH", "weight": 1, "paper_ids": json.dumps(["p1"])},
                {"edge_id": "aff:a1:I2", "src": "a1", "dst": "I2", "type": "AFFILIATED_WITH", "weight": 1, "paper_ids": json.dumps(["p2"])},
            ]
            for v in ("venue:ICCV:2023:main", "venue:CVPR:2025:main", "venue:ICCV:2025:main", "venue:CVPR:2026:main"):
                edges.append({"edge_id": f"pub:{v}", "src": f"{v}:p", "dst": v, "type": "PUBLISHED_IN", "weight": 1, "paper_ids": "[]"})
                edges.append({"edge_id": f"au:{v}", "src": f"{v}:a", "dst": f"{v}:p", "type": "AUTHORED", "weight": 1, "paper_ids": "[]"})
            with (root / "graph/edges.csv").open("w", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(edges[0].keys()))
                w.writeheader()
                w.writerows(edges)

            rows = analyze_graph(root, root / "graph", draws=5, seed=1)
            cvpr24 = next(r for r in rows if r["edition"] == "CVPR 2024")
            self.assertEqual(cvpr24["obs_collab_edges"], 0)
            self.assertEqual(cvpr24["sub_collab_edges_mean"], 0.0)

    def test_freeze_unchanged_and_v5_h7_h8_receipt_contracts(self):
        from src.trend.inputs import validate_receipt
        from src.trend.v5_receipt import validate_preview_or_lock_receipt

        verify_freeze(REPO_ROOT)

        nlp_manifest = json.loads((REPO_ROOT / "data/processed/mxh_cv_trend_v5/nlp/snapshot_manifest.json").read_text("utf-8"))
        g_manifest = json.loads((REPO_ROOT / "data/processed/mxh_cv_trend_v5/graph/snapshot_manifest.json").read_text("utf-8"))
        receipt = json.loads((REPO_ROOT / "outputs/trend/v5/snapshot_check.json").read_text("utf-8"))
        metrics_cfg = json.loads((REPO_ROOT / "config/trend_metrics_v5.json").read_text("utf-8"))
        active = json.loads((REPO_ROOT / "config/active_release.json").read_text("utf-8"))

        self.assertEqual(g_manifest["h7"]["snapshot_id"], nlp_manifest["snapshot_id"])
        self.assertEqual(receipt["h7"]["snapshot_id"], nlp_manifest["snapshot_id"])
        self.assertEqual(metrics_cfg["h7_manifest"], "data/processed/mxh_cv_trend_v5/nlp/snapshot_manifest.json")
        self.assertEqual(active["releases"]["v5"]["nlp_dir"], "data/processed/mxh_cv_trend_v5/nlp")

        with (REPO_ROOT / "data/processed/mxh_cv_trend_v5/nlp/edges.csv").open(encoding="utf-8-sig") as f:
            h7_edges = {(r["src"], r["type"], r["dst"], r["evidence_ids"]) for r in csv.DictReader(f)}
        with (REPO_ROOT / "data/processed/mxh_cv_trend_v5/graph/edges.csv").open(encoding="utf-8-sig") as f:
            h8_nlp_edges = {
                (r["src"], r["type"], r["dst"], r["evidence_ids"])
                for r in csv.DictReader(f)
                if r["type"] in {"STUDIES_TASK", "USES_METHOD", "EVALUATED_ON"}
            }
        self.assertEqual(len(h7_edges), 1707)
        self.assertEqual(h8_nlp_edges, h7_edges)

        # Strict validate_receipt must reject offline preview
        if receipt.get("mode") == "offline_preview":
            with self.assertRaises(ValueError):
                validate_receipt(receipt, g_manifest, receipt["content_sha256"], "mxh_cv_trend")
            validate_preview_or_lock_receipt(receipt, g_manifest, receipt["content_sha256"], "mxh_cv_trend")
            bad = {**receipt, "locked": True}
            with self.assertRaises(ValueError):
                validate_preview_or_lock_receipt(bad, g_manifest, receipt["content_sha256"], "mxh_cv_trend")

    def test_v5_ui_shows_offline_preview_warning(self):
        import os
        from unittest.mock import patch
        from streamlit.testing.v1 import AppTest
        from app.a import data as a_data
        from app.a import ui as a_ui

        with patch.dict(os.environ, {"MXH_RELEASE": "v5"}):
            bundle = a_data.load_metrics(REPO_ROOT)
            self.assertEqual(bundle["receipt"]["mode"], "offline_preview")
            self.assertFalse(bundle["receipt"]["locked"])
            self.assertFalse(a_ui.is_locked_receipt(bundle))
            self.assertTrue(a_ui.is_locked_receipt({"receipt": {"mode": "lock", "locked": True}}))

            app = AppTest.from_file(str(REPO_ROOT / "app/Home.py"), default_timeout=60)
            app.switch_page("pages/1_Xu_huong.py").run()
            self.assertFalse(app.exception)
            warnings = [w.value for w in app.warning]
            self.assertIn(
                "Bản xem trước v5 — dữ liệu offline đã kiểm tra; chưa thực hiện double-load và recount trên Neo4j.",
                warnings,
            )


if __name__ == "__main__":
    unittest.main()
