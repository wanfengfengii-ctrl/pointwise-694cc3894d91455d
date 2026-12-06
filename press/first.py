from dataclasses import asdict

from press.handoff import half_card, make_handoff
from press.impressions import Continuation, Impression, record_impression, replay_impression
from press.intake import accept_first_ticket
from workshop import BusinessError, identifier, require_fields, stable_id


def first_response(impression):
    return {'impression': asdict(impression), 'half': half_card(impression),
            'handoff': asdict(make_handoff(impression))}


def print_first(db, request):
    require_fields(request, ('op', 'ticket', 'station', 'trial'))
    op = identifier(request['op'], 'op')
    replay = replay_impression(db, op, 'first', request)
    if replay is not None:
        return first_response(replay)
    intake = accept_first_ticket(db, request['ticket'], request['station'], request['trial'])
    terms = intake.ticket.terms
    available = set(intake.trial.colors).intersection(terms.safe_colors)
    if terms.fixed_color is not None:
        available.intersection_update({terms.fixed_color})
    if not available:
        raise BusinessError('no_first_color', 'no actual color satisfies the issued commitment', 409)
    second = terms.second_station
    impression = Impression(stable_id('print', op), op, intake.ticket.id, terms.paper,
                            terms.lesson, terms.revision, intake.station, intake.half, min(available),
                            1, intake.trial.id, intake.trial.plan, None,
                            Continuation(second, terms.halves[second], terms.plans[second]))
    saved = record_impression(db, impression, 'first', request)
    return first_response(saved)
