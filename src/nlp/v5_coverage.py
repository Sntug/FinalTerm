"""Isolated v5 title/abstract extraction; no annotation reads, network calls or release writes."""
from copy import deepcopy
from functools import lru_cache
import re

from .v4_experimental import V4Extractor, _is_locally_introduced_by_instrument, _PRE_NEG_RE, _POST_NEG_RE

VERSION = 'h7-v5-dev-1.0.0'
RELATIONS = {'Task': 'STUDIES_TASK', 'Method': 'USES_METHOD', 'Dataset': 'EVALUATED_ON'}
_BACKGROUND = re.compile(r'\b(?:current|recent|previous|prior|existing|traditional|conventional|other)\s+(?:methods?|approaches?|models?|works?|techniques?)\b', re.I)
_COMPARISON = re.compile(r'\b(?:alternative\s+to|on\s+par\s+with|compared\s+(?:against|to|with)|outperform\w*|superior\s+to|inspired\s+by)\b', re.I)
_TARGET = re.compile(r'\b(?:benchmark\w*|audit\w*|attack\w*|watermark\w*|unlearn\w*|poison\w*|jailbreak\w*|probe|probing|analy[sz]\w*|survey\w*)\b', re.I)
_OWN = re.compile(r'\b(?:we|our|proposed|this\s+(?:paper|work|study))\b', re.I)
_DESIGN = re.compile(r'\b(?:propos\w*|present\w*|introduc\w*|develop\w*|design\w*|formulat\w*|explor\w*|maintain\w*|build|built|integrat\w*|adopt\w*|utiliz\w*|employ\w*|leverag\w*|use|uses|used|using|incorporat\w*|rely\s+on)\b', re.I)
_EVAL = re.compile(r'\b(?:evaluat\w*|test(?:ed|ing|s)?|benchmark(?:ed|ing|s)?|assess\w*|experiments?|experimental\s+results|results)\b', re.I)
_TRAIN = re.compile(r'\b(?:pre[- ]?train\w*|train(?:ed|ing|s)?|fine[- ]?tun\w*)\b', re.I)
_RESULT = re.compile(r'\b(?:experiments?|experimental\s+results|empirical\s+evidence|outperform\w*|achiev\w*|state.of.the.art|performance\s+gains?|accuracy|AUC|Rank-1)\b', re.I)


def canonical_entity_id(entity_id, context=''):
    if entity_id == 'dataset:imagenet-1k':
        return 'dataset:imagenet'
    if entity_id in ('dataset:coco-2014', 'dataset:coco-2017') and re.search(
            r'object\s+detection|caption\w*', context, re.I):
        return 'dataset:coco'
    return entity_id


