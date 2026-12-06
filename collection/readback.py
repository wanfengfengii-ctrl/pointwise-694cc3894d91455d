import json
from dataclasses import dataclass

from press.impressions import Impression
from workshop import BusinessError


@dataclass(frozen=True)
class Sheet:
    id: str
    ticket: str
    paper: str
    lesson: str
    revision: str
    color: str
    impressions: tuple[Impression, Impression]


def decode_sheet(row):
    body = json.loads(row['body'])
    body['impressions'] = tuple(Impression.from_dict(item) for item in body['impressions'])
    return Sheet(**body)


def lookup_sheet(db, sheet_id):
    row = db.execute('SELECT body FROM sheets WHERE id = ?', (sheet_id,)).fetchone()
    if row is None:
        raise BusinessError('unknown_sheet', 'sheet does not exist', 404)
    return decode_sheet(row)


def find_sheet_for_ticket(db, ticket_id):
    row = db.execute('SELECT body FROM sheets WHERE ticket = ?', (ticket_id,)).fetchone()
    return decode_sheet(row) if row else None
