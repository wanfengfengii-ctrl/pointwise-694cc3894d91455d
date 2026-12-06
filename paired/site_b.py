"""Business logic executed by the independent B site for paired continuation."""
import json
from dataclasses import asdict, dataclass

from edition.revisions import read_revision
from ink.palette import normalize_colors, read_palette
from ink.trial_plan import load_trial_plan
from workshop import BusinessError, dumps, identifier, require_fields, stable_id, station_name


@dataclass(frozen=True)
class PairedTrialResult:
    id: str
    ticket: str
    plan: str
    lesson: str
    revision: str
    station: str
    colors: tuple[str, ...]


@dataclass(frozen=True)
class PairedImpression:
    receipt: str
    op: str
    ticket: str
    paper: str
    lesson: str
    revision: str
    station: str
    half: str
    color: str
    sequence: int
    trial: str
    plan: str
    previous: str | None
    continuation: None


def _remote_ticket(db, ticket_id):
    row = db.execute('SELECT * FROM paired_remote_tickets WHERE ticket = ?', (ticket_id,)).fetchone()
    if row is None:
        raise BusinessError('unknown_ticket', 'paired ticket is not installed on this site', 404)
    return row


def _is_revoked(db, ticket_id):
    return db.execute('SELECT 1 FROM paired_revocations WHERE ticket = ?',
                      (ticket_id,)).fetchone() is not None


def _printed(db, ticket_id):
    return db.execute('SELECT body FROM paired_impressions WHERE ticket = ?',
                      (ticket_id,)).fetchone()


