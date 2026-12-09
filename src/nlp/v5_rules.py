"""Opt-in v5 extensions for sentence segmentation without altering frozen src/nlp/rules.py."""
from __future__ import annotations

from spacy.language import Language

from .rules import Extractor

_NON_TERMINAL_ABBREVS = (
    "fig.", "figs.", "sec.", "secs.", "tab.", "tabs.", "eq.", "eqs.",
    "vs.", "w.r.t.", "e.g.", "i.e.", "eg.", "ie.", "a.k.a.", "dr.", "mr.", "ms.", "prof.",
)
_CONDITIONAL_ABBREVS = ("etc.", "et al.", "approx.")


@Language.component("abbrev_sent_guard")
def abbrev_sent_guard(doc):
    """Prevent sentencizer from splitting mid-sentence at academic abbreviations."""
    text = doc.text
    for i in range(1, len(doc)):
        if not doc[i].is_sent_start or doc[i - 1].text != ".":
            continue
        prefix = text[: doc[i - 1].idx + 1].lower()
        next_tok = doc[i].text
        if any(
            prefix.endswith(abbr) and (len(prefix) == len(abbr) or not prefix[-len(abbr) - 1].isalnum())
            for abbr in _NON_TERMINAL_ABBREVS
        ):
            doc[i].is_sent_start = False
        elif next_tok and next_tok[0].islower():
            doc[i].is_sent_start = False
        elif any(
            prefix.endswith(abbr) and (len(prefix) == len(abbr) or not prefix[-len(abbr) - 1].isalnum())
            for abbr in _CONDITIONAL_ABBREVS
        ):
            if next_tok and (next_tok[0].islower() or next_tok[0].isdigit()):
                doc[i].is_sent_start = False
    return doc


class V5Extractor(Extractor):
    """Extractor with opt-in academic abbreviation sentence boundary guard."""

    def __init__(self, dictionary=None, model="auto", *, preserve_abbreviations=True):
        super().__init__(dictionary=dictionary, model=model)
        if preserve_abbreviations:
            self.nlp.add_pipe("abbrev_sent_guard", after="sentencizer")
            self.runtime += ":abbrev-1"
