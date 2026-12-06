from dataclasses import asdict

from collection.inspection import inspect_halves
from collection.readback import Sheet, find_sheet_for_ticket
from collection.sequence import order_impressions
from workshop import BusinessError, dumps, identifier, require_fields, stable_id


def initialize_sheets(db):
    db.execute('''CREATE TABLE IF NOT EXISTS sheets (
        id TEXT PRIMARY KEY,
        ticket TEXT NOT NULL UNIQUE REFERENCES tickets(id),
        first_receipt TEXT NOT NULL REFERENCES impressions(receipt),
        second_receipt TEXT NOT NULL REFERENCES impressions(receipt),
        body TEXT NOT NULL,
        CHECK(first_receipt <> second_receipt)
    )''')


def collect_sheet(db, request):
    require_fields(request, ('ticket', 'paper', 'receipts'))
    ticket_id = identifier(request['ticket'], 'ticket')
    paper = identifier(request['paper'], 'paper')
    inspected = inspect_halves(db, ticket_id, paper, request['receipts'])
    ordered = order_impressions(inspected)
    first, second = ordered.first, ordered.second
    original = find_sheet_for_ticket(db, ticket_id)
    if original is not None:
        if original.paper != paper or original.impressions != (first, second):
            raise BusinessError('sheet_conflict', 'this ticket has different archived evidence', 409)
        return original
    sheet = Sheet(stable_id('sheet', ticket_id), ticket_id, paper, first.lesson,
                  first.revision, first.color, (first, second))
    db.execute('INSERT INTO sheets VALUES (?, ?, ?, ?, ?)',
               (sheet.id, ticket_id, first.receipt, second.receipt, dumps(asdict(sheet))))
    return sheet
