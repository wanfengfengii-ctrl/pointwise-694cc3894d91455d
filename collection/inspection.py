from press.impressions import read_impression
from workshop import BusinessError, STATIONS, identifier


def inspect_halves(db, ticket_id, paper, receipts):
    if not isinstance(receipts, list) or len(receipts) != 2:
        raise BusinessError('incomplete_sheet', 'collection requires two impression receipts', 409)
    identifiers = tuple(identifier(receipt, 'receipt') for receipt in receipts)
    if identifiers[0] == identifiers[1]:
        raise BusinessError('incomplete_sheet', 'collection requires two distinct receipts', 409)
    left, right = (read_impression(db, receipt) for receipt in identifiers)
    if any(item.ticket != ticket_id or item.paper != paper for item in (left, right)):
        raise BusinessError('wrong_sheet', 'impressions must be for the requested paper and ticket', 409)
    if (left.revision != right.revision or left.lesson != right.lesson
            or {left.station, right.station} != set(STATIONS) or left.half == right.half):
        raise BusinessError('wrong_sheet', 'impressions do not identify complementary halves of one revision', 409)
    if left.color != right.color:
        raise BusinessError('seam_mismatch', 'actual seam colors differ', 409)
    return left, right
