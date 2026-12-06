from copy import deepcopy
from urllib.error import URLError

from demo import request_json
from tests.support import BLUE, GREEN, OCHRE, WorkshopCase


class PressTests(WorkshopCase):
    def test_fixed_color_without_issuer(self):
        ticket = self.fixed('offline-fixed')
        first = self.first(ticket, self.actual(ticket, 'A', [OCHRE]))
        self.stop_issuer()
        with self.assertRaises(URLError):
            request_json(self.issuer, '/ticket', key=ticket['id'])
        second = self.second(ticket, self.actual(ticket, 'B', [OCHRE]), first)
        self.assertEqual([(item['impression']['station'], item['impression']['color'], item['impression']['sequence'])
                          for item in (first, second)], [('A', OCHRE, 1), ('B', OCHRE, 2)])
        self.assertEqual(second['impression']['previous'], first['impression']['receipt'])
        self.assertEqual(self.counts()['impressions'], 2)

    def test_safe_first_color(self):
        self.plan('safe-a', 'A', [[BLUE, OCHRE], [GREEN]])
        self.plan('safe-b', 'B', [[OCHRE, GREEN], [BLUE, OCHRE, GREEN]])
        cases = []
        for actual_a, color in (([BLUE, OCHRE], OCHRE), ([GREEN], GREEN)):
            for actual_b in ([OCHRE, GREEN], [BLUE, OCHRE, GREEN]):
                ticket = self.issue(f'safe-{len(cases)}', ('safe-a', 'safe-b'))
                self.assertEqual(ticket['terms']['first_station'], 'A')
                first = self.first(ticket, self.actual(ticket, 'A', actual_a))
                self.assertEqual(first['impression']['color'], color)
                cases.append((ticket, first, actual_b, color))
        self.stop_issuer()
        for ticket, first, actual_b, color in cases:
            with self.subTest(ticket=ticket['request']):
                second = self.second(ticket, self.actual(ticket, 'B', actual_b), first)
                sheet = self.collect(ticket, second, first)
                self.assertEqual([i['color'] for i in sheet['impressions']], [color, color])
                self.assertEqual(sheet['impressions'], [first['impression'], second['impression']])

    def test_follow_actual_color(self):
        ticket = self.issue('follow')
        first = self.first(ticket, self.actual(ticket, 'A', [OCHRE]))
        self.stop_issuer()
        second = self.second(ticket, self.actual(ticket, 'B', [BLUE, OCHRE]), first)
        self.assertEqual(second['impression']['color'], OCHRE)
        self.assertEqual(second['impression']['previous'], first['impression']['receipt'])
        self.assertEqual(self.collect(ticket, first, second)['color'], OCHRE)

    def test_foreign_half_and_retry(self):
        original = self.fixed('own')
        other = self.fixed('foreign')
        original_first = self.first(original, self.actual(original, 'A', [OCHRE]))
        foreign_first = self.first(other, self.actual(other, 'A', [OCHRE]))
        actual = self.actual(original, 'B', [OCHRE])
        before = self.counts()
        self.second(original, actual, foreign_first, status=409, error='bad_handoff')
        mixed = {**original_first, 'half': foreign_first['half']}
        self.second(original, actual, mixed, status=409, error='bad_handoff')
        forged = deepcopy(original_first)
        forged['handoff']['color'] = BLUE
        self.second(original, actual, forged, status=409, error='bad_handoff')
        self.assertEqual(self.counts(), before)
        joined = self.second(original, actual, original_first)
        self.assertEqual(self.second(original, actual, original_first), joined)
        self.assertEqual(joined['impression']['previous'], original_first['impression']['receipt'])
        self.assertEqual(self.counts()['impressions'], before['impressions'] + 1)

    def test_reverse_order(self):
        ticket = self.fixed('reversed')
        actual_b = self.actual(ticket, 'B', [OCHRE])
        self.call('/impress', self.first_body(ticket, actual_b, station='B'), status=409, error='wrong_station')
        missing = {'half': {'receipt': 'not-printed'}, 'handoff': {'receipt': 'not-printed'}}
        self.second(ticket, actual_b, missing, status=404, error='unknown_impression')
        self.assertEqual(self.counts()['impressions'], 0)
        actual_a = self.actual(ticket, 'A', [OCHRE])
        tampered = deepcopy(ticket)
        tampered['terms']['halves']['A'] = 'extra-half'
        self.call('/impress', self.first_body(tampered, actual_a), status=409, error='wrong_ticket')
        self.assertEqual(self.counts()['impressions'], 0)
        first = self.first(ticket, actual_a)
        self.second(ticket, actual_a, first, status=409, error='wrong_station')
        self.assertEqual(self.counts()['impressions'], 1)

    def test_persistent_retry(self):
        ticket = self.fixed('persistent-print')
        trial_a = self.actual(ticket, 'A', [OCHRE])
        trial_b = self.actual(ticket, 'B', [OCHRE])
        first = self.first(ticket, trial_a)
        second_request = self.second_body(ticket, trial_b, first)
        original = self.call('/impress', second_request)
        another_trial = self.actual(ticket, 'B', [OCHRE], name='another-trial')
        self.stop_issuer()
        self.restart_site()
        before = self.counts()
        self.assertEqual(self.first(ticket, trial_a), first)
        self.assertEqual(self.call('/impress', second_request), original)
        self.call('/impress', {**second_request, 'trial': another_trial['id']},
                  status=409, error='operation_conflict')
        self.call('/impress', {**second_request, 'op': 'another-operation'},
                  status=409, error='already_printed')
        self.assertEqual(self.call('/impression', key=original['impression']['receipt']), original['impression'])
        self.assertEqual(self.counts(), before)
        self.assertEqual(before['impressions'], 2)
