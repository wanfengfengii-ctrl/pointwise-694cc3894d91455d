import json
from dataclasses import asdict, dataclass

from workshop import BusinessError, dumps


@dataclass(frozen=True)
class Continuation:
    station: str
    half: str
    plan: str


@dataclass(frozen=True)
class Impression:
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
    continuation: Continuation | None

    @classmethod
    def from_dict(cls, body):
        terms = dict(body)
        if terms['continuation'] is not None:
            terms['continuation'] = Continuation(**terms['continuation'])
        return cls(**terms)


def initialize_impressions(db):
    db.execute('''CREATE TABLE IF NOT EXISTS impressions (
        receipt TEXT PRIMARY KEY,
        op TEXT NOT NULL UNIQUE,
        ticket TEXT NOT NULL REFERENCES tickets(id),
        station TEXT NOT NULL CHECK(station IN ('A', 'B')),
        sequence INTEGER NOT NULL CHECK(sequence IN (1, 2)),
        trial TEXT NOT NULL REFERENCES trial_results(id),
        previous TEXT REFERENCES impressions(receipt),
        identity TEXT NOT NULL,
        body TEXT NOT NULL,
        UNIQUE(ticket, station),
        UNIQUE(ticket, sequence),
        CHECK((sequence = 1 AND previous IS NULL) OR (sequence = 2 AND previous IS NOT NULL))
    )''')


def read_impression(db, receipt):
    row = db.execute('SELECT body FROM impressions WHERE receipt = ?', (receipt,)).fetchone()
    if row is None:
        raise BusinessError('unknown_impression', 'impression does not exist', 404)
    return Impression.from_dict(json.loads(row['body']))


def operation_identity(stage, request):
    return dumps({'stage': stage, 'request': request})


def replay_impression(db, op, stage, request):
    row = db.execute('SELECT identity, body FROM impressions WHERE op = ?', (op,)).fetchone()
    if row is None:
        return None
    if row['identity'] != operation_identity(stage, request):
        raise BusinessError('operation_conflict', 'operation name was used with different arguments', 409)
    return Impression.from_dict(json.loads(row['body']))


def record_impression(db, impression, stage, request):
    existing = db.execute('''SELECT 1 FROM impressions WHERE ticket = ? AND (station = ? OR sequence = ?)''',
                          (impression.ticket, impression.station, impression.sequence)).fetchone()
    if existing is not None:
        raise BusinessError('already_printed', 'this impression already exists under another operation', 409)
    db.execute('INSERT INTO impressions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
               (impression.receipt, impression.op, impression.ticket, impression.station,
                impression.sequence, impression.trial, impression.previous,
                operation_identity(stage, request), dumps(asdict(impression))))
    return impression