class V5Extractor(V4Extractor):
    """Preserve v4 meaning checks while adding opt-in span/context rules."""
    def __init__(self, dictionary, model='blank'):
        self.target_dictionary_version = dictionary.get('version')
        compatibility = deepcopy(dictionary)
        # Existing version switches control v4 safety gates, not output provenance.
        compatibility['version'] = 'v4'
        super().__init__(compatibility, model)

    @lru_cache(maxsize=256)
    def _raw_mentions(self, text):
        return tuple(super().mentions(text))

    def mentions(self, text):
        matches = self._raw_mentions(text)
        for span, entity in matches:
            if any(other['label'] == entity['label'] and other['id'] != entity['id']
                   and bigger.start_char <= span.start_char and bigger.end_char >= span.end_char
                   and len(bigger.text) > len(span.text) for bigger, other in matches):
                continue
            yield span, entity

    def meaning_error(self, mention, entity, paper_context=None):
        reason = super().meaning_error(mention, entity, paper_context)
        if reason:
            return reason
        for bigger, other in self.mentions(mention.doc.text):
            if (other['label'] == entity['label'] and other['id'] != entity['id']
                    and bigger.start_char <= mention.start_char and bigger.end_char >= mention.end_char
                    and len(bigger.text) > len(mention.text)):
                return 'subsumed_by_specific_entity'
        if entity['id'] == 'dataset:cityscapes' and re.search(
                r'\b(?:foggy|corrupted)\s*$', mention.doc.text[:mention.start_char], re.I):
            return 'unmapped_dataset_version_or_subset'
        if entity['id'] == 'method:reinforcement-learning' and mention.text.casefold() == 'rlvr':
            if mention.text != 'RLVR' or not re.search(r'reward|reinforcement|train', mention.sent.text, re.I):
                return 'rlvr_requires_reward_training_context'
        return None

    def decide(self, sent, mention, entity, field, paper_context=None):
        reason = self.meaning_error(mention, entity, paper_context)
        if reason:
            return None, reason
        clause, prefix, suffix = self._local_clause(sent, mention)
        full_prefix = sent.doc.text[sent.start_char:mention.start_char]
        full_suffix = sent.doc.text[mention.end_char:sent.end_char]
        # These vetoes must precede every new positive rule, including titles.
        # "Future gaze" describes a target; modality before the mention or
        # an explicit future-work clause describes an unperformed claim.
        if ('?' in sent.text or re.search(r'\b(?:may|might|could|would|will|plan)\b', prefix, re.I)
                or re.search(r'\bfuture\s+work\b', clause, re.I)):
            return None, 'hypothetical_or_question'
        if re.match(r'\s*(?:their|they|others)\b', prefix, re.I) or (
                re.match(r'\s*(?:their|they|others)\b', full_prefix, re.I) and not _OWN.search(full_prefix)):
            return None, 'prior_work_or_baseline'
        if field == 'title' and entity['label'] == 'Task' and not (
                _PRE_NEG_RE.search(prefix) or _POST_NEG_RE.search(suffix)):
            return 'v5-title-studied-task', None
        background = _BACKGROUND.search(prefix)
        own_before_background = background and _OWN.search(prefix[:background.start()])
        if background and not own_before_background:
            return None, 'background_method_context'
        if entity['label'] == 'Method':
            if _COMPARISON.search(prefix):
                return None, 'comparison_or_inspiration_not_usage'
            if _TARGET.search(prefix) and not _is_locally_introduced_by_instrument(prefix):
                return None, 'method_is_target_not_instrument'
        if entity['label'] == 'Task' and entity['id'] == 'task:autonomous-driving' and re.search(
                r'applications?|community|vehicles|crucial\s+for|autonomous\s+driving\s+datasets', clause, re.I):
            return None, 'application_domain_not_studied_task'
        if entity['label'] == 'Task' and entity['id'] == 'task:visual-reasoning' and re.search(
                r'intermediate\s+visual\s+reasoning\s+steps', clause, re.I):
            return None, 'intermediate_method_step_not_studied_task'
        # Definite author design is local to the mention. Tokens such as
        # "future gaze" or "previous processing" elsewhere are not modality.
        own = list(_OWN.finditer(full_prefix))
        authored = full_prefix[own[-1].start():] if own else ''
        if field == 'abstract' and entity['label'] == 'Method' and authored and _DESIGN.search(authored):
            if (len(authored.split()) <= 85 and not _PRE_NEG_RE.search(authored)
                    and not _POST_NEG_RE.search(full_suffix) and not _COMPARISON.search(authored)
                    and not _BACKGROUND.search(authored) and not _TARGET.search(authored)
                    and not re.search(r'\b(?:may|might|could|would|plan|future\s+work)\b', authored, re.I)):
                return 'v5-author-local-method-design', None
        if field == 'abstract' and entity['label'] == 'Method' and reason is None:
            # Follow an explicitly introduced system, never an arbitrary capitalized subject.
            preceding = mention.doc.text[:sent.start_char]
            introduced = re.findall(r'\b[Ww]e\s+(?:propose|present|introduce|develop)\s+(?:(?:a|an|new|novel)\s+)*(\w[\w-]+)', preceding)
            for earlier in mention.doc.sents:
                if earlier.end_char > sent.start_char:
                    break
                if _OWN.search(earlier.text) and _DESIGN.search(earlier.text):
                    introduced.extend(re.findall(r'\b(?:called|dubbed|named|termed)\s+(\w[\w-]+)', earlier.text))
            named = any(re.match(r'\s*' + re.escape(name) + r'\b', sent.text) for name in introduced
                        if name[0].isupper())
            previous = [s for s in mention.doc.sents if s.end_char <= sent.start_char]
            anaphoric = bool(re.match(r'\s*(?:it|this\s+(?:model|method|framework)|the\s+developed\s+\S+\s+module)\b', sent.text, re.I)
                             and previous and _OWN.search(previous[-1].text) and _DESIGN.search(previous[-1].text))
            if ((named or anaphoric or re.search(r'\bour\s+key\s+insight\b', full_prefix, re.I))
                    and not _BACKGROUND.search(prefix) and not _COMPARISON.search(prefix)
                    and not _PRE_NEG_RE.search(prefix) and not _POST_NEG_RE.search(full_suffix)
                    and not _TARGET.search(prefix) and re.search(
                        r'utiliz\w*|employ\w*|introduc\w*|refin\w*|benefit\w*|provide\w*|generat\w*|evaluat\w*|reconstruct\w*|take\w*\s+advantage', sent.text, re.I)):
                return 'v5-current-system-method-narrative', None
        if field == 'abstract' and entity['label'] == 'Task' and _OWN.search(sent.text):
            if (_EVAL.search(full_prefix) or _RESULT.search(full_prefix)) and not (
                    _PRE_NEG_RE.search(prefix) or _POST_NEG_RE.search(full_suffix)
                    or _BACKGROUND.search(prefix) or _COMPARISON.search(prefix)):
                return 'v5-current-task-evaluation', None
        if field == 'abstract' and entity['label'] == 'Dataset':
            result = _RESULT.search(sent.text)
            current = not _BACKGROUND.search(full_prefix) and not re.match(r'\s*(?:previous|prior|existing|their|other)\b', sent.text, re.I)
            prep = re.search(r'\b(?:on|in|across|over|from)\b', full_prefix, re.I)
            benchmark = re.search(r'bench\s*-?\s*marks?|datasets?', sent.text, re.I)
            cues = list(re.finditer(r'\b(?:evaluat\w*|test\w*|experiments?|results|outperform\w*|achiev\w*|perturb\w*|empirical\s+evidence)\b', full_prefix, re.I))
            train = list(_TRAIN.finditer(full_prefix))
            training_only = train and (not cues or train[-1].start() > cues[-1].start())
            if (current and prep and (result or (_OWN.search(sent.text) and _EVAL.search(sent.text) and benchmark))
                    and not training_only and not _PRE_NEG_RE.search(prefix)
                    and not _POST_NEG_RE.search(full_suffix)
                    and not re.search(r'\b(?:may|might|could|would|future\s+work)\b', sent.text, re.I)):
                return 'v5-dataset-benchmark-results', None
        rule, reason = super().decide(sent, mention, entity, field, paper_context)
        hard = {'negated_or_mixed_claim', 'hypothetical_or_question',
                'title_method_as_target_or_subject', 'non_author_capability_clause'}
        if reason in hard:
            return None, reason
        # Role is assigned per occurrence: training earlier in a sentence does not
        # veto a different dataset explicitly introduced by a later evaluation cue.
        if entity['label'] == 'Dataset' and field == 'abstract':
            evaluations, training = list(_EVAL.finditer(prefix)), list(_TRAIN.finditer(prefix))
            if evaluations and (not training or evaluations[-1].start() > training[-1].start()):
                tail = prefix[evaluations[-1].end():]
                if re.search(r'\b(?:on|over|across|using)\b', tail, re.I) and len(tail.split()) <= 28:
                    if not _BACKGROUND.search(prefix) and not re.search(r'\b(?:not|never|without)\b', prefix, re.I):
                        return 'v5-dataset-current-evaluation', None
            if training and (not evaluations or training[-1].start() > evaluations[-1].start()):
                return None, 'training_only_dataset'
        if rule:
            return rule, None
        if field == 'abstract' and entity['label'] in ('Method', 'Task') and reason in (
                'no_current_method_claim', 'no_current_task_claim'):
            own = _OWN.search(prefix)
            if own:
                designs = list(_DESIGN.finditer(prefix, own.end()))
                if designs and len(prefix[designs[-1].end():].split()) <= 24:
                    return 'v5-current-' + entity['label'].lower() + '-design', None
        return None, reason or 'no_current_claim'


