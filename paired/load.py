"""Issuer-side paired loading and withdrawal operations."""
import json

from workshop import BusinessError, dumps, identifier, require_fields

from paired.peer import PeerUnavailable, call_peer

INSTALL_PATH = '/paired/install'
REVOKE_PATH = '/paired/revoke'


def _read_load(db, op):
    return db.execute('SELECT * FROM paired_loads WHERE op = ?', (op,)).fetchone()


def _read_withdrawal(db, ticket_id):
    return db.execute('SELECT * FROM paired_withdrawals WHERE ticket = ?', (ticket_id,)).fetchone()


def _record_peer_print(db, ticket_id, reply_body):
    revision = reply_body.get('printed_revision')
    receipt = reply_body.get('second_receipt')
    if revision is not None or receipt is not None:
        db.execute('UPDATE paired_tickets SET printed_revision = ?, second_receipt = ? WHERE id = ?',
                   (revision, receipt, ticket_id))


def _persist_pending(db, statement, params):
    """Commit an in-flight verdict independently so it survives the surrounding rollback."""
    db.commit()
    db.execute(statement, params)
    db.commit()
    db.execute('BEGIN IMMEDIATE')


def load_draft(db, request, peer):
    require_fields(request, ('op', 'ticket', 'revision', 'first_receipt'))
    op = identifier(request['op'], 'op')
    ticket_id = identifier(request['ticket'], 'ticket')
    revision = identifier(request['revision'], 'revision')
    first_receipt = identifier(request['first_receipt'], 'first_receipt')
    identity = dumps({'op': op, 'ticket': ticket_id, 'revision': revision,
                      'first_receipt': first_receipt})

    row = _read_load(db, op)
    if row is not None:
        if row['identity'] != identity:
            raise BusinessError('operation_conflict',
                                'load operation was used with different arguments', 409)
        if row['status'] == 'installed':
            return {'op': op, 'ticket': ticket_id, 'revision': revision,
                    'first_receipt': first_receipt}
        # A pending op is retried: fall through and attempt the peer again.

    from paired.issue import read_paired_ticket
    paired = read_paired_ticket(db, ticket_id)
    if revision not in (paired['main_revision'], paired['backup_revision']):
        raise BusinessError('wrong_revision', 'the revision is not part of this paired ticket', 409)
    if row is None:
        existing = db.execute('SELECT op FROM paired_loads WHERE ticket = ? AND revision = ?',
                              (ticket_id, revision)).fetchone()
        if existing is not None:
            raise BusinessError('operation_conflict',
                                'this draft is already installed under another op', 409)

    first = db.execute('SELECT body FROM impressions WHERE receipt = ?', (first_receipt,)).fetchone()
    if first is None:
        raise BusinessError('unknown_impression', 'first receipt does not exist', 404)
    first_body = json.loads(first['body'])
    if (first_body['ticket'] != ticket_id or first_body['paper'] != paired['paper']
            or first_body['station'] != 'A' or first_body['sequence'] != 1):
        raise BusinessError('wrong_sheet', 'the first receipt is not the A first impression of this paper', 409)

    withdrawal = _read_withdrawal(db, ticket_id)
    if withdrawal is not None and revision == paired['backup_revision']:
        raise BusinessError('withdrawn', 'the backup qualification has been withdrawn', 409)

    plan = (paired['main_b_plan'] if revision == paired['main_revision']
            else paired['backup_b_plan'])
    payload = {
        'op': op, 'ticket': ticket_id, 'paper': paired['paper'], 'lesson': first_body['lesson'],
        'revision': revision, 'first_receipt': first_receipt, 'plan': plan,
        'fixed_color': paired['fixed_color'],
        'main_revision': paired['main_revision'], 'backup_revision': paired['backup_revision'],
        'main_b_plan': paired['main_b_plan'], 'backup_b_plan': paired['backup_b_plan'],
    }
    if peer is None:
        raise BusinessError('peer_unconfigured', 'no paired B endpoint is configured', 202)
    try:
        reply = call_peer(peer, INSTALL_PATH, payload)
    except PeerUnavailable as error:
        if row is None:
            _persist_pending(db,
                             'INSERT INTO paired_loads VALUES (?, ?, ?, ?, ?, ?)',
                             (op, ticket_id, revision, first_receipt, 'pending', identity))
        raise BusinessError(error.code, str(error), 202) from error
    if reply.status == 200:
        _record_peer_print(db, ticket_id, reply.body)
        if row is None:
            db.execute('INSERT INTO paired_loads VALUES (?, ?, ?, ?, ?, ?)',
                       (op, ticket_id, revision, first_receipt, 'installed', identity))
        else:
            db.execute("UPDATE paired_loads SET status = 'installed' WHERE op = ?", (op,))
        return {'op': op, 'ticket': ticket_id, 'revision': revision, 'first_receipt': first_receipt}
    if reply.status == 202:
        if row is None:
            _persist_pending(db,
                             'INSERT INTO paired_loads VALUES (?, ?, ?, ?, ?, ?)',
                             (op, ticket_id, revision, first_receipt, 'pending', identity))
        raise BusinessError(reply.body.get('error', 'pending'),
                            reply.body.get('message', 'installation is pending'), 202)
    raise BusinessError(reply.body.get('error', 'load_rejected'),
                        reply.body.get('message', 'the B site rejected the installation'), 409)


