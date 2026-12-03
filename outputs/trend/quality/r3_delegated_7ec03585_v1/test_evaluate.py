"""Synthetic checks only: metric parity and strict attribution of delegated decisions."""
from copy import deepcopy
from datetime import datetime,timezone
import unittest
import evaluate as delegated
from src.gold import r5_fixture as f
from src.gold import r5_metrics as m

class DelegatedAuditTests(unittest.TestCase):
    def inputs(self):
        edges,nodes,slots,strata=f.audit()
        original=deepcopy(slots)
        overlay=deepcopy(slots[0]);overlay['confirmed_by']=delegated.WHO;overlay['adjudicator']='Synthetic delegated assistant'
        slots[0].update(final_status='pending_review',resolution_notes='',adjudicator='',reviewed_at='',confirmed_by='')
        return edges,nodes,slots,strata,[overlay],original
    def test_all_metrics_match_frozen_aggregator_on_synthetic_data(self):
        edges,nodes,slots,strata,overlays,original=self.inputs()
        expected=m.audit_metrics(edges,nodes,original,strata)
        actual=delegated.audit_delegated(edges,nodes,slots,strata,overlays)
        for key in ('P_graph','P_NLP','by_type','node_identity_audit','node_identity_by_type','primary_unique_edges','cross_review_rows','cross_disagreements_resolved','aggregate_ci95'):
            self.assertEqual(expected[key],actual[key],key)
        self.assertEqual(actual['P_graph'],.955)
        self.assertEqual(actual['P_NLP'],.55)
    def test_no_B_confirmation_can_be_fabricated(self):
        e,n,s,t,d,_=self.inputs();d[0]['confirmed_by']='A|B'
        with self.assertRaisesRegex(ValueError,'Truthful delegated attribution'):delegated.audit_delegated(e,n,s,t,d)
    def test_missing_decision_blocks(self):
        e,n,s,t,d,_=self.inputs()
        with self.assertRaisesRegex(ValueError,'Unresolved cross'):delegated.audit_delegated(e,n,s,t,[])
    def test_foreign_sample_blocks(self):
        e,n,s,t,d,_=self.inputs();d[0]['sample_id']='foreign'
        with self.assertRaisesRegex(ValueError,'sample/status'):delegated.audit_delegated(e,n,s,t,d)
    def test_stale_time_blocks(self):
        e,n,s,t,d,_=self.inputs();d[0]['reviewed_at']='2000-01-01T00:00:00+00:00'
        with self.assertRaisesRegex(ValueError,'predates'):delegated.audit_delegated(e,n,s,t,d)
    def test_immutable_original_decision_is_not_replaced(self):
        e,n,s,t,d,original=self.inputs()
        with self.assertRaisesRegex(ValueError,'already finalized'):delegated.audit_delegated(e,n,original,t,d)
    def test_unverifiable_is_retained_and_weighted_by_population(self):
        e,n,s,t,d,_=self.inputs();d[0]['final_status']='unverifiable'
        r=delegated.audit_delegated(e,n,s,t,d)
        self.assertEqual(r['by_type']['AUTHORED']['n_t'],2)
        self.assertEqual(r['by_type']['AUTHORED']['unverifiable'],1)
        self.assertAlmostEqual(r['P_graph'],.505)
    def test_no_test_source_can_be_read_without_explicit_delegation(self):
        # Early declaration check must reject before any bound file access.
        with self.assertRaisesRegex(ValueError,'scope'):delegated.gate(None,{'version':'r5-receipt-v1'},{})

if __name__=='__main__':unittest.main()
