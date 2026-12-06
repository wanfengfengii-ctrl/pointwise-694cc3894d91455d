from collection.service import initialize_workshop
from tests.support import BLUE, OCHRE, WorkshopCase


class CollectionTests(WorkshopCase):
    def test_one_half_cannot_close(self):
        ticket = self.fixed('incomplete')
        first = self.first(ticket, self.actual(ticket, 'A', [OCHRE]))
        before = self.counts()
        self.collect(ticket, first, status=409, error='incomplete_sheet')
        self.collect(ticket, first, first, status=409, error='incomplete_sheet')
        self.assertEqual(self.counts(), before)
        self.assertEqual(before['sheets'], 0)
        second = self.second(ticket, self.actual(ticket, 'B', [OCHRE]), first)
        sheet = self.collect(ticket, first, second)
        self.assertEqual(self.call('/lookup', key=sheet['id']), sheet)

    def test_mismatched_provenance(self):
        target = self.fixed('target')
        different = self.fixed('different')
        first = self.first(target, self.actual(target, 'A', [OCHRE]))
        other_first = self.first(different, self.actual(different, 'A', [OCHRE]))
        other_second = self.second(different, self.actual(different, 'B', [OCHRE]), other_first)
        self.collect(target, first, other_second, status=409, error='wrong_sheet')
        self.assertEqual(self.counts()['sheets'], 0)
        second = self.second(target, self.actual(target, 'B', [OCHRE]), first)
        archived = self.collect(target, second, first)
        self.assertEqual(archived['impressions'], [first['impression'], second['impression']])
        self.assertEqual(self.collect(target, first, second), archived)
        self.collect(target, other_first, other_second, status=409, error='wrong_sheet')
        self.assertEqual(self.counts()['sheets'], 1)

    def test_reopen_fixed_sheet(self):
        ticket = self.fixed('archived-fixed')
        sheet, first, second = self.finish(ticket, [OCHRE], [OCHRE])
        self.restart_site()
        received = self.call('/lookup', key=sheet['id'])
        self.assertEqual(received, sheet)
        self.assertEqual((received['revision'], received['color']), ('willow-v1', OCHRE))
        self.assertEqual([(i['station'], i['sequence']) for i in received['impressions']], [('A', 1), ('B', 2)])
        self.assertEqual(received['impressions'], [first['impression'], second['impression']])
        self.assertEqual(self.collect(ticket, second, first), sheet)

    def test_later_sheet_keeps_provenance(self):
        old_ticket = self.fixed('older-paper')
        old, _, _ = self.finish(old_ticket, [OCHRE], [OCHRE])
        new_revision = self.call('/proof', self.proof_body('blue-edition'))['revision']['id']
        self.plan('new-a', 'A', [[BLUE]], revision=new_revision)
        self.plan('new-b', 'B', [[BLUE]], revision=new_revision)
        new_ticket = self.issue('newer-paper', ('new-a', 'new-b'), revision=new_revision, fixed=BLUE)
        new, _, _ = self.finish(new_ticket, [BLUE], [BLUE])
        self.restart_site()
        self.assertEqual(self.call('/lookup', key=old['id']), old)
        self.assertEqual(self.call('/lookup', key=new['id']), new)
        self.assertEqual((old['revision'], old['color']), ('willow-v1', OCHRE))
        self.assertEqual((new['revision'], new['color']), (new_revision, BLUE))
        old_receipts = {entry['receipt'] for entry in old['impressions']}
        self.assertTrue(old_receipts.isdisjoint(entry['receipt'] for entry in new['impressions']))

    def test_unknown_sheet(self):
        before = self.counts()
        self.call('/lookup', key='no-such-sheet', status=404, error='unknown_sheet')
        self.assertEqual(self.counts(), before)

    def test_reinitialize_preserves_sheet(self):
        ticket = self.fixed('preserved-sheet')
        sheet, first, second = self.finish(ticket, [OCHRE], [OCHRE])
        before = self.counts()
        initialize_workshop(self.database)
        self.restart_site()
        self.assertEqual(self.call('/lookup', key=sheet['id']), sheet)
        self.assertEqual(self.collect(ticket, first, second), sheet)
        self.assertEqual(self.counts(), before)
