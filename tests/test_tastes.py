"""偏好同意与现场退订 command behaviour."""
from tests.office import Office


class Rules(Office):
    def test_ban_is_versioned(self):
        out=self.call('update-tastes',{'guest': 'g1', 'expected': 1, 'category': 'pastry', 'ban': 'choco', 'enabled': True})
        self.assertEqual(out['revision'],2)
        out=self.call('taster-history',{'guest': 'g1'})
        self.assertEqual(out['changes'][-1]['new_ban'],'choco')

    def test_stale_choice_cannot_override_consent(self):
        out=self.call('update-tastes',{'guest': 'g1', 'expected': 1, 'category': 'pastry', 'ban': 'choco', 'enabled': False})
        self.assertEqual(out['enabled'],False)
        code=self.reject(409,'update-tastes',{'guest': 'g1', 'expected': 1, 'category': 'pastry', 'ban': 'choco', 'enabled': True})
        self.assertEqual(code,'stale_taste')

    def test_opt_out_blocks_new_feedback(self):
        out=self.call('update-tastes',{'guest': 'g1', 'expected': 1, 'category': 'pastry', 'ban': 'choco', 'enabled': False})
        self.assertEqual(out['revision'],2)
        code=self.reject(409,'record-return-note',{'guest': 'g1', 'sku': 'choco', 'at': 65, 'note': 'N1', 'interest': 1})
        self.assertEqual(code,'opting_out')

    def test_future_feedback_not_seen(self):
        out=self.call('record-return-note',{'guest': 'g1', 'sku': 'choco', 'at': 80, 'note': 'N1', 'interest': 1})
        self.assertEqual(out['interest'],1)
        out=self.call('interest-map',{'guest': 'g1', 'at': 79})
        self.assertEqual(out['recommendable'],{})

    def test_blocked_sku_does_not_enter_interest_map(self):
        out=self.call('record-return-note',{'guest': 'g1', 'sku': 'choco', 'at': 63, 'note': 'N1', 'interest': 1})
        self.assertEqual(out['interest'],1)
        out=self.call('update-tastes',{'guest': 'g1', 'expected': 1, 'category': 'pastry', 'ban': 'choco', 'enabled': True})
        self.assertEqual(out['added_ban'],'choco')
        out=self.call('interest-map',{'guest': 'g1', 'at': 65})
        self.assertEqual(out['recommendable'],{})
        self.assertEqual(out['ignored'],['choco'])

    def test_duplicate_feedback_cannot_double_count(self):
        out=self.call('record-return-note',{'guest': 'g1', 'sku': 'choco', 'at': 63, 'note': 'N1', 'interest': 1})
        self.assertEqual(out['interest'],1)
        code=self.reject(409,'record-return-note',{'guest': 'g1', 'sku': 'choco', 'at': 63, 'note': 'N2', 'interest': 1})
        self.assertEqual(code,'constraint')

    def test_consent_evidence_keeps_historical_signal_for_review(self):
        self.call("record-return-note",{"note":"X","guest":"g1","at":63,"sku":"choco","interest":1})
        self.call("update-tastes",{"guest":"g1","expected":1,"category":"pastry","enabled":False})
        report=self.call("consent-evidence",{"guest":"g1","at":65})
        self.assertEqual(report["total_events"],1)
        self.assertEqual(report["preference_revision"],2)
        self.assertFalse(report["enabled"])
        self.assertFalse(report["signals"][0]["eligible"])
