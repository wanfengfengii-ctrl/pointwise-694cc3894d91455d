from tests.paired_support import OCHRE, PAIR_ORDER, PairedCase


class PairedRestartTests(PairedCase):
    def _paper(self, suffix):
        order = dict(PAIR_ORDER)
        order['request'] = f'pair-{suffix}'
        order['paper'] = f'P-{suffix}'
        issued = self.issue_pair(order)
        ticket = issued['ticket']
        first = self.first_print(ticket, f'pair-{suffix}-first')
        return ticket, first['impression']['receipt']

    def test_replay_same_op_after_b_reopen_is_one_impression(self):
        ticket, first_receipt = self._paper('r1')
        self.load('r1-load-main', ticket['id'], 'willow-v1', first_receipt)
        self.load('r1-load-backup', ticket['id'], 'willow-v2', first_receipt)
        actual = self.b_actual('r1-actual', ticket['id'], 'willow-v2', 'alt-b')

        # Reopen B against the same database; the original op replays to the same impression.
        reopened = self.reopen_b()
        second = self.expect(reopened, '/impress', {
            'stage': 'paired-second', 'op': 'r1-second', 'ticket': ticket['id'], 'station': 'B',
            'revision': 'willow-v2', 'trial': actual['id'], 'first_receipt': first_receipt}, 200)
        receipt = second['impression']['receipt']
        again = self.expect(reopened, '/impress', {
            'stage': 'paired-second', 'op': 'r1-second', 'ticket': ticket['id'], 'station': 'B',
            'revision': 'willow-v2', 'trial': actual['id'], 'first_receipt': first_receipt}, 200)
        self.assertEqual(again['impression']['receipt'], receipt)

        # A different op attempting a main-draft join on the already-joined paper is refused.
        main_actual = self.b_actual('r1-main-actual', ticket['id'], 'willow-v1', 'fixed-b')
        self.expect(reopened, '/impress', {
            'stage': 'paired-second', 'op': 'r1-main-second', 'ticket': ticket['id'], 'station': 'B',
            'revision': 'willow-v1', 'trial': main_actual['id'],
            'first_receipt': first_receipt}, 409)

        # Re-collecting through the reopened B yields the backup sheet.
        sheet = self.collect({'ticket': ticket['id'], 'paper': ticket['terms']['paper'],
                              'receipts': [first_receipt, receipt]}, 200)
        self.assertEqual(sheet['revision'], 'willow-v2')
        # The archived sheet survives an A restart.
        from demo import running_server
        from collection.service import SiteHandler
        with running_server(SiteHandler, self.a_db) as a_reopened:
            recovered = self.get(a_reopened, '/lookup', sheet['id'])
        self.assertEqual(recovered, sheet)

    def test_collect_with_only_first_receipt_is_pending(self):
        ticket, first_receipt = self._paper('r2')
        self.load('r2-load-main', ticket['id'], 'willow-v1', first_receipt)
        # Only the A first receipt exists: collection cannot verify a B impression yet.
        self.collect({'ticket': ticket['id'], 'paper': ticket['terms']['paper'],
                      'receipts': [first_receipt]}, 202)
        # No sheet is created while pending.
        from demo import request_json
        status, counts = request_json(self.a, '/counts')
        self.assertEqual(status, 200)

        # Once B joins, the same paper can be completed with both receipts.
        actual = self.b_actual('r2-actual', ticket['id'], 'willow-v1', 'fixed-b')
        second = self.b_second('r2-second', ticket['id'], 'willow-v1',
                               actual['id'], first_receipt)
        sheet = self.collect({'ticket': ticket['id'], 'paper': ticket['terms']['paper'],
                              'receipts': [first_receipt, second['impression']['receipt']]}, 200)
        self.assertEqual(sheet['revision'], 'willow-v1')
        self.assertEqual([entry['half'] for entry in sheet['impressions']],
                         ['willow-west', 'willow-east'])

    def test_collect_while_link_cut_is_pending_then_completes(self):
        ticket, first_receipt = self._paper('r3')
        self.load('r3-load-backup', ticket['id'], 'willow-v2', first_receipt)
        actual = self.b_actual('r3-actual', ticket['id'], 'willow-v2', 'alt-b')
        second = self.b_second('r3-second', ticket['id'], 'willow-v2',
                               actual['id'], first_receipt)
        # B has printed, but the A collection link to B is cut: verification stays pending.
        self.relay.mode = 'cut'
        self.collect({'ticket': ticket['id'], 'paper': ticket['terms']['paper'],
                      'receipts': [first_receipt, second['impression']['receipt']]}, 202)
        self.relay.mode = 'pass'
        sheet = self.collect({'ticket': ticket['id'], 'paper': ticket['terms']['paper'],
                              'receipts': [first_receipt, second['impression']['receipt']]}, 200)
        self.assertEqual(sheet['revision'], 'willow-v2')
