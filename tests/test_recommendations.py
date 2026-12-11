"""候选探索、消耗预测与解释 command behaviour."""
from tests.office import Office


class Rules(Office):
    def test_bucket_is_repeatable(self):
        out=self.call('suggest-tasting',{'campaign': 'morning', 'guest': 'g1', 'at': 65})
        self.assertEqual(out['state'],'ready')
        out=self.call('suggest-tasting',{'campaign': 'morning', 'guest': 'g1', 'at': 65})
        self.assertEqual(out['state'],'ready')
        self.assertEqual(out['policy_revision'],1)

    def test_without_consent_no_choice(self):
        out=self.call('update-tastes',{'guest': 'g1', 'expected': 1, 'category': 'pastry', 'ban': 'choco', 'enabled': False})
        self.assertEqual(out['enabled'],False)
        out=self.call('suggest-tasting',{'campaign': 'morning', 'guest': 'g1', 'at': 65})
        self.assertEqual(out['state'],'no_consent')
        self.assertEqual(out['suggested'],None)

    def test_missing_sample_preserves_quota_on_floor(self):
        out=self.call('revise-tasting',{'campaign': 'morning', 'expected': 1, 'reason': 'sample trial', 'quota': 2, 'sample_floor': 2})
        self.assertEqual(out['quota'],2)
        out=self.call('withdraw-tray',{'tray': 'R1', 'expected': 1, 'at': 68, 'reason': 'overbaked sample'})
        self.assertEqual(out['status'],'withdrawn')
        out=self.call('suggest-tasting',{'campaign': 'morning', 'guest': 'g1', 'at': 69})
        self.assertEqual(out['state'],'no_eligible_tray')

    def test_future_weight_does_not_affect_earlier_choice(self):
        out=self.call('set-sku-weight',{'store': 'rose', 'sku': 'choco', 'score': 20, 'at': 80, 'note': 'late weights'})
        self.assertEqual(out['score'],20)
        out=self.call('explain-tasting',{'campaign': 'morning', 'guest': 'g1', 'at': 65})
        self.assertEqual(max(row['score'] for row in out['choices']),5)

    def test_weight_revisions_cannot_backfill(self):
        out=self.call('set-sku-weight',{'store': 'rose', 'sku': 'choco', 'score': 20, 'at': 80, 'note': 'late weights'})
        self.assertEqual(out['at'],80)
        code=self.reject(409,'set-sku-weight',{'store': 'rose', 'sku': 'choco', 'score': 10, 'at': 79, 'note': 'old'})
        self.assertEqual(code,'stale_weight')

    def test_banned_recipe_not_ranked(self):
        out=self.call('update-tastes',{'guest': 'g1', 'expected': 1, 'category': 'pastry', 'ban': 'choco', 'enabled': True})
        self.assertEqual(out['added_ban'],'choco')
        out=self.call('explain-tasting',{'campaign': 'morning', 'guest': 'g1', 'at': 65})
        self.assertEqual([x['sku'] for x in out['choices']],['plain'])

    def test_comparison_detects_one_exhausted_window(self):
        change={"campaign":"morning","expected":1,"reason":"additional units","quota":3,"sample_floor":0}
        self.call("revise-tasting",change)
        earlier=self.call("suggest-tasting",{"campaign":"morning","guest":"g1","at":119})
        self.assertEqual(earlier["suggested"]["tray"],"R1")
        result=self.call("compare-tasting-times",{"campaign":"morning","guest":"g1","earlier":119,"later":120})
        self.assertEqual(result["gone"],["R1"])
        self.assertEqual(result["new"],[])
        self.assertEqual(result["later_state"],"ready")
