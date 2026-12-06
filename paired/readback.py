"""Read-only paired ticket view on the issuer."""
import json

from workshop import BusinessError, identifier


def _withdrawal_state(db, ticket_id):
    row = db.execute('SELECT state FROM paired_withdrawals WHERE ticket = ?',
                     (ticket_id,)).fetchone()
    if row is not None:
        return row['state']
    return 'none'


def read_paired_view(db, raw_ticket_id):
    ticket_id = identifier(raw_ticket_id, 'id')
    row = db.execute('SELECT * FROM paired_tickets WHERE id = ?', (ticket_id,)).fetchone()
    if row is None:
        raise BusinessError('unknown_ticket', 'paired ticket does not exist', 404)
    first_receipt = None
    first = db.execute('''SELECT body FROM impressions
        WHERE ticket = ? AND station = 'A' AND sequence = 1''', (ticket_id,)).fetchone()
    if first is not None:
        first_receipt = json.loads(first['body'])['receipt']
    return {
        'ticket': row['id'],
        'paper': row['paper'],
        'main': row['main_revision'],
        'backup': row['backup_revision'],
        'withdrawal': _withdrawal_state(db, ticket_id),
        'printed_revision': row['printed_revision'],
        'first_receipt': first_receipt,
        'second_receipt': row['second_receipt'],
    }
