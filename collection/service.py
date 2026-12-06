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
from press.first import print_first
from press.impressions import initialize_impressions, read_impression
from press.join import print_second
from workshop import BusinessError, JsonHandler, connect, identifier, require_fields, serve, station_name, transaction

SAMPLE = Path(__file__).resolve().parents[1] / 'sample.json'


def initialize_workshop(database):
    with closing(connect(database)) as db, transaction(db):
        initialize_edition(db)
        initialize_palette(db)
        initialize_trial_plans(db)
        initialize_tickets(db)
        initialize_trial_results(db)
        initialize_impressions(db)
        initialize_sheets(db)
        db.execute('CREATE TABLE IF NOT EXISTS installed_samples (name TEXT PRIMARY KEY)')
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
    raise BusinessError('invalid_input', 'trial kind must be plan or actual')


def impress(db, request):
    payload = dict(request)
    stage = payload.pop('stage', None)
    if stage == 'first':
        return print_first(db, payload)
    if stage == 'second':
        return print_second(db, payload)
    raise BusinessError('invalid_input', 'impression stage must be first or second')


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


class SiteHandler(JsonHandler):
    def do_POST(self):
        self.run_post({'/proof': publish_lesson_revision, '/palette': register_palette,
                       '/trials': register_trial, '/impress': impress, '/collect': collect_sheet})

    def do_GET(self):
        self.run_get({'/lesson': read_lesson_revision, '/revision': read_revision, '/palette': read_palette,
                      '/trial-plan': load_trial_plan, '/trial-result': load_trial_result,
                      '/impression': read_impression, '/lookup': lookup_sheet}, counts=workshop_counts)


def serve_site(database, port=8710):
    serve(SiteHandler, database, port)


def main():
    parser = argparse.ArgumentParser(description='Initialize or run the classroom site')
    parser.add_argument('action', choices=('init', 'serve'))
    parser.add_argument('--db', required=True)
    parser.add_argument('--port', type=int, default=8710)
    options = parser.parse_args()
    if options.action == 'init':
        initialize_workshop(options.db)
    else:
        serve_site(options.db, options.port)


if __name__ == '__main__':
    main()
