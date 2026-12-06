from dataclasses import asdict, dataclass

from ink.eligibility import require_station_trial
from ink.trial_result import TrialResult
from issue.readback import Ticket, read_ticket
from workshop import BusinessError, dumps, identifier, station_name


@dataclass(frozen=True)
class FirstIntake:
    ticket: Ticket
    station: str
    trial: TrialResult
    half: str


def accept_first_ticket(db, presented, raw_station, raw_trial):
    if not isinstance(presented, dict):
        raise BusinessError('invalid_input', 'first printing requires the issued ticket object')
    ticket = read_ticket(db, identifier(presented.get('id'), 'ticket id'))
    if dumps(presented) != dumps(asdict(ticket)):
        raise BusinessError('wrong_ticket', 'presented ticket differs from the issued copy', 409)
    station = station_name(raw_station)
    terms = ticket.terms
    if station != terms.first_station:
        raise BusinessError('wrong_station', 'only the assigned first station may start', 409)
    trial = require_station_trial(db, identifier(raw_trial, 'trial'), ticket=ticket.id,
                                  station=station, plan=terms.plans[station],
                                  revision=terms.revision, lesson=terms.lesson)
    return FirstIntake(ticket, station, trial, terms.halves[station])
