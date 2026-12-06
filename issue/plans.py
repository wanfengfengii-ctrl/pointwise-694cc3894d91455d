from dataclasses import dataclass

from edition.revisions import read_revision
from ink.eligibility import load_issue_plans
from ink.palette import normalize_colors, read_palette
from issue.feasibility import evaluate_directions
from workshop import BusinessError, STATIONS, identifier, require_fields


@dataclass(frozen=True)
class TicketTerms:
    paper: str
    lesson: str
    revision: str
    first_station: str
    plans: dict[str, str]
    halves: dict[str, str]
    safe_colors: tuple[str, ...]
    fixed_color: str | None

    @property
    def second_station(self):
        return next(station for station in STATIONS if station != self.first_station)


def normalize_issue_request(request):
    require_fields(request, ('request', 'paper', 'revision', 'plans'), ('fixed_color',))
    raw_plans = request['plans']
    if not isinstance(raw_plans, list) or len(raw_plans) != 2:
        raise BusinessError('invalid_input', 'exactly two trial plan names are required')
    plans = sorted(identifier(plan, 'plan') for plan in raw_plans)
    if plans[0] == plans[1]:
        raise BusinessError('invalid_input', 'the two trial plan names must be distinct')
    fixed = request.get('fixed_color')
    if fixed is not None:
        fixed = identifier(fixed, 'fixed_color')
    return {
        'request': identifier(request['request'], 'request'),
        'paper': identifier(request['paper'], 'paper'),
        'revision': identifier(request['revision'], 'revision'),
        'plans': plans,
        'fixed_color': fixed,
    }


def select_issue_plan(db, request):
    revision = read_revision(db, request['revision'])
    plans = load_issue_plans(db, revision, request['plans'])
    fixed = request['fixed_color']
    if fixed is not None:
        normalize_colors([fixed], read_palette(db, revision.lesson))
    offers = evaluate_directions(plans, fixed)
    if not offers:
        raise BusinessError('unprintable', 'neither printing order can guarantee the seam', 409)
    selected = offers[0]
    return TicketTerms(request['paper'], revision.lesson, revision.id, selected.first,
                       {station: plans[station].id for station in STATIONS}, revision.halves,
                       selected.safe_colors, fixed)
