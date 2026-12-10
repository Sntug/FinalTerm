"""Opt-in, additive CVPR2026 metadata enrichment; does not change frozen matching rules."""
from collections import Counter, defaultdict
from copy import deepcopy
import json
import re

from src.clean.normalize import openalex, orcid, ror
from src.clean.resolution import Audit, identity_conflicts, secondary_identifiers
from src.clean.text import canonical_json, evidence_id, identifier, sha256
from src.collect.contract import contract
from src.collect.openalex import assessment, comparable, matches_cvf_name

RULE = 'a-cvpr2026-metadata-supplement'
VERSION = '1.0.1'


def select_work(paper, works):
    """Require exact title and either full byline or an explicit linked version.

    Partial bylines use unique, exact per-occurrence name matches; never positions.
    Multiple eligible Work IDs are withheld, including duplicate publications.
    """
    if (paper['conference'], paper['conference_year']) != ('CVPR', 2026):
        return None
    if len(comparable(paper['title'])) < 16:
        return None
    eligible = {}
    for work in works:
        if not re.fullmatch(r'https://openalex.org/W\d+', work.get('id') or ''):
            continue
        year = work.get('publication_year')
        if type(year) is not int or abs(year - 2026) > 1:
            continue
        check = assessment(paper, work)
        full = check['ordered_authors_equal'] and len(paper['authors']) >= 2
        if not check['title_equal'] or not (full or check['version_link']):
            continue
        alignment = {}
        for order, author in enumerate(paper['authors'], 1):
            matches = [i for i, observed in enumerate(work.get('authorships', []))
                       if matches_cvf_name(author, observed.get('raw_author_name') or
                                           (observed.get('author') or {}).get('display_name') or '')]
            if len(matches) == 1:
                alignment[order] = matches[0]
        repeated = {i for i, n in Counter(alignment.values()).items() if n > 1}
        alignment = {order: i for order, i in alignment.items() if i not in repeated}
        if not alignment:
            continue
        eligible[work['id']] = dict(work=work, alignment=alignment,
                                   basis='exact_title_full_byline' if full else
                                   'explicit_version_link_partial_byline')
    return next(iter(eligible.values())) if len(eligible) == 1 else None


class SupplementAudit(Audit):
    """Reuse v2 alias/node shapes with a separate rule identity and actual changes."""
    def __init__(self, records, snapshot, stamp):
        super().__init__(records, snapshot, stamp)
        self.aliases = {(r['entity_type'], r['source'], r['external_id']): r
                        for r in records['alias_map.csv']}
        self.nodes = {r['id']: r for r in records['nodes.csv']}

    def evidence(self, paper, sid, path, value=None):
        source = self.sources[sid]
        row = dict.fromkeys(contract()['files']['evidence.jsonl']['fields'])
        row.update(evidence_kind='metadata', paper_id=paper['paper_id'], source_record_id=sid,
                   source_url=source['url'], field_path=path, evidence_text=value,
                   rule_id=RULE, rule_version=VERSION, captured_at=source['fetched_at'],
                   supporting_evidence_ids=[], owner=paper['owner'])
        row['evidence_id'] = evidence_id(row)
        self.records['evidence.jsonl'].append(row)
        return row['evidence_id']

    def decision(self, paper, entity, inputs, outputs, evidence, reason, aid=None):
        did = identifier('decision', RULE, VERSION, self.snapshot, entity,
                         canonical_json(inputs), canonical_json(outputs),
                         canonical_json(sorted(evidence)), aid or '')
        row = dict(decision_id=did, action='link', entity_type=entity, input_ids=inputs,
                   output_ids=outputs, affected_paper_ids=[paper['paper_id']],
                   affected_authorship_ids=[aid] if aid else [], changes=[], reason=reason,
                   evidence_ids=sorted(set(evidence)), proposed_by=paper['owner'],
                   reviewed_by=RULE + '-' + VERSION, review_mode='rule',
                   decided_at=self.decided_at, snapshot_before=self.snapshot,
                   reverts_decision_id=None)
        self.records['merge_log.jsonl'].append(row)
        return row

    def node(self, paper, entity, cid, name, sid, properties):
        if cid not in self.nodes:
            return super().node(paper, entity, cid, name, sid, properties)
        node = self.nodes[cid]
        node['source_record_ids'] = sorted(set(node['source_record_ids'] + [sid]))
        props = node['properties_json']
        props['aliases'] = sorted(set(props.get('aliases', []) + [name]))
        for k, v in properties.items():
            if props.get(k) is None and v is not None:
                props[k] = v


