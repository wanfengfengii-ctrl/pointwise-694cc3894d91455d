from tests.support import BLUE, OCHRE, WorkshopCase


class WorkdayTests(WorkshopCase):
    def test_candidate_workday_uses_issued_direction_through_lookup(self):
        proof = {'lesson': 'afternoon', 'artwork': 'bridge-art', 'revision': 'bridge-1',
                 'halves': {'A': {'id': 'bridge-west', 'seam': 'arch'},
                            'B': {'id': 'bridge-east', 'seam': 'arch'}}}
        self.call('/proof', proof)
        self.call('/palette', {'lesson': 'afternoon', 'colors': [BLUE, OCHRE]})
        for station, options in (('A', [[BLUE, OCHRE]]), ('B', [[BLUE], [OCHRE]])):
            self.call('/trials', {'kind': 'plan', 'id': f'bridge-{station}', 'lesson': 'afternoon',
                                  'revision': 'bridge-1', 'station': station, 'options': options})
        ticket = self.issue('bridge-sample', ('bridge-A', 'bridge-B'), revision='bridge-1')
        self.assertEqual(ticket['terms']['first_station'], 'B')
        first = self.first(ticket, self.actual(ticket, 'B', [OCHRE]))
        self.assertEqual(self.counts()['trials'], 1)
        self.stop_issuer()
        second = self.second(ticket, self.actual(ticket, 'A', [BLUE, OCHRE]), first)
        filed = self.collect(ticket, second, first)
        self.restart_site()
        recovered = self.call('/lookup', key=filed['id'])
        facts = [(entry['station'], entry['half'], entry['color'], entry['sequence'])
                 for entry in recovered['impressions']]
        self.assertEqual(facts, [('B', 'bridge-east', OCHRE, 1), ('A', 'bridge-west', OCHRE, 2)])
        self.assertEqual(recovered['impressions'], [first['impression'], second['impression']])
        self.assertEqual((recovered['lesson'], recovered['revision']), ('afternoon', 'bridge-1'))
        self.assertEqual(recovered, filed)
