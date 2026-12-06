from dataclasses import asdict, dataclass

from press.impressions import read_impression
from workshop import BusinessError, dumps, identifier


@dataclass(frozen=True)
class Handoff:
    receipt: str
    ticket: str
    paper: str
    lesson: str
    revision: str
    station: str
    half: str
    color: str
    sequence: int
    next_station: str
    next_half: str
    next_plan: str


def make_handoff(first):
    if first.sequence != 1 or first.previous is not None or first.continuation is None:
        raise BusinessError('bad_handoff', 'handoff must come from a first impression', 409)
    next_terms = first.continuation
    return Handoff(first.receipt, first.ticket, first.paper, first.lesson, first.revision,
                   first.station, first.half, first.color, first.sequence,
                   next_terms.station, next_terms.half, next_terms.plan)


def half_card(impression):
    return {'receipt': impression.receipt, 'paper': impression.paper,
            'revision': impression.revision, 'half': impression.half}


def resolve_handoff(db, ticket_id, half, handoff):
    if not isinstance(handoff, dict) or not isinstance(half, dict):
        raise BusinessError('bad_handoff', 'both the first half and the handoff are required', 409)
    first = read_impression(db, identifier(handoff.get('receipt'), 'handoff receipt'))
    if first.ticket != ticket_id:
        raise BusinessError('bad_handoff', 'first impression is for a different ticket', 409)
    original = make_handoff(first)
    if dumps(handoff) != dumps(asdict(original)) or dumps(half) != dumps(half_card(first)):
        raise BusinessError('bad_handoff', 'presented half or handoff differs from the first impression', 409)
    return first, original
