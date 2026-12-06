import unittest
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

from collection.service import SiteHandler, initialize_workshop
from demo import request_json, running_server
from issue.service import IssuerHandler
from paired_lab import Relay, alternate_proof

OCHRE = '赭'
MAIN_PROOF = {
    'lesson': 'morning', 'artwork': 'willow-art', 'revision': 'willow-v1',
    'halves': {'A': {'id': 'willow-west', 'seam': 'river-notch'},
               'B': {'id': 'willow-east', 'seam': 'river-notch'}}}
MAIN_B_PLAN = {'kind': 'plan', 'id': 'fixed-b', 'lesson': 'morning', 'revision': 'willow-v1',
               'station': 'B', 'options': [[OCHRE]]}
ALT_PLAN = {'kind': 'plan', 'id': 'alt-b', 'lesson': 'morning', 'revision': 'willow-v2',
            'station': 'B', 'options': [[OCHRE]]}
PAIR_ORDER = {'request': 'pair-1', 'paper': 'P', 'main': 'willow-v1', 'backup': 'willow-v2',
              'fixed_color': OCHRE, 'a_plan': 'fixed-a', 'main_b_plan': 'fixed-b',
              'backup_b_plan': 'alt-b'}


class PairedCase(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory(prefix='qingting-paired-'))
        self.a_db = Path(directory) / 'A.sqlite'
        self.b_db = Path(directory) / 'B.sqlite'
        initialize_workshop(self.a_db, 'A')
        initialize_workshop(self.b_db, 'B')
        self.stack = self.enterContext(ExitStack())
        self.b = self.stack.enter_context(running_server(SiteHandler, self.b_db, station='B'))
        self.relay = Relay(self.b)
        self.link = self.stack.enter_context(running_server(self.relay.handler(), None))
        self.a = self.stack.enter_context(
            running_server(SiteHandler, self.a_db, pair_peer=self.link))
        self.issuer = self.stack.enter_context(
            running_server(IssuerHandler, self.a_db, pair_peer=self.link))
        self._prepare_backup()

    def _prepare_backup(self):
        proof = alternate_proof('willow-v2')
        alt_plan = dict(ALT_PLAN)
        # The backup draft and its B plan are frozen/registered at A, then mirrored to B.
        self.expect(self.a, '/proof', proof, 200)
        self.expect(self.a, '/trials', alt_plan, 200)
        # B is an independent database: register the shared main draft, palette and both B plans.
        self.expect(self.b, '/proof', dict(MAIN_PROOF), 200)
        self.expect(self.b, '/palette', {'lesson': 'morning', 'colors': ['蓝', OCHRE, '绿', '青']}, 200)
        self.expect(self.b, '/trials', dict(MAIN_B_PLAN), 200)
        self.expect(self.b, '/proof', proof, 200)
        self.expect(self.b, '/trials', alt_plan, 200)

    def expect(self, base, path, body, status):
        actual, result = request_json(base, path, body)
        self.assertEqual(actual, status, (path, result))
        return result

    def get(self, base, path, key, status=200):
        actual, result = request_json(base, path, key=key)
        self.assertEqual(actual, status, (path, result))
        return result

    def reopen_b(self, *, peer=None):
        """Open a fresh listener against the same independent B database."""
        return self.stack.enter_context(
            running_server(SiteHandler, self.b_db, station='B', pair_peer=peer))

    def issue_pair(self, order=None):
        return self.expect(self.issuer, '/paired/tickets', order or dict(PAIR_ORDER), 200)

    def first_print(self, ticket, op):
        actual = self.expect(self.a, '/trials', {
            'kind': 'actual', 'id': f'{ticket["request"]}-a-actual', 'ticket': ticket['id'],
            'plan': ticket['terms']['plans']['A'], 'station': 'A', 'colors': [OCHRE]}, 200)
        return self.expect(self.a, '/impress', {
            'stage': 'first', 'op': op, 'ticket': ticket, 'station': 'A',
            'trial': actual['id']}, 200)

    def load(self, op, ticket_id, revision, first_receipt, status=200):
        return self.expect(self.issuer, '/paired/load', {
            'op': op, 'ticket': ticket_id, 'revision': revision,
            'first_receipt': first_receipt}, status)

    def b_actual(self, result_id, ticket_id, revision, plan):
        return self.expect(self.b, '/trials', {
            'kind': 'paired-actual', 'id': result_id, 'ticket': ticket_id, 'station': 'B',
            'revision': revision, 'plan': plan, 'colors': [OCHRE]}, 200)

    def b_second(self, op, ticket_id, revision, trial_id, first_receipt, status=200):
        return self.expect(self.b, '/impress', {
            'stage': 'paired-second', 'op': op, 'ticket': ticket_id, 'station': 'B',
            'revision': revision, 'trial': trial_id, 'first_receipt': first_receipt}, status)

    def collect(self, body, status):
        return self.expect(self.a, '/collect', body, status)