def install_draft(db, request):
    require_fields(request, ('op', 'ticket', 'paper', 'lesson', 'revision', 'first_receipt', 'plan',
                             'fixed_color', 'main_revision', 'backup_revision',
                             'main_b_plan', 'backup_b_plan'))
    op = identifier(request['op'], 'op')
    ticket_id = identifier(request['ticket'], 'ticket')
    paper = identifier(request['paper'], 'paper')
    lesson = identifier(request['lesson'], 'lesson')
    revision = identifier(request['revision'], 'revision')
    first_receipt = identifier(request['first_receipt'], 'first_receipt')
    plan_id = identifier(request['plan'], 'plan')
    fixed = identifier(request['fixed_color'], 'fixed_color')
    main_revision = identifier(request['main_revision'], 'main_revision')
    backup_revision = identifier(request['backup_revision'], 'backup_revision')
    main_b_plan = identifier(request['main_b_plan'], 'main_b_plan')
    backup_b_plan = identifier(request['backup_b_plan'], 'backup_b_plan')
    identity = dumps(request)

    replay = db.execute('SELECT identity FROM paired_installs WHERE op = ?', (op,)).fetchone()
    if replay is not None:
        if replay['identity'] != identity:
            raise BusinessError('operation_conflict',
                                'install operation was used with different arguments', 409)
        return {'op': op, 'ticket': ticket_id, 'revision': revision,
                'first_receipt': first_receipt}

    frozen = read_revision(db, revision)
    if frozen.lesson != lesson:
        raise BusinessError('wrong_revision', 'revision belongs to a different lesson', 409)
    plan = load_trial_plan(db, plan_id)
    if plan.lesson != lesson or plan.revision != revision or plan.station != 'B':
        raise BusinessError('wrong_plan', 'the B plan must match the installed revision', 409)
    if any(fixed not in option for option in plan.options):
        raise BusinessError('unprintable', 'the B plan cannot always print the fixed color', 409)
    normalize_colors([fixed], read_palette(db, lesson))

    remote = db.execute('SELECT * FROM paired_remote_tickets WHERE ticket = ?',
                        (ticket_id,)).fetchone()
    remote_identity = {
        'ticket': ticket_id, 'paper': paper, 'lesson': lesson,
        'main_revision': main_revision, 'backup_revision': backup_revision,
        'fixed_color': fixed, 'main_b_plan': main_b_plan, 'backup_b_plan': backup_b_plan,
    }
    if remote is None:
        db.execute('''INSERT INTO paired_remote_tickets
            (ticket, paper, lesson, main_revision, backup_revision, fixed_color,
             main_b_plan, backup_b_plan, identity)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                   (ticket_id, paper, lesson, main_revision, backup_revision, fixed,
                    main_b_plan, backup_b_plan, dumps(remote_identity)))
    elif remote['identity'] != dumps(remote_identity):
        raise BusinessError('request_conflict', 'ticket details differ from the installed copy', 409)

    if revision == backup_revision and _is_revoked(db, ticket_id):
        raise BusinessError('withdrawn', 'the backup qualification has been withdrawn', 409)

    duplicate = db.execute('SELECT op FROM paired_installs WHERE ticket = ? AND revision = ?',
                           (ticket_id, revision)).fetchone()
    if duplicate is not None:
        raise BusinessError('operation_conflict',
                            'this draft is already installed under another operation', 409)
    db.execute('INSERT INTO paired_installs VALUES (?, ?, ?, ?, ?, ?)',
               (op, ticket_id, revision, first_receipt, plan_id, identity))
    response = {'op': op, 'ticket': ticket_id, 'revision': revision,
                'first_receipt': first_receipt, 'printed_revision': None, 'second_receipt': None}
    printed = _printed(db, ticket_id)
    if printed is not None:
        body = json.loads(printed['body'])
        response['printed_revision'] = body['revision']
        response['second_receipt'] = body['receipt']
    return response


def revoke_backup(db, request):
    require_fields(request, ('op', 'ticket'))
    op = identifier(request['op'], 'op')
    ticket_id = identifier(request['ticket'], 'ticket')
    identity = dumps({'op': op, 'ticket': ticket_id})

    existing_op = db.execute('SELECT identity FROM paired_revocations WHERE op = ?', (op,)).fetchone()
    if existing_op is not None:
        if existing_op['identity'] != identity:
            raise BusinessError('operation_conflict',
                                'revoke operation was used with different arguments', 409)
    remote = _remote_ticket(db, ticket_id)

    # A printed backup makes the withdrawal impossible: return a 409 carrying the join evidence.
    backup_print = None
    if remote is not None:
        backup_print = db.execute('''SELECT body FROM paired_impressions
            WHERE ticket = ? AND revision = ?''',
                                  (ticket_id, remote['backup_revision'])).fetchone()
    if backup_print is not None:
        body = json.loads(backup_print['body'])
        raise BusinessError('backup_printed', 'the backup has already been printed', 409,
                            extra={'printed_revision': body['revision'],
                                   'second_receipt': body['receipt']})

    # The backup is not printed: the withdrawal stands. Replaying an existing op is idempotent.
    revocation = db.execute('SELECT op FROM paired_revocations WHERE ticket = ?',
                            (ticket_id,)).fetchone()
    if revocation is None:
        db.execute('INSERT INTO paired_revocations VALUES (?, ?, ?)', (op, ticket_id, identity))

    response = {'op': op, 'ticket': ticket_id, 'revocation': 'withdrawn',
                'printed_revision': None, 'second_receipt': None}
    # If the main draft was already joined, this is a used withdrawal that still succeeds.
    main_print = None
    if remote is not None:
        main_print = db.execute('''SELECT body FROM paired_impressions
            WHERE ticket = ? AND revision = ?''',
                                (ticket_id, remote['main_revision'])).fetchone()
    if main_print is not None:
        body = json.loads(main_print['body'])
        response['printed_revision'] = body['revision']
        response['second_receipt'] = body['receipt']
        response['revocation'] = 'used'
    return response


def register_paired_actual(db, request):
    require_fields(request, ('id', 'ticket', 'station', 'revision', 'plan', 'colors'))
    result_id = identifier(request['id'], 'id')
    ticket_id = identifier(request['ticket'], 'ticket')
    station = station_name(request['station'])
    if station != 'B':
        raise BusinessError('wrong_station', 'paired continuation is handled at station B', 409)
    revision = identifier(request['revision'], 'revision')
    plan_id = identifier(request['plan'], 'plan')

    remote = _remote_ticket(db, ticket_id)
    install = db.execute('SELECT * FROM paired_installs WHERE ticket = ? AND revision = ?',
                         (ticket_id, revision)).fetchone()
    if install is None:
        raise BusinessError('undeclared_trial', 'this draft is not installed for the paper', 409)
    if install['plan'] != plan_id:
        raise BusinessError('wrong_trial', 'the plan does not match the installed draft', 409)
    plan = load_trial_plan(db, plan_id)
    if plan.lesson != remote['lesson'] or plan.revision != revision or plan.station != 'B':
        raise BusinessError('wrong_trial', 'the plan does not match this draft', 409)
    colors = normalize_colors(request['colors'], read_palette(db, remote['lesson']))
    if colors not in plan.options:
        raise BusinessError('undeclared_trial', 'actual colors must equal one declared set', 409)
    if remote['fixed_color'] not in colors:
        raise BusinessError('no_join_color', 'the actual trial must include the fixed color', 409)

    actual = PairedTrialResult(result_id, ticket_id, plan_id, remote['lesson'], revision, 'B', colors)
    row = db.execute('SELECT * FROM paired_trial_results WHERE id = ?', (result_id,)).fetchone()
    if row is None:
        db.execute('INSERT INTO paired_trial_results VALUES (?, ?, ?, ?, ?)',
                   (result_id, ticket_id, plan_id, revision, dumps(colors)))
    else:
        previous = PairedTrialResult(row['id'], row['ticket'], row['plan'], remote['lesson'],
                                     row['revision'], 'B', tuple(json.loads(row['colors'])))
        if previous != actual:
            raise BusinessError('trial_conflict', 'actual trial name already has different content', 409)
    return asdict(actual)


def _load_paired_trial(db, trial_id):
    row = db.execute('SELECT * FROM paired_trial_results WHERE id = ?', (trial_id,)).fetchone()
    if row is None:
        raise BusinessError('unknown_trial', 'paired actual trial does not exist', 404)
    return row


def print_paired_second(db, request):
    require_fields(request, ('op', 'ticket', 'station', 'revision', 'trial', 'first_receipt'))
    op = identifier(request['op'], 'op')
    ticket_id = identifier(request['ticket'], 'ticket')
    station = station_name(request['station'])
    if station != 'B':
        raise BusinessError('wrong_station', 'paired continuation is handled at station B', 409)
    revision = identifier(request['revision'], 'revision')
    first_receipt = identifier(request['first_receipt'], 'first_receipt')
    identity = dumps(request)

    replay = db.execute('SELECT body, identity FROM paired_impressions WHERE op = ?',
                        (op,)).fetchone()
    if replay is not None:
        if replay['identity'] != identity:
            raise BusinessError('operation_conflict',
                                'operation name was used with different arguments', 409)
        return {'impression': json.loads(replay['body'])}

    remote = _remote_ticket(db, ticket_id)
    if revision not in (remote['main_revision'], remote['backup_revision']):
        raise BusinessError('wrong_revision', 'the revision is not part of this paired ticket', 409)
    install = db.execute('SELECT * FROM paired_installs WHERE ticket = ? AND revision = ?',
                         (ticket_id, revision)).fetchone()
    if install is None:
        raise BusinessError('undeclared_trial', 'this draft is not installed for the paper', 409)
    if install['first_receipt'] != first_receipt:
        raise BusinessError('bad_handoff', 'the first receipt does not match the installed handoff', 409)
    if revision == remote['backup_revision'] and _is_revoked(db, ticket_id):
        raise BusinessError('withdrawn', 'the backup qualification has been withdrawn', 409)

    trial_row = _load_paired_trial(db, identifier(request['trial'], 'trial'))
    if (trial_row['ticket'], trial_row['revision'], trial_row['plan']) != (
            ticket_id, revision, install['plan']):
        raise BusinessError('wrong_trial', 'the actual trial is not for this installed draft', 409)
    colors = tuple(json.loads(trial_row['colors']))
    if remote['fixed_color'] not in colors:
        raise BusinessError('no_join_color', 'the actual trial cannot continue the fixed color', 409)

    existing = db.execute('SELECT body FROM paired_impressions WHERE ticket = ?',
                          (ticket_id,)).fetchone()
    if existing is not None:
        raise BusinessError('already_printed', 'this paper already has a paired second impression', 409)

    frozen = read_revision(db, revision)
    impression = PairedImpression(
        stable_id('print', op), op, ticket_id, remote['paper'], remote['lesson'], revision, 'B',
        frozen.halves['B'], remote['fixed_color'], 2, trial_row['id'], install['plan'],
        first_receipt, None)
    db.execute('''INSERT INTO paired_impressions
        (receipt, op, ticket, station, sequence, revision, half, color, lesson,
         trial, plan, previous, identity, body)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
               (impression.receipt, op, ticket_id, 'B', 2, revision, impression.half,
                impression.color, impression.lesson, impression.trial, impression.plan,
                first_receipt, identity, dumps(asdict(impression))))
    return {'impression': asdict(impression)}


def read_paired_impression(db, receipt):
    row = db.execute('SELECT body FROM paired_impressions WHERE receipt = ?', (receipt,)).fetchone()
    if row is None:
        raise BusinessError('unknown_impression', 'paired impression does not exist', 404)
    return json.loads(row['body'])


def paired_state(db, ticket_id):
    remote = _remote_ticket(db, ticket_id)
    printed = _printed(db, ticket_id)
    printed_revision = None
    second_receipt = None
    if printed is not None:
        body = json.loads(printed['body'])
        printed_revision = body['revision']
        second_receipt = body['receipt']
    return {'ticket': ticket_id, 'paper': remote['paper'],
            'main': remote['main_revision'], 'backup': remote['backup_revision'],
            'fixed_color': remote['fixed_color'],
            'printed_revision': printed_revision, 'second_receipt': second_receipt}
