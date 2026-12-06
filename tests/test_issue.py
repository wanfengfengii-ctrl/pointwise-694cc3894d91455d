from collection.service import initialize_workshop
from tests.support import BLUE, CYAN, OCHRE, WorkshopCase


class IssueTests(WorkshopCase):
    def test_only_one_order(self):
        ticket = self.issue('unique-order')
        self.assertEqual(ticket['terms']['first_station'], 'A')
        self.assertEqual(ticket['terms']['safe_colors'], [BLUE, OCHRE])
        self.assertEqual(self.issue('unique-order', ('candidate-b', 'candidate-a')), ticket)
        self.assertEqual(self.counts()['tickets'], 1)
        for color in (BLUE, OCHRE):
            with self.subTest(color=color):
                order = self.issue('unique-' + color)
                sheet, _, _ = self.finish(order, [color], [BLUE, OCHRE])
                self.assertEqual([(i['station'], i['color'], i['sequence']) for i in sheet['impressions']],
                                 [('A', color, 1), ('B', color, 2)])

    def test_reversed_stations(self):
        self.plan('b-must-start', 'B', [[BLUE], [OCHRE]])
        self.plan('a-receives', 'A', [[OCHRE, BLUE]])
        for color in (BLUE, OCHRE):
            with self.subTest(color=color):
                ticket = self.issue('reverse-' + color, ('a-receives', 'b-must-start'))
                self.assertEqual(ticket['terms']['first_station'], 'B')
                sheet, _, _ = self.finish(ticket, [BLUE, OCHRE], [color])
                self.assertEqual([(i['station'], i['half'], i['color']) for i in sheet['impressions']],
                                 [('B', 'willow-east', color), ('A', 'willow-west', color)])

    def test_request_identity(self):
        request = self.order_body('identity')
        ticket = self.call('/issue_ticket', request, issuer=True)
        self.assertEqual(self.call('/issue_ticket', {**request, 'fixed_color': None}, issuer=True), ticket)
        self.call('/issue_ticket', {**request, 'paper': 'different-paper'}, issuer=True,
                  status=409, error='request_conflict')
        self.call('/issue_ticket', {**request, 'request': 'different-request'}, issuer=True,
                  status=409, error='paper_already_issued')
        self.assertEqual(self.call('/ticket', key=ticket['id'], issuer=True), ticket)
        self.assertEqual(self.call('/issue-request', key='identity', issuer=True), ticket)
        self.assertEqual(self.counts()['tickets'], 1)

    def test_reinitialize_preserves_ticket(self):
        ticket = self.fixed('persistent-ticket')
        initialize_workshop(self.database)
        self.assertEqual(self.fixed('persistent-ticket'), ticket)
        self.assertEqual(self.call('/issue-request', key='persistent-ticket', issuer=True), ticket)
        self.assertEqual(self.counts()['tickets'], 1)

    def test_actual_declared_set(self):
        ticket = self.issue('actual-membership')
        before = self.counts()
        self.actual(ticket, 'A', [BLUE, OCHRE], status=409, error='undeclared_trial')
        self.call('/trial-result', key='actual-membership-actual-A', status=404, error='unknown_trial')
        self.assertEqual(self.counts(), before)
        actual = self.actual(ticket, 'A', [OCHRE, OCHRE])
        self.assertEqual((actual['plan'], actual['colors']), ('candidate-a', [OCHRE]))
        different_ticket = self.issue('different-ticket')
        self.first(different_ticket, actual, status=409, error='wrong_trial')
        self.assertEqual(self.counts()['impressions'], 0)
        self.assertEqual(self.first(ticket, actual)['impression']['color'], OCHRE)

    def test_no_compatible_order(self):
        self.plan('blue-cyan', 'A', [[BLUE, CYAN]])
        self.plan('blue-or-ochre', 'B', [[BLUE], [OCHRE]])
        self.issue('impossible', ('blue-cyan', 'blue-or-ochre'), status=409, error='unprintable')
        self.call('/issue-request', key='impossible', issuer=True, status=404, error='unknown_request')
        self.assertEqual(self.counts()['tickets'], 0)

    def test_independent_reveals(self):
        self.plan('uncertain-a', 'A', [[BLUE, OCHRE], [BLUE, CYAN]])
        self.plan('uncertain-b', 'B', [[BLUE], [OCHRE]])
        before = self.counts()
        self.issue('independent', ('uncertain-a', 'uncertain-b'), status=409, error='unprintable')
        self.call('/issue-request', key='independent', issuer=True, status=404, error='unknown_request')
        self.assertEqual(self.counts(), before)

    def test_fixed_color_covers_all_results(self):
        self.issue('unsafe-fixed', fixed=OCHRE, status=409, error='unprintable')
        self.assertEqual(self.counts()['tickets'], 0)
