import json
from dataclasses import dataclass

from issue.plans import TicketTerms
from workshop import BusinessError


@dataclass(frozen=True)
class Ticket:
    id: str
    request: str
    terms: TicketTerms


def decode_ticket(row):
    body = json.loads(row['terms'])
    body['safe_colors'] = tuple(body['safe_colors'])
    return Ticket(row['id'], row['request'], TicketTerms(**body))


def read_ticket(db, ticket_id):
    row = db.execute('SELECT * FROM tickets WHERE id = ?', (ticket_id,)).fetchone()
    if row is None:
        raise BusinessError('unknown_ticket', 'ticket does not exist', 404)
    return decode_ticket(row)


def read_ticket_by_request(db, request_id):
    row = db.execute('SELECT * FROM tickets WHERE request = ?', (request_id,)).fetchone()
    if row is None:
        return None
    return json.loads(row['identity']), decode_ticket(row)
