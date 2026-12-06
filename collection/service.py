import argparse
import json
from contextlib import closing
from pathlib import Path

from collection.archive import collect_sheet, initialize_sheets
from collection.readback import lookup_sheet
from edition.lesson import publish_lesson_revision, read_lesson_revision
from edition.revisions import read_revision
from edition.store import initialize_edition
from ink.palette import initialize_palette, read_palette, register_palette
from ink.trial_plan import initialize_trial_plans, load_trial_plan, register_trial_plan
from ink.trial_result import initialize_trial_results, load_trial_result, register_trial_result
from issue.readback import read_ticket
from issue.tickets import initialize_tickets
from paired.archive import collect_paired_sheet, lookup_paired_sheet
from paired.site_b import (install_draft, paired_state, print_paired_second,
                           read_paired_impression, register_paired_actual, revoke_backup)
from paired.store import initialize_issuer_paired, initialize_site_paired
from press.first import print_first
from press.impressions import initialize_impressions, read_impression
from press.join import print_second
from workshop import BusinessError, JsonHandler, connect, identifier, require_fields, serve, station_name, transaction

SAMPLE = Path(__file__).resolve().parents[1] / 'sample.json'


def initialize_workshop(database, station='A'):
    with closing(connect(database)) as db, transaction(db):
        initialize_edition(db)
        initialize_palette(db)
        initialize_trial_plans(db)
        initialize_tickets(db)
        initialize_trial_results(db)
        initialize_impressions(db)
        initialize_sheets(db)
        initialize_issuer_paired(db)
        initialize_site_paired(db)
        db.execute('CREATE TABLE IF NOT EXISTS installed_samples (name TEXT PRIMARY KEY)')
        if station == 'B':
            return
        if db.execute('SELECT 1 FROM installed_samples WHERE name = ?', ('classroom-v1',)).fetchone():
            return
        sample = json.loads(SAMPLE.read_text(encoding='utf-8'))
        publish_lesson_revision(db, sample['proof'])
        register_palette(db, sample['palette'])
        for plan in sample['plans']:
            register_trial_plan(db, plan)
        db.execute('INSERT INTO installed_samples VALUES (?)', ('classroom-v1',))


def register_trial(db, request):
    payload = dict(request)
    kind = payload.pop('kind', None)
    if kind == 'plan':
        return register_trial_plan(db, payload)
    if kind == 'actual':
        require_fields(payload, ('id', 'ticket', 'plan', 'station', 'colors'))
        station = station_name(payload['station'])
        ticket = read_ticket(db, identifier(payload['ticket'], 'ticket'))
        return register_trial_result(db, payload, ticket.terms.plans[station])
    if kind == 'paired-actual':
        return register_paired_actual(db, payload)
    raise BusinessError('invalid_input', 'trial kind must be plan, actual or paired-actual')


def impress(db, request, station, peer):
    payload = dict(request)
    stage = payload.pop('stage', None)
    if stage == 'first':
        return print_first(db, payload)
    if stage == 'second':
        return print_second(db, payload)
    if stage == 'paired-second':
        if station != 'B':
            raise BusinessError('wrong_station', 'paired-second is only accepted at station B', 409)
        return print_paired_second(db, payload)
    raise BusinessError('invalid_input', 'impression stage must be first, second or paired-second')


def collect(db, request, station, peer):
    ticket_id = identifier(request['ticket'], 'ticket')
    is_paired = db.execute('SELECT 1 FROM paired_tickets WHERE id = ?', (ticket_id,)).fetchone()
    if is_paired is not None:
        return collect_paired_sheet(db, request, peer)
    return collect_sheet(db, request)


def lookup(db, sheet_id):
    paired = lookup_paired_sheet(db, sheet_id)
    if paired is not None:
        return paired
    return lookup_sheet(db, sheet_id)


def paired_install(db, request, station):
    if station != 'B':
        raise BusinessError('wrong_station', 'paired install is only accepted at station B', 409)
    return install_draft(db, request)


def paired_revoke(db, request, station):
    if station != 'B':
        raise BusinessError('wrong_station', 'paired revoke is only accepted at station B', 409)
    return revoke_backup(db, request)


def paired_impression_lookup(db, request, station):
    if station != 'B':
        raise BusinessError('wrong_station', 'paired impressions are kept at station B', 409)
    require_fields(request, ('ticket', 'receipt'))
    ticket_id = identifier(request['ticket'], 'ticket')
    body = read_paired_impression(db, identifier(request['receipt'], 'receipt'))
    if body['ticket'] != ticket_id:
        raise BusinessError('wrong_sheet', 'the impression belongs to another ticket', 409)
    return body


class SiteHandler(JsonHandler):
    def do_POST(self):
        station = getattr(self.server, 'station', 'A')
        peer = getattr(self.server, 'pair_peer', None)

        def trial_action(db, body):
            return register_trial(db, body)

        def impress_action(db, body):
            return impress(db, body, station, peer)

        def collect_action(db, body):
            return collect(db, body, station, peer)

        self.run_post({
            '/proof': publish_lesson_revision, '/palette': register_palette,
            '/trials': trial_action, '/impress': impress_action, '/collect': collect_action,
            '/paired/install': lambda db, body: paired_install(db, body, station),
            '/paired/revoke': lambda db, body: paired_revoke(db, body, station),
            '/paired/impression': lambda db, body: paired_impression_lookup(db, body, station),
        })

    def do_GET(self):
        station = getattr(self.server, 'station', 'A')

        def paired_state_lookup(db, ticket_id):
            if station != 'B':
                raise BusinessError('wrong_station', 'paired state is kept at station B', 409)
            return paired_state(db, ticket_id)

        self.run_get({
            '/lesson': read_lesson_revision, '/revision': read_revision, '/palette': read_palette,
            '/trial-plan': load_trial_plan, '/trial-result': load_trial_result,
            '/impression': read_impression, '/lookup': lookup,
            '/paired/state': paired_state_lookup,
        }, counts=workshop_counts)


def workshop_counts(db):
    row = db.execute('''SELECT
        (SELECT COUNT(*) FROM artworks) AS artworks,
        (SELECT COUNT(*) FROM revisions) AS revisions,
        (SELECT COUNT(*) FROM trial_plans) AS plans,
        (SELECT COUNT(*) FROM trial_results) AS trials,
        (SELECT COUNT(*) FROM tickets) AS tickets,
        (SELECT COUNT(*) FROM impressions) AS impressions,
        (SELECT COUNT(*) FROM sheets) AS sheets''').fetchone()
    return dict(row)


def serve_site(database, port=8710, station='A', pair_peer=None):
    serve(SiteHandler, database, port, station=station, pair_peer=pair_peer)


def main():
    parser = argparse.ArgumentParser(description='Initialize or run the classroom site')
    parser.add_argument('action', choices=('init', 'serve'))
    parser.add_argument('--db', required=True)
    parser.add_argument('--port', type=int, default=8710)
    parser.add_argument('--station', choices=('A', 'B'), default='A')
    parser.add_argument('--pair-peer', default=None)
    options = parser.parse_args()
    if options.action == 'init':
        initialize_workshop(options.db, options.station)
    else:
        serve_site(options.db, options.port, options.station, options.pair_peer)


if __name__ == '__main__':
    main()