def extract_relations(extractor, text, field='abstract', paper_context=None):
    """Dictionary-backed rules only; returns Unicode-bound sentence evidence."""
    context = paper_context or text
    rows = []
    for mention, entity in extractor.mentions(text):
        rule, reason = extractor.decide(mention.sent, mention, entity, field, context)
        if reason or not rule:
            continue
        sent = mention.sent
        rows.append(dict(entity_id=canonical_entity_id(entity['id'], context),
                         entity_type=entity['label'], relation_type=RELATIONS[entity['label']],
                         field_name=field, start_char=sent.start_char, end_char=sent.end_char,
                         evidence_text=sent.text, mention_start_char=mention.start_char,
                         mention_end_char=mention.end_char, rule_id=rule))
    return rows


def predict_paper(extractor, title, abstract, cached_proposals=None):
    """Combine new rules with validated, dictionary-anchored frozen SLM roles.

    Cache roles may support a primary task or a local method narrative; they never
    override a negative/context guard. No reference annotations enter this function.
    """
    from .dev_slm import parse_predictions
    from .v4_experimental import v4_normalize
    context = (title['normalized_text'] + '\n' if title else '') + abstract['normalized_text']
    output, audit = {}, []
    def bind(row, text, stage):
        bound = dict(row, paper_id=abstract['paper_id'], text_version_id=text['text_version_id'],
                     normalized_text_sha256=text['normalized_text_sha256'], source_stage=stage)
        key = (bound['paper_id'], bound['relation_type'], bound['entity_id'])
        output.setdefault(key, bound)
    for text, field in ((title, 'title'), (abstract, 'abstract')):
        if text:
            for row in extract_relations(extractor, text['normalized_text'], field, context):
                bind(row, text, 'rules')
    if not cached_proposals:
        return list(output.values()), audit
    parsed, _, rejected = parse_predictions(abstract, cached_proposals, extractor)
    normalized = v4_normalize(parsed, [abstract], extractor)
    # Names repeated in aliases produce duplicate lookup entries in v4. Repair
    # only an unambiguous exact surface/type, deduplicating by stable ID.
    for row in normalized.values():
        if row.get('entity_id') or row.get('id_rejection'):
            continue
        matches = {e['id']: e for e in extractor.entities.values()
                   if e['label'] == row['entity_type'] and any(
                       term.casefold() == row['evidence_text'].casefold()
                       for term in [e['name'], *e['aliases']])}
        if len(matches) == 1:
            row['entity_id'] = next(iter(matches))
    audit.extend(dict(stage='cache_surface_validation', **r) for r in rejected)
    doc = extractor.nlp(abstract['normalized_text'])
    mentions = list(extractor.mentions(abstract['normalized_text']))
    for row in normalized.values():
        eid = row.get('entity_id')
        if not eid or not row.get('relation_type'):
            continue
        entity = extractor.entities.get(eid)
        span = doc.char_span(int(row['start_char']), int(row['end_char']))
        if not entity or span is None:
            continue
        anchored = any(e['id'] == eid and max(m.start_char, span.start_char) < min(m.end_char, span.end_char)
                       for m, e in mentions)
        if not anchored:
            audit.append(dict(stage='cache_role_guard', entity_id=eid, reason='not_anchored_to_specific_dictionary_span'))
            continue
        rule, reason = extractor.decide(span.sent, span, entity, 'abstract', context)
        allowed = bool(rule)
        if reason in ('no_current_task_claim', 'no_current_method_claim'):
            if entity['label'] == 'Task':
                allowed = True  # Existing frozen model explicitly marked this sentence active.
            elif entity['label'] == 'Method':
                clause, prefix, _ = extractor._local_clause(span.sent, span)
                allowed = bool(_OWN.search(clause))
                if not allowed and re.match(r'\s*(?:(?:the|this|our)\s+(?:architecture|model|method|framework|pipeline|decoder|encoder|module)|it\b)', clause, re.I):
                    previous = [s for s in doc.sents if s.end_char <= span.sent.start_char]
                    allowed = bool(previous and _OWN.search(previous[-1].text) and _DESIGN.search(previous[-1].text))
        if not allowed:
            audit.append(dict(stage='cache_role_guard', entity_id=eid, reason=reason or 'no_current_claim'))
            continue
        sent = span.sent
        accepted = dict(entity_id=canonical_entity_id(eid, context), entity_type=entity['label'],
            relation_type=RELATIONS[entity['label']], field_name='abstract',
            start_char=sent.start_char, end_char=sent.end_char, evidence_text=sent.text,
            mention_start_char=span.start_char, mention_end_char=span.end_char,
            rule_id=rule or 'v5-cached-current-role')
        bind(accepted, abstract, 'frozen_slm_role')
    return list(output.values()), audit
