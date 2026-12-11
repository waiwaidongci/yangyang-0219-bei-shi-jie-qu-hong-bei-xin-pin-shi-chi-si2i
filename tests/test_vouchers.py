"""现场试吃券与取货核验 command behaviour."""
from tests.office import Office


class Rules(Office):
    def test_reservation_allocates_one_day_slot(self):
        out=self.call('reserve-tasting',{'campaign': 'morning', 'guest': 'g1', 'at': 65, 'voucher': 'V1'})
        self.assertEqual(out['state'],'held')
        self.assertEqual(out['expires'],90)
        out=self.call('tasting-usage',{'campaign': 'morning', 'at': 66})
        self.assertEqual(out['allocated'],1)
        self.assertEqual(out['remaining'],2)

    def test_same_guest_cannot_accept_another_voucher(self):
        out=self.call('reserve-tasting',{'campaign': 'morning', 'guest': 'g1', 'at': 65, 'voucher': 'V1'})
        self.assertEqual(out['state'],'held')
        code=self.reject(409,'reserve-tasting',{'campaign': 'morning', 'guest': 'g1', 'at': 65, 'voucher': 'V2'})
        self.assertEqual(code,'already_received')

    def test_redeem_exact_deadline_records_expiration(self):
        out=self.call('reserve-tasting',{'campaign': 'morning', 'guest': 'g1', 'at': 65, 'voucher': 'V1'})
        self.assertEqual(out['state'],'held')
        out=self.call('redeem-tasting',{'voucher': 'V1', 'at': 90})
        self.assertEqual(out['check']['reason'],'expired')
        self.assertEqual(out['state'],'declined')

    def test_opt_out_while_held_blocks_redemption(self):
        out=self.call('reserve-tasting',{'campaign': 'morning', 'guest': 'g1', 'at': 65, 'voucher': 'V1'})
        self.assertEqual(out['state'],'held')
        out=self.call('update-tastes',{'guest': 'g1', 'expected': 1, 'category': 'pastry', 'ban': 'choco', 'enabled': False})
        self.assertEqual(out['enabled'],False)
        out=self.call('redeem-tasting',{'voucher': 'V1', 'at': 68})
        self.assertEqual(out['check']['reason'],'preference_withdrawn')

    def test_retry_does_not_replace_acknowledgement(self):
        out=self.call('reserve-tasting',{'campaign': 'morning', 'guest': 'g1', 'at': 65, 'voucher': 'V1'})
        self.assertEqual(out['state'],'held')
        out=self.call('redeem-tasting',{'voucher': 'V1', 'at': 68})
        self.assertEqual(out['state'],'redeemed')
        out=self.call('redeem-tasting',{'voucher': 'V1', 'at': 69})
        self.assertEqual(out['check']['at'],68)

    def test_reconciliation_does_not_hide_expired_hold(self):
        out=self.call('reserve-tasting',{'campaign': 'morning', 'guest': 'g1', 'at': 65, 'voucher': 'V1'})
        self.assertEqual(out['state'],'held')
        out=self.call('voucher-reconciliation',{'campaign': 'morning', 'at': 90})
        self.assertEqual(out['counts'],{'expired': 1})
        self.assertEqual(out['allocated'],1)

    def test_pickup_queue_includes_barred_voucher_for_staff_review(self):
        self.call("reserve-tasting",{"campaign":"morning","guest":"g1","at":65,"voucher":"V"})
        self.call("withdraw-tray",{"tray":"R1","at":66,"expected":1,"reason":"overbaked"})
        ready=self.call("pickup-queue",{"store":"rose","at":67})
        self.assertEqual(ready["ready"],0)
        self.assertEqual(ready["pending"][0]["blocked_reason"],"withdrawn_tray")
        self.assertEqual(ready["pending"][0]["voucher"],"V")
