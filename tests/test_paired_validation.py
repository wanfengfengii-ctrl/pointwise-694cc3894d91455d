from demo import request_json
from tests.paired_support import OCHRE, PAIR_ORDER, PairedCase


class PairedValidationTests(PairedCase):
    def test_paired_issue_idempotent_and_conflicts(self):
        order = dict(PAIR_ORDER)
        first = self.expect(self.issuer, '/paired/tickets', order, 200)
        # Same request and params replays the same ticket.
        again = self.expect(self.issuer, '/paired/tickets', dict(order), 200)
        self.assertEqual(again['ticket']['id'], first['ticket']['id'])
        # Same request id with changed params is a conflict.
        changed = dict(order)
        changed['paper'] = 'P-other'
        self.expect(self.issuer, '/paired/tickets', changed, 409)
        # A reused paper is rejected.
        reused = dict(order)
        reused['request'] = 'pair-dup'
        self.expect(self.issuer, '/paired/tickets', reused, 409)
        # A fixed color is mandatory.
        no_color = dict(order)
        no_color['request'] = 'pair-nocolor'
        no_color['paper'] = 'P-nocolor'
        no_color['fixed_color'] = None
        self.expect(self.issuer, '/paired/tickets', no_color, 400)
        # Main and backup must differ.
        same = dict(order)
        same['request'] = 'pair-same'
        same['paper'] = 'P-same'
        same['backup'] = 'willow-v1'
        self.expect(self.issuer, '/paired/tickets', same, 400)

    def test_load_unknown_ticket_and_bad_first_receipt(self):
        issued = self.issue_pair()
        ticket = issued['ticket']
        first = self.first_print(ticket, 'v-first')
        first_receipt = first['impression']['receipt']
        # Unknown ticket id.
        self.expect(self.issuer, '/paired/load', {
            'op': 'v-load-x', 'ticket': 'ticket-nope', 'revision': 'willow-v1',
            'first_receipt': first_receipt}, 404)
        # A revision that is not part of the pair.
        self.expect(self.issuer, '/paired/load', {
            'op': 'v-load-r', 'ticket': ticket['id'], 'revision': 'willow-v3',
            'first_receipt': first_receipt}, 409)
        # A first receipt that does not exist.
        self.expect(self.issuer, '/paired/load', {
            'op': 'v-load-fr', 'ticket': ticket['id'], 'revision': 'willow-v1',
            'first_receipt': 'print-nope'}, 404)

    def test_successful_load_op_replays_and_rejects_changed_params(self):
        issued = self.issue_pair()
        ticket = issued['ticket']
        first = self.first_print(ticket, 'v2-first')
        first_receipt = first['impression']['receipt']
        body = {'op': 'v2-load', 'ticket': ticket['id'], 'revision': 'willow-v1',
                'first_receipt': first_receipt}
        self.expect(self.issuer, '/paired/load', body, 200)
        # Identical replay returns the same verdict.
        self.expect(self.issuer, '/paired/load', dict(body), 200)
        # Same op with a changed revision is a conflict.
        changed = dict(body)
        changed['revision'] = 'willow-v2'
        self.expect(self.issuer, '/paired/load', changed, 409)
        # A second op for the same (ticket, revision) is also a conflict.
        other = dict(body)
        other['op'] = 'v2-load-other'
        self.expect(self.issuer, '/paired/load', other, 409)

    def test_b_rejects_paired_routes_on_a_station_and_unknown_ticket(self):
        # The A listener must not accept B-only paired internal routes.
        status, result = request_json(self.a, '/paired/install', {'op': 'x'})
        self.assertEqual(status, 409, result)
        self.assertEqual(result['error'], 'wrong_station')
        status, result = request_json(self.a, '/paired/revoke', {'op': 'x', 'ticket': 't'})
        self.assertEqual(status, 409, result)
        # B reports an unknown paired ticket as 404 on state lookup.
        status, result = request_json(self.b, '/paired/state', key='ticket-missing')
        self.assertEqual(status, 404, result)

    def test_normal_ticket_and_full_sheet_still_work(self):
        # The ordinary single-database flow must be unaffected by the paired work.
        order = {'request': 'plain-1', 'paper': 'plain-paper', 'revision': 'willow-v1',
                 'plans': ['fixed-a', 'fixed-b'], 'fixed_color': OCHRE}
        status, ticket = request_json(self.issuer, '/issue_ticket', order)
        self.assertEqual(status, 200, ticket)
        status, actual_a = request_json(self.a, '/trials', {
            'kind': 'actual', 'id': 'plain-a', 'ticket': ticket['id'],
            'plan': ticket['terms']['plans']['A'], 'station': 'A', 'colors': [OCHRE]})
        self.assertEqual(status, 200, actual_a)
        status, first = request_json(self.a, '/impress', {
            'stage': 'first', 'op': 'plain-first', 'ticket': ticket, 'station': 'A',
            'trial': actual_a['id']})
        self.assertEqual(status, 200, first)
        status, actual_b = request_json(self.a, '/trials', {
            'kind': 'actual', 'id': 'plain-b', 'ticket': ticket['id'],
            'plan': ticket['terms']['plans']['B'], 'station': 'B', 'colors': [OCHRE]})
        self.assertEqual(status, 200, actual_b)
        status, second = request_json(self.a, '/impress', {
            'stage': 'second', 'op': 'plain-second', 'ticket': ticket['id'], 'station': 'B',
            'trial': actual_b['id'], 'half': first['half'], 'handoff': first['handoff']})
        self.assertEqual(status, 200, second)
        # The ordinary collect still requires exactly two receipts.
        status, pending = request_json(self.a, '/collect', {
            'ticket': ticket['id'], 'paper': 'plain-paper',
            'receipts': [first['impression']['receipt']]})
        self.assertEqual(status, 409, pending)
        status, sheet = request_json(self.a, '/collect', {
            'ticket': ticket['id'], 'paper': 'plain-paper',
            'receipts': [first['impression']['receipt'], second['impression']['receipt']]})
        self.assertEqual(status, 200, sheet)
        self.assertEqual(sheet['revision'], 'willow-v1')
