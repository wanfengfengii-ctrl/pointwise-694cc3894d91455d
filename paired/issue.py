"""Issuer-side paired ticket issuance."""
from dataclasses import asdict

from edition.revisions import read_revision
from ink.palette import normalize_colors, read_palette
from ink.trial_plan import load_trial_plan
from issue.tickets import issue_ticket
from workshop import BusinessError, dumps, identifier, require_fields


def normalize_paired_request(request):
    require_fields(request, ('request', 'paper', 'main', 'backup', 'fixed_color',
                             'a_plan', 'main_b_plan', 'backup_b_plan'))
    fixed = request['fixed_color']
    if fixed is None:
        raise BusinessError('invalid_input', 'paired tickets require a fixed color')
    fixed = identifier(fixed, 'fixed_color')
    main = identifier(request['main'], 'main')
    backup = identifier(request['backup'], 'backup')
    if main == backup:
        raise BusinessError('invalid_input', 'main and backup must be different frozen revisions')
    plans = {
        'a_plan': identifier(request['a_plan'], 'a_plan'),
        'main_b_plan': identifier(request['main_b_plan'], 'main_b_plan'),
        'backup_b_plan': identifier(request['backup_b_plan'], 'backup_b_plan'),
    }
    identity = {
        'request': identifier(request['request'], 'request'),
        'paper': identifier(request['paper'], 'paper'),
        'main': main,
        'backup': backup,
        'fixed_color': fixed,
        **plans,
    }
    return identity


def _revision_plans(db, identity):
    main_revision = read_revision(db, identity['main'])
    backup_revision = read_revision(db, identity['backup'])
    if main_revision.lesson != backup_revision.lesson:
        raise BusinessError('wrong_revision', 'the two drafts must belong to one lesson', 409)
    if main_revision.seam != backup_revision.seam:
        raise BusinessError('bad_proof', 'the two drafts must share the same seam mark', 409)
    if main_revision.halves['A'] != backup_revision.halves['A']:
        raise BusinessError('bad_proof', 'the two drafts must share the same A half', 409)
    palette = read_palette(db, main_revision.lesson)
    normalize_colors([identity['fixed_color']], palette)
    expected = (
        ('a_plan', main_revision, 'A'),
        ('main_b_plan', main_revision, 'B'),
        ('backup_b_plan', backup_revision, 'B'),
    )
    plans = {}
    for key, revision, station in expected:
        plan = load_trial_plan(db, identity[key])
        if plan.lesson != revision.lesson or plan.revision != revision.id or plan.station != station:
            raise BusinessError('wrong_plan', f'{key} does not match its draft and station', 409)
        if any(identity['fixed_color'] not in option for option in plan.options):
            raise BusinessError('unprintable', f'{key} cannot always print the fixed color', 409)
        plans[key] = plan
    return main_revision, backup_revision, plans


def _read_paired_row(db, request_id):
    return db.execute('SELECT * FROM paired_tickets WHERE request = ?', (request_id,)).fetchone()


def issue_paired_ticket(db, request):
    identity = normalize_paired_request(request)
    request_id = identity['request']
    row = _read_paired_row(db, request_id)
    if row is not None:
        if row['identity'] != dumps(identity):
            raise BusinessError('request_conflict',
                                'paired request name was used with different arguments', 409)
        from issue.readback import read_ticket
        ticket = read_ticket(db, row['id'])
        return {'ticket': asdict(ticket), 'backup': row['backup_revision']}
    if db.execute('SELECT 1 FROM tickets WHERE request = ?', (request_id,)).fetchone():
        raise BusinessError('request_conflict', 'request name is already used by another ticket', 409)
    if db.execute('SELECT 1 FROM paired_tickets WHERE paper = ?', (identity['paper'],)).fetchone():
        raise BusinessError('paper_already_issued', 'this paper already has a paired ticket', 409)
    _revision_plans(db, identity)
    standard_order = {
        'request': request_id,
        'paper': identity['paper'],
        'revision': identity['main'],
        'plans': [identity['a_plan'], identity['main_b_plan']],
        'fixed_color': identity['fixed_color'],
    }
    ticket = issue_ticket(db, standard_order)
    if ticket.terms.first_station != 'A':
        raise BusinessError('unprintable', 'a paired sheet must be printed first at station A', 409)
    db.execute('''INSERT INTO paired_tickets
        (id, request, paper, main_revision, backup_revision, fixed_color,
         a_plan, main_b_plan, backup_b_plan, identity, printed_revision, second_receipt)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL)''',
               (ticket.id, request_id, identity['paper'], identity['main'], identity['backup'],
                identity['fixed_color'], identity['a_plan'], identity['main_b_plan'],
                identity['backup_b_plan'], dumps(identity)))
    return {'ticket': asdict(ticket), 'backup': identity['backup']}


def read_paired_ticket(db, ticket_id):
    row = db.execute('SELECT * FROM paired_tickets WHERE id = ?', (ticket_id,)).fetchone()
    if row is None:
        raise BusinessError('unknown_ticket', 'paired ticket does not exist', 404)
    return row


def read_paired_ticket_by_request(db, request_id):
    return _read_paired_row(db, request_id)
