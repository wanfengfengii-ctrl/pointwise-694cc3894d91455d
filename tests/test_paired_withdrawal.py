from demo import request_json, running_server
from collection.service import SiteHandler
from tests.paired_support import OCHRE, PAIR_ORDER, PairedCase


class PairedWithdrawalTests(PairedCase):
    def _setup_paper(self, order_suffix):
        order = dict(PAIR_ORDER)
        order['request'] = f'pair-{order_suffix}'
        order['paper'] = f'P-{order_suffix}'
        issued = self.issue_pair(order)
        ticket = issued['ticket']
        first = self.first_print(ticket, f'pair-{order_suffix}-first')
        return ticket, first['impression']['receipt']

    def test_withdraw_without_backup_ever_dispatched_succeeds_offline(self):
        ticket, first_receipt = self._setup_paper('w1')
        # Only the main draft is installed; the backup qualification never leaves the issuer.
        self.load('w1-load-main', ticket['id'], 'willow-v1', first_receipt)
        self.relay.mode = 'cut'
        # Even with the link cut, withdrawal completes because no backup was ever dispatched.
        result = self.expect(self.issuer, '/paired/withdraw',
                             {'op': 'w1-withdraw', 'ticket': ticket['id']}, 200)
        self.assertEqual(result['withdrawal'], {'withdrawn': 'withdrawn'})

        # B can still join the main draft while disconnected (direct local B access).
        actual = self.b_actual('w1-b-actual', ticket['id'], 'willow-v1', 'fixed-b')
        second = self.b_second('w1-b-second', ticket['id'], 'willow-v1',
                               actual['id'], first_receipt)
        self.assertEqual(second['impression']['revision'], 'willow-v1')

        # A late backup installation must not restore the withdrawn qualification.
        self.relay.mode = 'pass'
        self.load('w1-late-backup', ticket['id'], 'willow-v2', first_receipt, status=409)

        view = self.get(self.issuer, '/paired/ticket', ticket['id'])
        self.assertEqual(view['withdrawal'], 'withdrawn')
        # The direct local B join happened while the issuer link was cut.
        self.assertIsNone(view['printed_revision'])

        # Once collected over the restored link, the issuer caches the actual join.
        sheet = self.collect({'ticket': ticket['id'], 'paper': ticket['terms']['paper'],
                              'receipts': [first_receipt, second['impression']['receipt']]}, 200)
        self.assertEqual(sheet['revision'], 'willow-v1')
        view = self.get(self.issuer, '/paired/ticket', ticket['id'])
        self.assertEqual(view['printed_revision'], 'willow-v1')
        self.assertEqual(view['second_receipt'], second['impression']['receipt'])

    def test_pending_withdrawal_completes_and_late_backup_is_rejected(self):
        ticket, first_receipt = self._setup_paper('w2')
        self.load('w2-load-main', ticket['id'], 'willow-v1', first_receipt)
        # The backup qualification may have reached B; hold the install so it is not confirmed.
        self.relay.mode = 'hold'
        self.load('w2-load-backup', ticket['id'], 'willow-v2', first_receipt, status=202)
        # Deliver the held backup install so the qualification genuinely lands at B.
        self.assertEqual(self.relay.release()[0], 200)

        # With the link now cut, the issuer cannot confirm whether B printed the backup.
        self.relay.mode = 'cut'
        self.expect(self.issuer, '/paired/withdraw',
                    {'op': 'w2-withdraw', 'ticket': ticket['id']}, 202)
        # The same op retried while disconnected remains pending, without creating a verdict.
        self.expect(self.issuer, '/paired/withdraw',
                    {'op': 'w2-withdraw', 'ticket': ticket['id']}, 202)

        self.relay.mode = 'pass'
        # Once connectivity returns, the withdrawal completes under the original operation.
        result = self.expect(self.issuer, '/paired/withdraw',
                             {'op': 'w2-withdraw', 'ticket': ticket['id']}, 200)
        self.assertEqual(result['withdrawal'], {'withdrawn': 'withdrawn'})

        # A late backup join must be rejected even though the install had landed.
        actual = self.b_actual('w2-b-backup-actual', ticket['id'], 'willow-v2', 'alt-b')
        self.b_second('w2-b-backup-second', ticket['id'], 'willow-v2',
                      actual['id'], first_receipt, status=409)

        # The installed main draft can still be joined.
        main_actual = self.b_actual('w2-b-main-actual', ticket['id'], 'willow-v1', 'fixed-b')
        second = self.b_second('w2-b-main-second', ticket['id'], 'willow-v1',
                               main_actual['id'], first_receipt)
        self.assertEqual(second['impression']['revision'], 'willow-v1')

    def test_backup_printed_then_withdrawal_returns_409_but_sheet_collects(self):
        ticket, first_receipt = self._setup_paper('w3')
        self.load('w3-load-backup', ticket['id'], 'willow-v2', first_receipt)
        actual = self.b_actual('w3-b-actual', ticket['id'], 'willow-v2', 'alt-b')

        # B prints the backup, but the reply is lost on the way back.
        self.relay.mode = 'lose_reply'
        self.b_second('w3-b-second', ticket['id'], 'willow-v2',
                      actual['id'], first_receipt)
        # The issuer cannot see the result while the link is broken: withdrawal is pending.
        self.expect(self.issuer, '/paired/withdraw',
                    {'op': 'w3-withdraw', 'ticket': ticket['id']}, 202)

        self.relay.mode = 'pass'
        # Once connectivity returns, the printed backup is discovered: withdrawal is refused.
        result = self.expect(self.issuer, '/paired/withdraw',
                             {'op': 'w3-withdraw', 'ticket': ticket['id']}, 409)
        self.assertEqual(result['error'], 'backup_printed')
        self.assertEqual(result['printed_revision'], 'willow-v2')

        view = self.get(self.issuer, '/paired/ticket', ticket['id'])
        self.assertEqual(view['withdrawal'], 'used')
        self.assertEqual(view['printed_revision'], 'willow-v2')

        # The sheet can still be collected against the actually printed backup draft.
        status, state = request_json(self.b, '/paired/state', key=ticket['id'])
        self.assertEqual(status, 200, state)
        second_receipt = state['second_receipt']
        sheet = self.collect({'ticket': ticket['id'], 'paper': ticket['terms']['paper'],
                              'receipts': [first_receipt, second_receipt]}, 200)
        self.assertEqual(sheet['revision'], 'willow-v2')
        self.assertEqual([entry['half'] for entry in sheet['impressions']],
                         ['willow-west', 'alternate-east'])

    def test_withdraw_after_main_join_succeeds_as_used_and_blocks_late_backup(self):
        ticket, first_receipt = self._setup_paper('w5')
        self.load('w5-load-main', ticket['id'], 'willow-v1', first_receipt)
        self.load('w5-load-backup', ticket['id'], 'willow-v2', first_receipt)
        # B joins the main draft first.
        main_actual = self.b_actual('w5-main-actual', ticket['id'], 'willow-v1', 'fixed-b')
        main_second = self.b_second('w5-main-second', ticket['id'], 'willow-v1',
                                    main_actual['id'], first_receipt)
        self.assertEqual(main_second['impression']['revision'], 'willow-v1')

        # Withdrawing the backup still succeeds; the sheet already used its single join on the main.
        result = self.expect(self.issuer, '/paired/withdraw',
                             {'op': 'w5-withdraw', 'ticket': ticket['id']}, 200)
        self.assertEqual(result['withdrawal'], {'withdrawn': 'used'})

        view = self.get(self.issuer, '/paired/ticket', ticket['id'])
        self.assertEqual(view['withdrawal'], 'used')
        self.assertEqual(view['printed_revision'], 'willow-v1')

        # A late backup join is rejected, preserving the single actual join.
        backup_actual = self.b_actual('w5-backup-actual', ticket['id'], 'willow-v2', 'alt-b')
        self.b_second('w5-backup-second', ticket['id'], 'willow-v2',
                      backup_actual['id'], first_receipt, status=409)

    def test_switching_paper_or_draft_evidence_is_rejected(self):
        ticket, first_receipt = self._setup_paper('w4')
        other_ticket, other_first = self._setup_paper('w4b')
        self.load('w4-load-backup', ticket['id'], 'willow-v2', first_receipt)
        self.load('w4b-load-main', other_ticket['id'], 'willow-v1', other_first)

        actual = self.b_actual('w4-b-actual', ticket['id'], 'willow-v2', 'alt-b')
        second = self.b_second('w4-b-second', ticket['id'], 'willow-v2',
                               actual['id'], first_receipt)
        # A second join on the same paper under another op is refused.
        self.b_second('w4-b-second-again', ticket['id'], 'willow-v2',
                      actual['id'], first_receipt, status=409)

        # Presenting another paper's B impression to this ticket's collection is a cross-sheet error.
        other_actual = self.b_actual('w4b-b-actual', other_ticket['id'], 'willow-v1', 'fixed-b')
        other_second = self.b_second('w4b-b-second', other_ticket['id'], 'willow-v1',
                                     other_actual['id'], other_first)
        self.collect({'ticket': ticket['id'], 'paper': ticket['terms']['paper'],
                      'receipts': [first_receipt, other_second['impression']['receipt']]}, 409)

        # A main-draft join request carrying the backup trial is refused.
        self.b_second('w4-wrong-trial', ticket['id'], 'willow-v1',
                      actual['id'], first_receipt, status=409)
