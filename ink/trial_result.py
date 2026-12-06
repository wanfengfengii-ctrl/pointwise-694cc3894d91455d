import json
from dataclasses import dataclass

from ink.palette import normalize_colors, read_palette
from ink.trial_plan import load_trial_plan
from workshop import BusinessError, dumps, identifier, require_fields, station_name


@dataclass(frozen=True)
class TrialResult:
    id: str
    ticket: str
    plan: str
    lesson: str
    revision: str
    station: str
    colors: tuple[str, ...]


def initialize_trial_results(db):
    db.execute('''CREATE TABLE IF NOT EXISTS trial_results (
        id TEXT PRIMARY KEY,
        ticket TEXT NOT NULL REFERENCES tickets(id),
        plan TEXT NOT NULL REFERENCES trial_plans(id),
        colors TEXT NOT NULL
    )''')


def result_from_row(db, row):
    plan = load_trial_plan(db, row['plan'])
    return TrialResult(row['id'], row['ticket'], plan.id, plan.lesson, plan.revision,
                       plan.station, tuple(json.loads(row['colors'])))


def load_trial_result(db, result_id):
    row = db.execute('SELECT * FROM trial_results WHERE id = ?', (result_id,)).fetchone()
    if row is None:
        raise BusinessError('unknown_trial', 'actual trial does not exist', 404)
    return result_from_row(db, row)


def register_trial_result(db, request, expected_plan):
    require_fields(request, ('id', 'ticket', 'plan', 'station', 'colors'))
    result_id = identifier(request['id'], 'id')
    ticket = identifier(request['ticket'], 'ticket')
    plan_id = identifier(request['plan'], 'plan')
    station = station_name(request['station'])
    if plan_id != expected_plan:
        raise BusinessError('wrong_trial', 'trial plan differs from the issued station plan', 409)
    plan = load_trial_plan(db, plan_id)
    if plan.station != station:
        raise BusinessError('wrong_trial', 'trial plan belongs to a different station', 409)
    colors = normalize_colors(request['colors'], read_palette(db, plan.lesson))
    if colors not in plan.options:
        raise BusinessError('undeclared_trial', 'actual colors must equal one declared set', 409)
    actual = TrialResult(result_id, ticket, plan.id, plan.lesson, plan.revision, station, colors)
    row = db.execute('SELECT * FROM trial_results WHERE id = ?', (result_id,)).fetchone()
    if row is None:
        db.execute('INSERT INTO trial_results VALUES (?, ?, ?, ?)', (result_id, ticket, plan.id, dumps(colors)))
    elif result_from_row(db, row) != actual:
        raise BusinessError('trial_conflict', 'actual trial name already has different content', 409)
    return actual
