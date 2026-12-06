from tests.paired_support import OCHRE, PairedCase


class PairedHappyPathTests(PairedCase):
    def test_backup_printed_after_issuer_restart_then_collected(self):
        issued = self.issue_pair()
        ticket = issued['ticket']
        self.assertEqual(issued['backup'], 'willow-v2')
        self.assertEqual(ticket['terms']['first_station'], 'A')

        first = self.first_print(ticket, 'pair-1-first')
        first_receipt = first['impression']['receipt']
        self.assertEqual(first['impression']['half'], 'willow-west')

        # Load both drafts onto B through the relay.
        self.load('load-main', ticket['id'], 'willow-v1', first_receipt)
        self.load('load-backup', ticket['id'], 'willow-v2', first_receipt)

        view = self.get(self.issuer, '/paired/ticket', ticket['id'])
        self.assertEqual(view['withdrawal'], 'none')
        self.assertEqual(view['first_receipt'], first_receipt)
        self.assertIsNone(view['printed_revision'])

        # B chooses the backup draft and joins with ochre.
        actual = self.b_actual('pair-1-b-actual', ticket['id'], 'willow-v2', 'alt-b')
        second = self.b_second('pair-1-second', ticket['id'], 'willow-v2',
                               actual['id'], first_receipt)
        impression = second['impression']
        self.assertEqual(impression['revision'], 'willow-v2')
        self.assertEqual(impression['half'], 'alternate-east')
        self.assertEqual(impression['previous'], first_receipt)
        self.assertEqual(impression['color'], OCHRE)

        # Replaying the same op with the same params returns the same impression, no second join.
        replay = self.b_second('pair-1-second', ticket['id'], 'willow-v2',
                               actual['id'], first_receipt)
        self.assertEqual(replay['impression']['receipt'], impression['receipt'])

        # The main draft can no longer be joined on this paper.
        other = self.b_actual('pair-1-main-actual', ticket['id'], 'willow-v1', 'fixed-b')
        self.b_second('pair-1-main-second', ticket['id'], 'willow-v1',
                      other['id'], first_receipt, status=409)

        # Collect using both receipts, order arbitrary.
        body = {'ticket': ticket['id'], 'paper': 'P',
                'receipts': [impression['receipt'], first_receipt]}
        sheet = self.collect(body, 200)
        self.assertEqual(sheet['revision'], 'willow-v2')
        halves = [entry['half'] for entry in sheet['impressions']]
        self.assertEqual(halves, ['willow-west', 'alternate-east'])
        revisions = [entry['revision'] for entry in sheet['impressions']]
        self.assertEqual(revisions, ['willow-v1', 'willow-v2'])

        # Re-collecting with the same evidence returns the original sheet.
        again = self.collect(body, 200)
        self.assertEqual(again['id'], sheet['id'])

        # Lookup survives an A restart.
        from demo import running_server
        from collection.service import SiteHandler
        with running_server(SiteHandler, self.a_db) as reopened:
            recovered = self.get(reopened, '/lookup', sheet['id'])
        self.assertEqual(recovered, sheet)
