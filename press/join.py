from dataclasses import asdict

from ink.eligibility import require_station_trial
from press.handoff import resolve_handoff
from press.impressions import Impression, record_impression, replay_impression
from workshop import BusinessError, identifier, require_fields, stable_id, station_name


def print_second(db, request):
    require_fields(request, ('op', 'ticket', 'station', 'trial', 'half', 'handoff'))
    op = identifier(request['op'], 'op')
    replay = replay_impression(db, op, 'second', request)
    if replay is not None:
        return {'impression': asdict(replay)}
    ticket_id = identifier(request['ticket'], 'ticket')
    first, handoff = resolve_handoff(db, ticket_id, request['half'], request['handoff'])
    station = station_name(request['station'])
    if station != handoff.next_station:
        raise BusinessError('wrong_station', 'only the assigned second station may join', 409)
    trial = require_station_trial(db, identifier(request['trial'], 'trial'), ticket=first.ticket,
                                  station=station, plan=handoff.next_plan,
                                  revision=first.revision, lesson=first.lesson)
    if first.color not in trial.colors:
        raise BusinessError('no_join_color', 'actual trial cannot continue the first impression color', 409)
    impression = Impression(stable_id('print', op), op, first.ticket, first.paper, first.lesson,
                            first.revision, station, handoff.next_half, first.color, 2,
                            trial.id, trial.plan, first.receipt, None)
    saved = record_impression(db, impression, 'second', request)
    return {'impression': asdict(saved)}