def coverage(records):
    rows = records['authorships.csv']
    return dict(papers_with_author=len({r['paper_id'] for r in rows if r['author_id']}),
                papers_with_affiliation=len({r['paper_id'] for r in rows if r['institution_id']}),
                resolved_authorships=len({r['authorship_id'] for r in rows if r['author_id']}),
                affiliated_authorships=len({r['authorship_id'] for r in rows if r['institution_id']}))


def apply_supplement(original, observations, context_works, snapshot, stamp):
    """Add verified missing identities/affiliations, preserving every existing link.

    Observations contain the actual Work response bytes and a bound source_record.
    context_works supplies existing matched Works for cross-paper collision checks.
    Returns new v2 tables and an audit summary; no filesystem or network writes.
    """
    records = deepcopy(original)
    papers = {p['paper_id']: p for p in records['papers.jsonl']}
    grouped = defaultdict(list)
    for observation in observations:
        source, work, body = (observation[k] for k in ('source_record', 'work', 'body'))
        pid = observation['paper_id']
        url = 'https://api.openalex.org/works/' + (work.get('id') or '').rsplit('/', 1)[-1]
        if (pid not in papers or source['paper_id'] != pid or source['source'] != 'OpenAlex'
                or source['source_kind'] != 'work_detail' or source['url'] != url
                or source['source_id'] != url or source['http_status'] != 200
                or sha256(body) != source['content_sha256'] or json.loads(body) != work
                or source['source_record_id'] != identifier('source:openalex', url, sha256(body))):
            raise ValueError('Work response/source/Paper binding mismatch')
        grouped[pid].append(observation)
    chosen, withheld = {}, []
    claimed = defaultdict(set)
    for p in papers.values():
        if p['openalex_id']:
            claimed[p['openalex_id']].add(p['paper_id'])
    for pid, group in grouped.items():
        latest = {}
        for observation in group:
            wid = observation['work']['id']
            if wid not in latest or observation['source_record']['fetched_at'] > latest[wid]['source_record']['fetched_at']:
                latest[wid] = observation
        group = list(latest.values())
        match = select_work(papers[pid], [o['work'] for o in group])
        if match is None:
            withheld.append(dict(paper_id=pid, reason='no_unique_corroborated_work'))
            continue
        wid = match['work']['id']
        if papers[pid]['openalex_id'] not in (None, wid):
            withheld.append(dict(paper_id=pid, reason='existing_work_id_disagrees'))
            continue
        chosen[pid] = {**match, 'observation': max(
            (o for o in group if o['work']['id'] == wid),
            key=lambda o: o['source_record']['fetched_at'])}
        claimed[wid].add(pid)
    for pid in list(chosen):
        if len(claimed[chosen[pid]['work']['id']]) > 1:
            withheld.append(dict(paper_id=pid, reason='work_id_claimed_by_multiple_papers'))
            del chosen[pid]
    # Historical and refreshed observations both constrain strong identifier consistency.
    all_works = {**{'historical:' + pid: w for pid, w in context_works.items()},
                 **{'selected:' + pid: c['work'] for pid, c in chosen.items()}}
    bad_authors, bad_institutions = identity_conflicts(all_works)
    orcid_ids, ror_ids, bad_orcids, bad_rors = secondary_identifiers(all_works)
    sources = {s['source_record_id']: s for s in records['source_records.jsonl']}
    for chosen_work in chosen.values():
        source = chosen_work['observation']['source_record']
        sid = source['source_record_id']
        if sid in sources and sources[sid] != source:
            immutable = ('paper_id', 'source', 'source_kind', 'url', 'content_sha256')
            if any(sources[sid][k] != source[k] for k in immutable):
                raise ValueError('Source ID collision')
            chosen_work['observation'] = {**chosen_work['observation'], 'source_record': sources[sid]}
        if sid not in sources:
            records['source_records.jsonl'].append(deepcopy(source))
            sources[sid] = source
    audit = SupplementAudit(records, snapshot, stamp)
    groups = defaultdict(list)
    for row in records['authorships.csv']:
        groups[row['authorship_id']].append(row)
    changes, matched = [], []
    for pid, choice in chosen.items():
        paper, work = papers[pid], choice['work']
        sid = choice['observation']['source_record']['source_record_id']
        cvf_sid = paper['representative_source_record_id']
        we = audit.evidence(paper, sid, 'json:id', work['id'])
        ce = audit.evidence(paper, cvf_sid, 'html:meta[name=citation_title]@content', paper['title'])
        if not paper['openalex_id']:
            before = {k: paper[k] for k in ('openalex_id', 'openalex_status')}
            paper.update(openalex_id=work['id'], openalex_status='matched')
            decision = audit.decision(paper, 'Paper', [pid, work['id']], [pid], [we, ce],
                                      'Opt-in Work match: ' + choice['basis'] + '; CVF byline preserved.')
            decision['changes'] = [dict(table='papers.jsonl', record_key={'paper_id': pid},
                                        field=k, before=v, after=paper[k]) for k, v in before.items()]
            records['field_provenance.csv'].append(dict(paper_id=pid, field_name='openalex_id',
                source_record_id=sid, field_path='json:id', selection_rule=RULE + '-' + VERSION,
                validation_status='auto_verified', reviewed_by=None,
                selected_at=sources[sid]['fetched_at'], candidate_source_record_ids=[sid]))
            audit.alias(paper, 'Paper', 'OpenAlex', work['id'], pid, [we, ce])
        matched.append(dict(paper_id=pid, work_id=work['id'], basis=choice['basis'],
                            matched_cvf_occurrences=len(choice['alignment']),
                            cvf_authors=len(paper['authors']), source_record_id=sid))
        for order, index in choice['alignment'].items():
            author = paper['authors'][order - 1]
            aid = author['authorship_id']
            old = groups[aid]
            if any(r['institution_id'] for r in old):
                continue
            observed = work['authorships'][index]
            profile = observed.get('author') or {}
            external = openalex(profile.get('id'), 'A')
            oid, raw_oid = orcid(profile.get('orcid')), orcid(observed.get('raw_orcid'))
            canonical_external = external or orcid_ids.get(raw_oid)
            problem = None
            if canonical_external in bad_authors or (oid or raw_oid) in bad_orcids:
                problem = 'conflicting_author_identifier'
            elif profile.get('display_name') and not matches_cvf_name(author, profile['display_name']):
                problem = 'profile_name_disagrees_with_cvf'
            elif observed.get('raw_orcid') and (not raw_oid or (oid and raw_oid != oid)):
                problem = 'raw_orcid_conflict'
            elif not external and not raw_oid:
                problem = 'no_corroborated_global_author_id'
            if problem:
                withheld.append(dict(paper_id=pid, authorship_id=aid, reason=problem))
                continue
            cid = ('author:openalex:' + canonical_external.rsplit('/', 1)[-1]
                   if canonical_external else 'author:orcid:' + raw_oid)
            if any(r['author_id'] not in (None, cid) for r in old):
                withheld.append(dict(paper_id=pid, authorship_id=aid, reason='existing_author_id_disagrees'))
                continue
            observed_orcids = {v for v in (oid, raw_oid) if v}
            existing_orcids = {a['external_id'] for a in records['alias_map.csv']
                               if a['entity_type'] == 'Author' and a['source'] == 'ORCID'
                               and a['canonical_id'] == cid}
            node_orcid = audit.nodes.get(cid, {}).get('properties_json', {}).get('orcid')
            if node_orcid:
                existing_orcids.add(node_orcid)
            wrong_alias = any(audit.aliases.get(('Author', 'ORCID', v), {}).get('canonical_id', cid) != cid
                              for v in observed_orcids)
            if wrong_alias or (observed_orcids and existing_orcids and observed_orcids != existing_orcids):
                withheld.append(dict(paper_id=pid, authorship_id=aid, reason='existing_author_orcid_disagrees'))
                continue
            ev = audit.evidence(paper, sid, f'json:authorships[{index}]', canonical_json(observed))
            cv = audit.evidence(paper, cvf_sid, 'html:meta[name=citation_author]@content[]', author['name_raw'])
            row = deepcopy(old[0])
            if not row['author_id']:
                row.update(author_id=cid, identity_status='resolved', identity_source_record_id=sid)
            raw_strings = set(observed.get('raw_affiliation_strings') or [])
            raw_strings.update(a['raw_affiliation_string'] for a in observed.get('affiliations') or []
                               if a.get('raw_affiliation_string'))
            institutions, seen = [], set()
            for pos, inst in enumerate(observed.get('institutions') or []):
                iid, rid = openalex(inst.get('id'), 'I'), ror(inst.get('ror'))
                canonical_iid = iid or ror_ids.get(rid)
                name = inst.get('display_name')
                if (canonical_iid in bad_institutions or rid in bad_rors
                        or not canonical_iid and not rid or not name
                        or name.casefold() in ('unknown', 'none', 'nan')):
                    continue
                icid = ('institution:openalex:' + canonical_iid.rsplit('/', 1)[-1]
                        if canonical_iid else 'institution:ror:' + rid)
                if icid in seen:
                    continue
                existing = audit.nodes.get(icid, {}).get('properties_json', {})
                existing_rors = {a['external_id'] for a in records['alias_map.csv']
                                 if a['entity_type'] == 'Institution' and a['source'] == 'ROR'
                                 and a['canonical_id'] == icid}
                if existing.get('ror'):
                    existing_rors.add(existing['ror'])
                if rid and (existing_rors and existing_rors != {rid} or
                            audit.aliases.get(('Institution', 'ROR', rid), {}).get('canonical_id', icid) != icid):
                    withheld.append(dict(paper_id=pid, authorship_id=aid, reason='existing_institution_ror_disagrees'))
                    continue
                if existing.get('country_code') and inst.get('country_code') not in (None, existing['country_code']):
                    continue
                seen.add(icid)
                ie = audit.evidence(paper, sid, f'json:authorships[{index}].institutions[{pos}]', canonical_json(inst))
                if iid:
                    audit.alias(paper, 'Institution', 'OpenAlex', iid, icid, [ie])
                if rid:
                    audit.alias(paper, 'Institution', 'ROR', rid, icid, [ie])
                audit.node(paper, 'Institution', icid, name, sid,
                           {'openalex_id': iid, 'ror': rid, 'country_code': inst.get('country_code')})
                raw = [a['raw_affiliation_string'] for a in observed.get('affiliations') or []
                       if iid and iid in (a.get('institution_ids') or []) and a.get('raw_affiliation_string')]
                raw_strings.difference_update(raw)
                institutions.append({**row, 'institution_id': icid, 'affiliation_status': 'verified',
                                     'affiliation_source_record_id': sid,
                                     'affiliation_raw': canonical_json(raw) if raw else None})
            if external:
                audit.alias(paper, 'Author', 'OpenAlex', external, cid, [ev, cv])
            if oid or raw_oid:
                audit.alias(paper, 'Author', 'ORCID', oid or raw_oid, cid, [ev, cv])
            audit.node(paper, 'Author', cid, author['name'], sid, {'openalex_id': external, 'orcid': oid or raw_oid})
            if raw_strings:
                institutions.append({**row, 'institution_id': None, 'affiliation_status': 'needs_review',
                                     'affiliation_source_record_id': sid,
                                     'affiliation_raw': canonical_json(sorted(raw_strings))})
            elif not institutions:
                row.update(affiliation_source_record_id=sid, affiliation_status='missing_in_source')
            after = institutions or [row]
            if after == old:
                continue
            decision = audit.decision(paper, 'Author', [aid], [cid], [ev, cv],
                'Unique CVF occurrence matched to the verified Work author index; only missing metadata added; '
                + choice['basis'] + '; affiliations belong to this Work version.', aid)
            for item in after:
                item['decision_ids'] = sorted(set(item['decision_ids'] + [decision['decision_id']]))
            decision['changes'] = [dict(table='authorships.csv', record_key={'authorship_id': aid},
                                        field='$rows', before=deepcopy(old), after=deepcopy(after))]
            groups[aid] = after
            changes.append(dict(paper_id=pid, authorship_id=aid,
                old_author_id=old[0]['author_id'], author_id=cid,
                old_institution_ids=sorted({r['institution_id'] for r in old if r['institution_id']}),
                institution_ids=sorted({r['institution_id'] for r in after if r['institution_id']}),
                work_author_index=index, source_record_id=sid, decision_id=decision['decision_id']))
    records['authorships.csv'] = [r for rows in groups.values() for r in rows]
    records['nodes.csv'] = list(audit.nodes.values())
    for name in ('evidence.jsonl',):
        pk = contract()['files'][name]['logical_unique_key'][0]
        unique = {}
        for row in records[name]:
            if row[pk] in unique and unique[row[pk]] != row:
                raise ValueError('Conflicting evidence key')
            unique[row[pk]] = row
        records[name] = list(unique.values())
    before, after = coverage(original), coverage(records)
    report = {**{k + '_before': v for k, v in before.items()},
              **{k + '_after': v for k, v in after.items()},
              'selected_works': matched, 'authorship_changes': changes, 'withheld': withheld,
              'identity_links_added': sum(c['old_author_id'] is None for c in changes),
              'affiliation_groups_added': sum(bool(c['institution_ids']) for c in changes),
              'automatic_name_only_merges': 0, 'text_versions_changed': False,
              'graph_rebuild_required': bool(changes)}
    return records, report


