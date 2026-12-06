"""Collection of a paired sheet, combining the A first impression with the B half."""
import json
from dataclasses import asdict, dataclass

from press.impressions import Impression
from workshop import BusinessError, STATIONS, dumps, identifier, require_fields, stable_id

from paired.peer import PeerUnavailable, call_peer

PAIRED_LOOKUP_PATH = '/paired/impression'


@dataclass(frozen=True)
class PairedSheet:
    id: str
    ticket: str
    paper: str
    lesson: str
    revision: str
    color: str
    impressions: tuple


def _read_paired_ticket(db, ticket_id):
    row = db.execute('SELECT * FROM paired_tickets WHERE id = ?', (ticket_id,)).fetchone()
    if row is None:
        raise BusinessError('unknown_ticket', 'paired ticket does not exist', 404)
    return row


def _decode_first(body):
    body = dict(body)
    if body['continuation'] is not None:
        from press.impressions import Continuation
        body['continuation'] = Continuation(**body['continuation'])
    return Impression(**body)


def _first_impression(db, ticket_id, paper, receipt):
    row = db.execute('SELECT body FROM impressions WHERE receipt = ?', (receipt,)).fetchone()
    if row is None:
        raise BusinessError('unknown_impression', 'the A first impression does not exist', 404)
    first = _decode_first(json.loads(row['body']))
    if first.ticket != ticket_id or first.paper != paper:
        raise BusinessError('wrong_sheet', 'the first impression belongs to another paper', 409)
    if first.station != 'A' or first.sequence != 1:
        raise BusinessError('wrong_sequence', 'the supplied receipt is not the A first impression', 409)
    return first


def _fetch_second(peer, ticket_id, receipt):
    if peer is None:
        raise BusinessError('peer_unconfigured', 'no paired B endpoint is configured', 202)
    try:
        reply = call_peer(peer, PAIRED_LOOKUP_PATH, {'ticket': ticket_id, 'receipt': receipt})
    except PeerUnavailable as error:
        raise BusinessError(error.code, str(error), 202) from error
    if reply.status != 200:
        raise BusinessError(reply.body.get('error', 'incomplete_sheet'),
                            reply.body.get('message', 'the B impression cannot be verified'), 409)
    return reply.body


def _check_pair(first, second_body, ticket_id, paper):
    if second_body.get('ticket') != ticket_id or second_body.get('paper') != paper:
        raise BusinessError('wrong_sheet', 'the B impression belongs to another paper', 409)
    if second_body.get('station') != 'B' or second_body.get('sequence') != 2:
        raise BusinessError('wrong_sequence', 'the B record is not a second impression', 409)
    if second_body.get('previous') != first.receipt:
        raise BusinessError('wrong_sequence', 'the B impression does not continue the A first receipt', 409)
    if second_body.get('lesson') != first.lesson:
        raise BusinessError('wrong_sheet', 'the two impressions are from different lessons', 409)
    if second_body.get('color') != first.color:
        raise BusinessError('seam_mismatch', 'actual seam colors differ', 409)
    if second_body.get('half') == first.half:
        raise BusinessError('wrong_sheet', 'the two impressions must cover different halves', 409)
    if {first.station, second_body.get('station')} != set(STATIONS):
        raise BusinessError('wrong_sheet', 'collection requires one A and one B impression', 409)


def collect_paired_sheet(db, request, peer):
    require_fields(request, ('ticket', 'paper', 'receipts'))
    ticket_id = identifier(request['ticket'], 'ticket')
    paper = identifier(request['paper'], 'paper')
    paired = _read_paired_ticket(db, ticket_id)
    if paired['paper'] != paper:
        raise BusinessError('wrong_sheet', 'the paper does not match the paired ticket', 409)
    receipts = request['receipts']
    if not isinstance(receipts, list) or not receipts or len(receipts) > 2:
        raise BusinessError('incomplete_sheet',
                            'provide the A first receipt, or both the A and B receipts', 409)
    receipt_ids = tuple(identifier(item, 'receipt') for item in receipts)
    if len(set(receipt_ids)) != len(receipt_ids):
        raise BusinessError('incomplete_sheet', 'the receipts must be distinct', 409)

    archived = db.execute('SELECT body FROM paired_sheets WHERE ticket = ?', (ticket_id,)).fetchone()
    if archived is not None:
        sheet = json.loads(archived['body'])
        archived_receipts = {item['receipt'] for item in sheet['impressions']}
        if sheet['paper'] != paper or set(receipt_ids) != archived_receipts:
            raise BusinessError('sheet_conflict', 'this ticket has different archived evidence', 409)
        return sheet

    if len(receipt_ids) == 1:
        _first_impression(db, ticket_id, paper, receipt_ids[0])
        raise BusinessError('pending', 'the B second impression is not yet verified', 202)

    local_first = None
    second_receipt = None
    for receipt in receipt_ids:
        row = db.execute('SELECT body FROM impressions WHERE receipt = ?', (receipt,)).fetchone()
        if row is not None:
            candidate = _decode_first(json.loads(row['body']))
            if candidate.ticket == ticket_id and candidate.station == 'A' and candidate.sequence == 1:
                local_first = candidate
                continue
        second_receipt = receipt
    if local_first is None:
        raise BusinessError('incomplete_sheet', 'one receipt must be the local A first impression', 409)
    if second_receipt is None:
        raise BusinessError('incomplete_sheet', 'one receipt must identify the B second impression', 409)

    second_body = _fetch_second(peer, ticket_id, second_receipt)
    _check_pair(local_first, second_body, ticket_id, paper)

    sheet = PairedSheet(stable_id('paired-sheet', ticket_id), ticket_id, paper,
                        local_first.lesson, second_body['revision'], local_first.color,
                        (asdict(local_first), second_body))
    db.execute('INSERT INTO paired_sheets VALUES (?, ?, ?, ?)',
               (sheet.id, ticket_id, paper, dumps(asdict(sheet))))
    db.execute('UPDATE paired_tickets SET printed_revision = ?, second_receipt = ? WHERE id = ?',
               (second_body['revision'], second_receipt, ticket_id))
    return asdict(sheet)


def lookup_paired_sheet(db, sheet_id):
    row = db.execute('SELECT body FROM paired_sheets WHERE id = ?', (sheet_id,)).fetchone()
    if row is None:
        return None
    return json.loads(row['body'])
