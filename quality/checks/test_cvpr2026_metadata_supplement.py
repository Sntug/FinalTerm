"""Safety checks for an opt-in metadata supplement; frozen collectors stay strict."""
from copy import deepcopy
import hashlib,json,unittest
from src.collect.export import export_records
from src.clean.verify import validate_integrity
from src.clean.text import identifier
from test_a3_clean import observation,source,institution
try:
 from src.metadata.cvpr2026_supplement import select_work,apply_supplement
except ImportError:
 select_work=apply_supplement=None
STAMP='2026-12-10T00:00:00Z'
def fixture(names=('Alice Smith','Bob Jones')):
 p=observation(pid='cvf:CVPR2026:fixture',names=names);p.update(conference_year=2026,venue_id='venue:CVPR2026',title='Robust Geometric Learning for Visual Understanding',cvf_url='https://openaccess.thecvf.com/content/CVPR2026/html/fixture_paper.html',arxiv_url='https://arxiv.org/abs/2601.12345',publication_date='2026-06',citation_publication_date_raw='2026')
 p['title_raw']=p['title'];s=source(p['source_record_id'],p['paper_id']);s['url']=p['cvf_url'];listing=source('source:listing',None);records=export_records([p],[s,listing],listing)
 w=dict(id='https://openalex.org/W123',display_name=p['title'],publication_year=2026,doi=None,locations=[],authorships=[dict(raw_author_name=n,author=dict(id=f'https://openalex.org/A{i}',display_name=n,orcid=None),institutions=[institution()],raw_affiliation_strings=[],affiliations=[]) for i,n in enumerate(names,1)])
 return records,w

def obs(records,w):
 p=records['papers.jsonl'][0];body=json.dumps(w).encode();url='https://api.openalex.org/works/'+w['id'].rsplit('/',1)[-1];s=source(identifier('source:openalex',url,hashlib.sha256(body).hexdigest()),p['paper_id'],'OpenAlex');s.update(url=url,source_id=url,content_sha256=hashlib.sha256(body).hexdigest());return dict(paper_id=p['paper_id'],work=w,source_record=s,body=body)