def export_snapshot(root, source_manifest_path, observations_path, output_dir, verify=False):
    """Export/replay a new metadata snapshot using the resumable fetch checkpoint."""
    import gzip
    from pathlib import Path
    from src.clean.verify import validate_integrity
    from src.collect.common import within, now_utc, record_bytes, json_bytes, publish
    from src.collect.pilot import snapshot_payload
    from src.nlp.validation import read_manifest, verify_graph_contract

    root = Path(root).resolve()
    source_path = within(root, source_manifest_path)
    directory = within(root, output_dir)
    corpus = within(root, 'data/processed/cvpr2026')
    if (not directory.is_relative_to(corpus) or directory == source_path.parent
            or source_path.is_relative_to(directory)):
        raise ValueError('Metadata output must be a new CVPR2026 snapshot directory')
    source, original = read_manifest(root, source_manifest_path, contract()['files'])
    if len(original['papers.jsonl']) != 350 or any(
            (p['conference'], p['conference_year']) != ('CVPR', 2026)
            for p in original['papers.jsonl']):
        raise ValueError('Expected the locked 350-paper CVPR2026 cohort')
    checkpoint = json.loads(within(root, observations_path).read_text(encoding='utf-8'))
    if not checkpoint.get('fetch_complete'):
        raise ValueError('Finish/resume the metadata fetch before publishing')
    raw_cache = {}
    def raw(source_record):
        path = source_record['raw_path']
        if path not in raw_cache:
            raw_cache[path] = gzip.decompress(within(root, path).read_bytes())
        body = raw_cache[path]
        if sha256(body) != source_record['content_sha256']:
            raise ValueError('Raw response hash differs: ' + path)
        return body
    sources = {s['source_record_id']: s for s in original['source_records.jsonl']}
    provenance = {(p['paper_id'], p['field_name']): p for p in original['field_provenance.csv']}
    context = {}
    for paper in original['papers.jsonl']:
        if paper['openalex_status'] == 'matched':
            sid = provenance[paper['paper_id'], 'openalex_id']['source_record_id']
            context[paper['paper_id']] = json.loads(raw(sources[sid]))
    observations = []
    for item in checkpoint['detail'].values():
        body = raw(item['source_record'])
        observations.append(dict(paper_id=item['paper_id'], source_record=item['source_record'],
                                 body=body, work=json.loads(body)))
    destination = directory / 'snapshot_manifest.json'
    stamp = json.loads(destination.read_text(encoding='utf-8'))['created_at'] if destination.exists() else now_utc()
    records, report = apply_supplement(original, observations, context, source['snapshot_id'], stamp)
    validate_integrity(records)
    old_papers = {p['paper_id']: p for p in original['papers.jsonl']}
    for paper in records['papers.jsonl']:
        old = old_papers[paper['paper_id']]
        for field in ('authors', 'title', 'abstract', 'title_text_version_id', 'abstract_text_version_id', 'doi'):
            if paper[field] != old[field]:
                raise ValueError('Frozen CVF content changed: ' + field)
    if records['text_versions.jsonl'] != original['text_versions.jsonl']:
        raise ValueError('Frozen text versions changed')
    spec = contract()
    files, entries, contents = {}, [], {}
    source_entries = {Path(e['path']).name: e for e in source['files']}
    for name, rows in records.items():
        content = record_bytes(name, spec['files'][name]['fields'], rows)
        contents[name] = content
        old_entry = source_entries[name]
        if content == within(root, old_entry['path']).read_bytes():
            entries.append(deepcopy(old_entry))
        else:
            relative = (directory / name).relative_to(root).as_posix()
            files[directory / name] = content
            entries.append(dict(path=relative, sha256=sha256(content), record_count=len(rows),
                                role=spec['files'][name]['stage']))
    manifest = dict(project_id=source['project_id'], schema_version=source['schema_version'],
        code_version='cvpr2026-metadata-supplement-' + VERSION, created_at=stamp,
        source_snapshot_id=source['snapshot_id'], normalization_version=source['normalization_version'],
        parser_versions=source['parser_versions'], rule_versions={**source['rule_versions'], RULE: VERSION},
        dictionary_versions=source['dictionary_versions'],
        applied_decision_ids=[d['decision_id'] for d in records['merge_log.jsonl']],
        graph_ready=False, node_count=None, edge_count=None, files=entries)
    manifest['snapshot_id'] = 'snapshot:v2:' + sha256(canonical_json(snapshot_payload(manifest)).encode())
    contract_check = verify_graph_contract(root, manifest, contents)
    report.update(snapshot_id=manifest['snapshot_id'], source_snapshot_id=source['snapshot_id'],
        papers=350, metadata_profile=RULE + '-' + VERSION, existing_links_preserved=True,
        CVF_text_and_byline_preserved=True, conference_DOI_preserved=True,
        source_manifest=source_manifest_path, source_manifest_sha256=sha256(source_path.read_bytes()),
        observations_sha256=sha256(within(root, observations_path).read_bytes()),
        fetched_work_observations=len(observations), network_requests=checkpoint.get('network_requests_last_run'),
        fetch_errors=checkpoint.get('errors', []), contract_validation=contract_check,
        limitation='Automatic evidence-backed metadata, not a measured human identity precision. '
                   'Linked preprint affiliations describe that Work version. Historical review rows remain; '
                   'graph and SNA are not rebuilt here.', B_adjudication_used=False, NLP_changed=False)
    files[directory / 'supplement_summary.json'] = json_bytes(report)
    files[directory / 'authorship_changes.jsonl'] = b''.join(
        (canonical_json(r) + '\n').encode('utf-8') for r in report['authorship_changes'])
    files[directory / 'remaining_metadata.jsonl'] = b''.join(
        (canonical_json(r) + '\n').encode('utf-8') for r in report['withheld'])
    for name in ('papers.jsonl', 'paper_registry.csv'):
        files[directory / 'paper_snapshots/current' / name] = contents[name]
    files[directory / 'paper_snapshots/current/snapshot_manifest.json'] = json_bytes(manifest)
    files[destination] = json_bytes(manifest)
    if verify:
        for path, content in files.items():
            if not path.exists() or path.read_bytes() != content:
                raise ValueError('Supplement differs from replay: ' + str(path.relative_to(root)))
        report['deterministic_replay'] = True
    else:
        publish(files)
    return report


def main():
    import argparse
    from src.collect.common import REPO_ROOT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', default=REPO_ROOT)
    parser.add_argument('--source-manifest', default='data/processed/cvpr2026/h5/snapshot_manifest.json')
    parser.add_argument('--observations', required=True, help='Completed metadata fetch checkpoint, relative to root')
    parser.add_argument('--output-dir', default='data/processed/cvpr2026/h5_metadata_v2')
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    result = export_snapshot(args.root, args.source_manifest, args.observations, args.output_dir, args.verify)
    concise = {k: v for k, v in result.items() if k not in ('selected_works', 'authorship_changes', 'withheld')}
    print(json.dumps(concise, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
