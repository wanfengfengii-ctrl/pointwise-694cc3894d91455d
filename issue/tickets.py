from dataclasses import asdict

from issue.plans import normalize_issue_request, select_issue_plan
from issue.readback import Ticket, read_ticket_by_request
from workshop import BusinessError, dumps, stable_id


def initialize_tickets(db):
    db.execute('''CREATE TABLE IF NOT EXISTS tickets (
        id TEXT PRIMARY KEY,
        request TEXT NOT NULL UNIQUE,
        paper TEXT NOT NULL UNIQUE,
        revision TEXT NOT NULL REFERENCES revisions(id),
        identity TEXT NOT NULL,
        terms TEXT NOT NULL
    )''')


def issue_ticket(db, request):
    identity = normalize_issue_request(request)
    request_id = identity['request']
    existing = read_ticket_by_request(db, request_id)
    if existing is not None:
        original, ticket = existing
        if original != identity:
            raise BusinessError('request_conflict', 'request name was used with different arguments', 409)
        return ticket
    if db.execute('SELECT 1 FROM tickets WHERE paper = ?', (identity['paper'],)).fetchone():
        raise BusinessError('paper_already_issued', 'this paper already has a ticket', 409)
    terms = select_issue_plan(db, identity)
    ticket = Ticket(stable_id('ticket', request_id), request_id, terms)
    db.execute('INSERT INTO tickets VALUES (?, ?, ?, ?, ?, ?)',
               (ticket.id, request_id, terms.paper, terms.revision, dumps(identity), dumps(asdict(terms))))
    return ticket