class SupplementTests(unittest.TestCase):
 def setUp(self):self.assertIsNotNone(select_work,'metadata supplement is not implemented')
 def test_exact_full_byline_can_link_without_venue_or_version_but_not_near_title(self):
  r,w=fixture();picked=select_work(r['papers.jsonl'][0],[w]);self.assertEqual(picked['work']['id'],w['id']);self.assertEqual(picked['basis'],'exact_title_full_byline')
  w['display_name']+=' Extended';self.assertIsNone(select_work(r['papers.jsonl'][0],[w]))
 def test_ambiguous_work_or_wrong_year_is_withheld(self):
  r,w=fixture();other=deepcopy(w);other['id']='https://openalex.org/W999';self.assertIsNone(select_work(r['papers.jsonl'][0],[w,other]));w['publication_year']=2022;self.assertIsNone(select_work(r['papers.jsonl'][0],[w]))
 def test_partial_reordered_byline_requires_direct_version_link_and_unique_names(self):
  r,w=fixture();w['authorships']=list(reversed(w['authorships']))[:1];self.assertIsNone(select_work(r['papers.jsonl'][0],[w]));w['locations']=[{'landing_page_url':'https://arxiv.org/abs/2601.12345','pdf_url':None,'source':None}];p=select_work(r['papers.jsonl'][0],[w]);self.assertEqual(p['alignment'],{2:0});self.assertEqual(p['basis'],'explicit_version_link_partial_byline')
  w['authorships']*=2;self.assertIsNone(select_work(r['papers.jsonl'][0],[w]))
 def test_fill_exact_identifiers_preserves_cvf_text_and_author_order(self):
  r,w=fixture();before=deepcopy(r);new,report=apply_supplement(r,[obs(r,w)],{},'snapshot:base',STAMP);validate_integrity(new)
  self.assertEqual(new['papers.jsonl'][0]['authors'],before['papers.jsonl'][0]['authors']);self.assertEqual(new['text_versions.jsonl'],before['text_versions.jsonl']);self.assertTrue(all(a['identity_status']=='resolved' for a in new['authorships.csv']));self.assertEqual({a['institution_id'] for a in new['authorships.csv']},{'institution:openalex:I1'});self.assertEqual(r,before);self.assertEqual(report['papers_with_author_after'],1)
 def test_partial_link_only_updates_matching_occurrence(self):
  r,w=fixture();w['authorships']=list(reversed(w['authorships']))[:1];w['locations']=[{'landing_page_url':'https://arxiv.org/abs/2601.12345','pdf_url':None,'source':None}];new,_=apply_supplement(r,[obs(r,w)],{},'snapshot:base',STAMP);validate_integrity(new);by={a['author_order']:a for a in new['authorships.csv']};self.assertIsNone(by[1]['author_id']);self.assertEqual(by[2]['author_id'],'author:openalex:A2')
 def test_conflicting_or_repeated_ids_are_not_linked(self):
  r,w=fixture();w['authorships'][1]['author']['id']=w['authorships'][0]['author']['id'];new,_=apply_supplement(r,[obs(r,w)],{},'snapshot:base',STAMP);self.assertTrue(all(a['author_id'] is None for a in new['authorships.csv']))
 def test_profile_disagreement_is_not_a_name_only_merge(self):
  r,w=fixture();w['authorships'][0]['author']['display_name']='Different Person';new,_=apply_supplement(r,[obs(r,w)],{},'snapshot:base',STAMP);self.assertIsNone(next(a for a in new['authorships.csv'] if a['author_order']==1)['author_id'])
 def test_existing_resolved_identity_and_affiliation_are_not_overwritten(self):
  r,w=fixture();first,_=apply_supplement(r,[obs(r,w)],{},'snapshot:base',STAMP);changed=deepcopy(w);changed['authorships'][0]['author']['id']='https://openalex.org/A999';new,_=apply_supplement(first,[obs(first,changed)],{},'snapshot:base2',STAMP);self.assertEqual(new['authorships.csv'],first['authorships.csv'])
 def test_raw_binding_and_paper_binding_are_required(self):
  r,w=fixture();o=obs(r,w);o['work']['publication_year']=2025
  with self.assertRaises(ValueError):apply_supplement(r,[o],{},'snapshot:base',STAMP)
  o=obs(r,w);o['source_record']['paper_id']='cvf:CVPR2026:other'
  with self.assertRaises(ValueError):apply_supplement(r,[o],{},'snapshot:base',STAMP)
 def test_latest_response_and_evidence_are_bound_to_same_work_bytes(self):
  r,w=fixture();old=obs(r,w);old['source_record']['fetched_at']='2026-12-09T00:00:00Z';updated=deepcopy(w);updated['authorships'][0]['author']['id']='https://openalex.org/A88';fresh=obs(r,updated);fresh['source_record']['fetched_at']='2026-12-10T00:00:00Z';new,_=apply_supplement(r,[fresh,old],{},'snapshot:base',STAMP);self.assertEqual(next(a for a in new['authorships.csv'] if a['author_order']==1)['author_id'],'author:openalex:A88')
 def test_unmapped_affiliation_strings_are_retained_with_their_source(self):
  r,w=fixture()
  for a in w['authorships']:a['institutions']=[];a['raw_affiliation_strings']=['Unmapped Research Laboratory']
  o=obs(r,w);new,_=apply_supplement(r,[o],{},'snapshot:base',STAMP)
  self.assertTrue(all(a['affiliation_raw']=='["Unmapped Research Laboratory"]' and a['affiliation_status']=='needs_review' and a['affiliation_source_record_id']==o['source_record']['source_record_id'] for a in new['authorships.csv']))
 def test_authorship_decision_after_rows_match_actual_output(self):
  r,w=fixture();new,_=apply_supplement(r,[obs(r,w)],{},'snapshot:base',STAMP)
  for d in new['merge_log.jsonl']:
   for c in d['changes']:
    if c['table']=='authorships.csv':self.assertEqual(c['after'],[a for a in new['authorships.csv'] if a['authorship_id']==c['record_key']['authorship_id']])
 def test_equivalent_refetch_reuses_immutable_source_record(self):
  r,w=fixture();first,_=apply_supplement(r,[obs(r,w)],{},'snapshot:base',STAMP);o=obs(first,w);o['source_record']['fetched_at']='2026-12-11T00:00:00Z';o['source_record']['raw_path']='data/raw/new_response.json.gz';new,_=apply_supplement(first,[o],{},'snapshot:base2',STAMP);self.assertEqual(new['source_records.jsonl'],first['source_records.jsonl'])
 def test_export_cannot_overwrite_input_snapshot(self):
  import tempfile
  from pathlib import Path
  import src.metadata.cvpr2026_supplement as module
  export=getattr(module,'export_snapshot',None);self.assertIsNotNone(export,'snapshot exporter is not implemented')
  with tempfile.TemporaryDirectory() as d:
   with self.assertRaises(ValueError):export(Path(d),'data/processed/cvpr2026/h5/snapshot_manifest.json','observations.json','data/processed/cvpr2026/h5')
   with self.assertRaises(ValueError):export(Path(d),'data/processed/cvpr2026/h5/snapshot_manifest.json','observations.json','../escape')
 def test_historical_orcid_conflict_is_withheld_even_with_empty_context(self):
  r,w=fixture();w['authorships'][0]['author']['orcid']='https://orcid.org/0000-0002-1825-0097'
  for a in w['authorships']:a['institutions']=[]
  first,_=apply_supplement(r,[obs(r,w)],{},'snapshot:base',STAMP)
  changed=deepcopy(w);changed['authorships'][0]['author']['orcid']='https://orcid.org/0000-0001-5109-3700';changed['authorships'][0]['institutions']=[institution()]
  for context in ({}, {first['papers.jsonl'][0]['paper_id']:w}):
   with self.subTest(context_present=bool(context)):
    new,report=apply_supplement(first,[obs(first,changed)],context,'snapshot:base2',STAMP);self.assertEqual([a for a in new['authorships.csv'] if a['author_order']==1],[a for a in first['authorships.csv'] if a['author_order']==1]);self.assertFalse(any(a['source']=='ORCID' and a['external_id']=='0000-0001-5109-3700' for a in new['alias_map.csv']))
 def test_existing_author_new_unmapped_affiliation_is_not_lost(self):
  r,w=fixture()
  for a in w['authorships']:a['institutions']=[]
  first,_=apply_supplement(r,[obs(r,w)],{},'snapshot:base',STAMP);changed=deepcopy(w)
  for a in changed['authorships']:a['raw_affiliation_strings']=['New Laboratory']
  new,report=apply_supplement(first,[obs(first,changed)],{},'snapshot:base2',STAMP);self.assertTrue(all(a['affiliation_status']=='needs_review' and a['affiliation_raw']=='["New Laboratory"]' for a in new['authorships.csv']));self.assertEqual(report['identity_links_added'],0)
 def test_no_institution_is_inferred_from_profile_or_other_paper(self):
  r,w=fixture()
  for a in w['authorships']:a['institutions']=[]
  new,_=apply_supplement(r,[obs(r,w)],{},'snapshot:base',STAMP);self.assertTrue(all(a['institution_id'] is None for a in new['authorships.csv']))

if __name__=='__main__':unittest.main()
