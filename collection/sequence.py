from dataclasses import dataclass

from press.impressions import Impression
from workshop import BusinessError


@dataclass(frozen=True)
class OrderedImpressions:
    first: Impression
    second: Impression


def order_impressions(impressions):
    first, second = sorted(impressions, key=lambda impression: impression.sequence)
    if (first.sequence, second.sequence) != (1, 2) or first.previous is not None:
        raise BusinessError('wrong_sequence', 'the records must contain the first and second impressions', 409)
    if second.previous != first.receipt or second.continuation is not None:
        raise BusinessError('wrong_sequence', 'the second impression must continue the supplied first one', 409)
    continuation = first.continuation
    if continuation is None or (continuation.station, continuation.half, continuation.plan) != (
            second.station, second.half, second.plan):
        raise BusinessError('wrong_sheet', 'second impression differs from the frozen handoff', 409)
    return OrderedImpressions(first, second)
