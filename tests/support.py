import unittest
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

from collection.service import SiteHandler, initialize_workshop
from demo import request_json, running_server
from issue.service import IssuerHandler

BLUE, OCHRE, GREEN, CYAN = '蓝', '赭', '绿', '青'


class WorkshopCase(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory(prefix='qingting-test-'))
        self.database = Path(directory) / 'workshop.sqlite'
        initialize_workshop(self.database)
        self.site_context = self.enterContext(ExitStack())
        self.issuer_context = self.enterContext(ExitStack())
        self.restart_site()
        self.issuer = self.issuer_context.enter_context(running_server(IssuerHandler, self.database))

    def restart_site(self):
        self.site_context.close()
        self.site = self.site_context.enter_context(running_server(SiteHandler, self.database))

    def stop_issuer(self):
        self.issuer_context.close()

    def call(self, path, body=None, *, key=None, issuer=False, status=200, error=None):
        actual_status, result = request_json(self.issuer if issuer else self.site, path, body, key=key)
        self.assertEqual(actual_status, status, result)
        if error is not None:
            self.assertEqual(result['error'], error, result)
        return result

    def counts(self):
        return self.call('/counts')

    def proof_body(self, name, *, seam_a='join', seam_b='join'):
        return {'lesson': 'morning', 'revision': name, 'artwork': name + '-art',
                'halves': {'A': {'id': name + '-west', 'seam': seam_a},
                           'B': {'id': name + '-east', 'seam': seam_b}}}

    def plan(self, plan_id, station, options, *, revision='willow-v1', **response):
        return self.call('/trials', {'kind': 'plan', 'id': plan_id, 'lesson': 'morning',
                                    'revision': revision, 'station': station, 'options': options}, **response)

    def order_body(self, name, plans=('candidate-a', 'candidate-b'), *, revision='willow-v1', fixed=None):
        request = {'request': name, 'paper': f'paper-{name}', 'revision': revision, 'plans': list(plans)}
        if fixed is not None:
            request['fixed_color'] = fixed
        return request

    def issue(self, name, plans=('candidate-a', 'candidate-b'), *, revision='willow-v1', fixed=None, **response):
        request = self.order_body(name, plans, revision=revision, fixed=fixed)
        return self.call('/issue_ticket', request, issuer=True, **response)

    def fixed(self, name):
        return self.issue(name, ('fixed-a', 'fixed-b'), fixed=OCHRE)

    def actual(self, ticket, station, colors, *, name=None, **response):
        return self.call('/trials', {'kind': 'actual', 'id': name or f'{ticket["request"]}-actual-{station}',
                                    'ticket': ticket['id'], 'plan': ticket['terms']['plans'][station],
                                    'station': station, 'colors': colors}, **response)

    def first_body(self, ticket, trial, *, station=None):
        return {'stage': 'first', 'op': f'{ticket["request"]}-first', 'ticket': ticket,
                'station': station or ticket['terms']['first_station'], 'trial': trial['id']}

    def first(self, ticket, trial, **response):
        return self.call('/impress', self.first_body(ticket, trial), **response)

    def second_body(self, ticket, trial, first):
        return {'stage': 'second', 'op': f'{ticket["request"]}-second', 'ticket': ticket['id'],
                'station': trial['station'], 'trial': trial['id'], 'half': first['half'], 'handoff': first['handoff']}

    def second(self, ticket, trial, first, **response):
        return self.call('/impress', self.second_body(ticket, trial, first), **response)

    def collect(self, ticket, *prints, **response):
        return self.call('/collect', {'ticket': ticket['id'], 'paper': ticket['terms']['paper'],
                                      'receipts': [item['impression']['receipt'] for item in prints]}, **response)

    def finish(self, ticket, actual_a, actual_b):
        actual = {'A': actual_a, 'B': actual_b}
        first_station = ticket['terms']['first_station']
        second_station = 'B' if first_station == 'A' else 'A'
        first = self.first(ticket, self.actual(ticket, first_station, actual[first_station]))
        second = self.second(ticket, self.actual(ticket, second_station, actual[second_station]), first)
        return self.collect(ticket, second, first), first, second
