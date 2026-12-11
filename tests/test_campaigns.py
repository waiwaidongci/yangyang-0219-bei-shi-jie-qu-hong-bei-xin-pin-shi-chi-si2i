"""日配额与探索策略版本 command behaviour."""
from tests.office import Office


class Rules(Office):
    def test_opening_quota_starts_empty(self):
        out=self.call('tasting-usage',{'campaign': 'morning', 'at': 62})
        self.assertEqual(out['remaining'],3)
        self.assertEqual(out['sample_deficit'],2)

    def test_end_time_prevents_voucher(self):
        out=self.call('tasting-usage',{'campaign': 'morning', 'at': 130})
        self.assertEqual(out['status'],'closed')

    def test_pause_is_separate_revision(self):
        out=self.call('pause-tasting',{'campaign': 'morning', 'expected': 1, 'reason': 'maintenance'})
        self.assertEqual(out['revision'],2)
        out=self.call('tasting-usage',{'campaign': 'morning', 'at': 64})
        self.assertEqual(out['status'],'paused')
        self.assertEqual(out['remaining'],3)

    def test_stale_policy_cannot_apply(self):
        out=self.call('pause-tasting',{'campaign': 'morning', 'expected': 1, 'reason': 'maintenance'})
        self.assertEqual(out['revision'],2)
        code=self.reject(409,'revise-tasting',{'campaign': 'morning', 'expected': 1, 'reason': 'more', 'quota': 5, 'sample_floor': 1})
        self.assertEqual(code,'stale_campaign')

    def test_updated_budget_visible_in_calendar(self):
        out=self.call('revise-tasting',{'campaign': 'morning', 'expected': 1, 'reason': 'more', 'quota': 5, 'sample_floor': 1})
        self.assertEqual(out['quota'],5)
        out=self.call('campaign-calendar',{'store': 'rose', 'day': 1, 'through': 1})
        self.assertEqual(out['days'][0]['revision'],2)
        self.assertEqual(out['days'][0]['quota'],5)

    def test_floor_above_quota_is_rejected(self):
        code=self.reject(400,'revise-tasting',{'campaign': 'morning', 'expected': 1, 'reason': 'bad', 'quota': 5, 'sample_floor': 6})
        self.assertEqual(code,'invalid_input')

    def test_tasting_pacing_clips_after_close(self):
        before=self.call("tasting-pacing",{"campaign":"morning","at":59})
        self.assertEqual(before["elapsed"],0)
        middle=self.call("tasting-pacing",{"campaign":"morning","at":95})
        self.assertEqual(middle["target_vouchers"],1)
        self.assertEqual(middle["target_samples"],1)
        end=self.call("tasting-pacing",{"campaign":"morning","at":142})
        self.assertEqual(end["state"],"closed")
        self.assertEqual(end["elapsed"],end["duration"])
        self.assertEqual(end["sample_gap"],2)
