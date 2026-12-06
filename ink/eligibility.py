from ink.trial_plan import load_trial_plan
from ink.trial_result import load_trial_result
from workshop import BusinessError, STATIONS


def load_issue_plans(db, revision, plan_ids):
    by_station = {}
    for plan_id in plan_ids:
        plan = load_trial_plan(db, plan_id)
        if plan.lesson != revision.lesson or plan.revision != revision.id:
            raise BusinessError('wrong_plan', 'both declarations must match the frozen revision and lesson', 409)
        if plan.station in by_station:
            raise BusinessError('wrong_plan', 'one declaration per station is required', 409)
        by_station[plan.station] = plan
    if set(by_station) != set(STATIONS):
        raise BusinessError('wrong_plan', 'one declaration per station is required', 409)
    return by_station


def require_station_trial(db, trial_id, *, ticket, station, plan, revision, lesson):
    trial = load_trial_result(db, trial_id)
    if (trial.ticket, trial.station, trial.plan, trial.revision, trial.lesson) != (
            ticket, station, plan, revision, lesson):
        raise BusinessError('wrong_trial', 'actual trial is not for this ticket and station', 409)
    return trial