def _backup_dispatched(db, paired):
    """A backup qualification has left (or may have left) the issuer once a load row exists."""
    return db.execute('SELECT 1 FROM paired_loads WHERE ticket = ? AND revision = ?',
                      (paired['id'], paired['backup_revision'])).fetchone() is not None


def withdraw_backup(db, request, peer):
    require_fields(request, ('op', 'ticket'))
    op = identifier(request['op'], 'op')
    ticket_id = identifier(request['ticket'], 'ticket')
    identity = dumps({'op': op, 'ticket': ticket_id})

    row = db.execute('SELECT * FROM paired_withdrawals WHERE op = ?', (op,)).fetchone()
    if row is not None:
        if row['identity'] != identity:
            raise BusinessError('operation_conflict',
                                'withdrawal operation was used with different arguments', 409)
        if row['state'] in ('withdrawn', 'used'):
            return {'op': op, 'ticket': ticket_id,
                    'withdrawal': {'withdrawn': row['state']}}
        # A pending withdrawal is retried below.

    from paired.issue import read_paired_ticket
    paired = read_paired_ticket(db, ticket_id)
    current = _read_withdrawal(db, ticket_id)
    if current is not None and current['op'] != op:
        raise BusinessError('operation_conflict', 'this ticket already has a withdrawal under another op', 409)

    if not _backup_dispatched(db, paired):
        # The backup qualification never left the issuer: withdraw even while disconnected.
        state = 'withdrawn'
        if current is None:
            db.execute('INSERT INTO paired_withdrawals VALUES (?, ?, ?, ?)',
                       (op, ticket_id, state, identity))
        return {'op': op, 'ticket': ticket_id, 'withdrawal': {'withdrawn': state}}

    if peer is None:
        if current is None:
            _persist_pending(db, 'INSERT INTO paired_withdrawals VALUES (?, ?, ?, ?)',
                             (op, ticket_id, 'pending', identity))
        raise BusinessError('peer_unconfigured', 'no paired B endpoint is configured', 202)
    try:
        reply = call_peer(peer, REVOKE_PATH, {'op': op, 'ticket': ticket_id})
    except PeerUnavailable as error:
        if current is None:
            _persist_pending(db, 'INSERT INTO paired_withdrawals VALUES (?, ?, ?, ?)',
                             (op, ticket_id, 'pending', identity))
        raise BusinessError(error.code, str(error), 202) from error
    if reply.status == 200:
        _record_peer_print(db, ticket_id, reply.body)
        state = 'used' if reply.body.get('revocation') == 'used' else 'withdrawn'
        if current is None:
            db.execute('INSERT INTO paired_withdrawals VALUES (?, ?, ?, ?)',
                       (op, ticket_id, state, identity))
        else:
            db.execute('UPDATE paired_withdrawals SET state = ? WHERE op = ?', (state, op))
        return {'op': op, 'ticket': ticket_id, 'withdrawal': {'withdrawn': state}}
    if reply.status == 202:
        if current is None:
            _persist_pending(db, 'INSERT INTO paired_withdrawals VALUES (?, ?, ?, ?)',
                             (op, ticket_id, 'pending', identity))
        raise BusinessError(reply.body.get('error', 'pending'),
                            reply.body.get('message', 'withdrawal is pending'), 202)
    if reply.status == 409:
        _record_peer_print(db, ticket_id, reply.body)
        # The backup was actually printed: a returned withdrawal, recorded as used.
        # Persist independently because raising below rolls back the surrounding transaction.
        if current is None:
            _persist_pending(db, 'INSERT INTO paired_withdrawals VALUES (?, ?, ?, ?)',
                             (op, ticket_id, 'used', identity))
        else:
            db.commit()
            db.execute("UPDATE paired_withdrawals SET state = 'used' WHERE op = ?", (op,))
            db.commit()
            db.execute('BEGIN IMMEDIATE')
        error = BusinessError(reply.body.get('error', 'backup_printed'),
                              reply.body.get('message', 'the backup has already been printed'), 409)
        if reply.body.get('printed_revision') is not None:
            error.extra = {
                'printed_revision': reply.body.get('printed_revision'),
                'second_receipt': reply.body.get('second_receipt'),
            }
        raise error
    raise BusinessError(reply.body.get('error', 'withdraw_rejected'),
                        reply.body.get('message', 'the B site rejected the withdrawal'), 409)
