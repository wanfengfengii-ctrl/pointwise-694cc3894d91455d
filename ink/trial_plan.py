import json
from dataclasses import dataclass

from edition.revisions import read_revision
from ink.palette import normalize_colors, read_palette
from workshop import BusinessError, dumps, identifier, require_fields, station_name


@dataclass(frozen=True)
class TrialPlan:
    id: str
    lesson: str
    revision: str
    station: str
    options: tuple[tuple[str, ...], ...]


def initialize_trial_plans(db):
    db.execute('''CREATE TABLE IF NOT EXISTS trial_plans (
        id TEXT PRIMARY KEY,
        lesson TEXT NOT NULL REFERENCES lessons(id),
        revision TEXT NOT NULL REFERENCES revisions(id),
        station TEXT NOT NULL CHECK(station IN ('A', 'B')),
        options TEXT NOT NULL
    )''')


def plan_from_row(row):
    options = tuple(tuple(option) for option in json.loads(row['options']))
    return TrialPlan(row['id'], row['lesson'], row['revision'], row['station'], options)


def load_trial_plan(db, plan_id):
    row = db.execute('SELECT * FROM trial_plans WHERE id = ?', (plan_id,)).fetchone()
    if row is None:
        raise BusinessError('unknown_plan', 'trial plan does not exist', 404)
    return plan_from_row(row)


def register_trial_plan(db, request):
    require_fields(request, ('id', 'lesson', 'revision', 'station', 'options'))
    plan_id = identifier(request['id'], 'id')
    lesson = identifier(request['lesson'], 'lesson')
    revision = read_revision(db, identifier(request['revision'], 'revision'))
    station = station_name(request['station'])
    if revision.lesson != lesson:
        raise BusinessError('wrong_revision', 'revision belongs to a different lesson', 409)
    raw_options = request['options']
    if not isinstance(raw_options, list) or not raw_options:
        raise BusinessError('invalid_options', 'a nonempty array of possible trials is required')
    palette = read_palette(db, lesson)
    options = tuple(sorted({normalize_colors(option, palette) for option in raw_options}))
    plan = TrialPlan(plan_id, lesson, revision.id, station, options)
    row = db.execute('SELECT * FROM trial_plans WHERE id = ?', (plan.id,)).fetchone()
    if row is None:
        db.execute('INSERT INTO trial_plans VALUES (?, ?, ?, ?, ?)',
                   (plan.id, plan.lesson, plan.revision, plan.station, dumps(plan.options)))
    elif plan_from_row(row) != plan:
        raise BusinessError('plan_conflict', 'trial plan name already has different content', 409)
    return plan
