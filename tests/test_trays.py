"""批次出炉与试吃货架 command behaviour."""
from tests.office import Office


class Rules(Office):
    def test_cooling_trays_are_hidden(self):
        out=self.call('display-trays',{'store': 'rose', 'at': 59})
        self.assertEqual(out['trays'],[])

    def test_past_use_by_is_hidden(self):
        out=self.call('display-trays',{'store': 'rose', 'at': 140})
        self.assertEqual(out['trays'],[])

    def test_withdrawal_keeps_history(self):
        out=self.call('withdraw-tray',{'tray': 'R1', 'expected': 1, 'at': 68, 'reason': 'overbaked sample'})
        self.assertEqual(out['status'],'withdrawn')
        out=self.call('inspect-tray',{'tray': 'R1'})
        self.assertEqual(out['history'][-1]['reason'],'overbaked sample')
        self.assertEqual(len(out["history"]),2)

    def test_stale_amendment_cannot_restore_withdrawn_tray(self):
        out=self.call('withdraw-tray',{'tray': 'R1', 'expected': 1, 'at': 68, 'reason': 'overbaked sample'})
        self.assertEqual(out['revision'],2)
        code=self.reject(409,'extend-tray',{'tray': 'R1', 'expected': 2, 'at': 68, 'reason': 'overbaked sample', 'use_by': 135})
        self.assertEqual(code,'withdrawn_tray')

    def test_extension_has_bake_limit(self):
        code=self.reject(400,'extend-tray',{'tray': 'R1', 'expected': 1, 'at': 68, 'reason': 'overbaked sample', 'use_by': 900})
        self.assertEqual(code,'invalid_input')
        out=self.call('inspect-tray',{'tray': 'R1'})
        self.assertEqual(out['tray']['revision'],1)

    def test_ledger_excludes_end_boundary(self):
        out=self.call('load-tray',{'tray': 'Q1', 'store': 'rose', 'sku': 'seed-bun', 'category': 'bread', 'units': 3, 'baked_at': 61, 'start': 62, 'use_by': 110, 'status': 'sample'})
        self.assertEqual(out['units'],3)
        out=self.call('tray-ledger',{'store': 'rose', 'from': 61, 'to': 62})
        self.assertEqual(out['counts'],{'sample': 1})
        self.assertEqual(out['changes'][0]['tray'],'Q1')

    def test_expiry_report_uses_only_already_cool_stock(self):
        self.call("load-tray",{"tray":"late","store":"rose","sku":"tart","category":"pastry",
                              "units":4,"baked_at":80,"start":90,"use_by":101,"status":"sample"})
        report=self.call("expiring-trays",{"store":"rose","from":85,"to":120})
        self.assertEqual([row["tray"] for row in report["trays"]],["R1"])
        self.assertEqual(report["sample_units"],2)
        self.assertEqual(report["regular_units"],0)
