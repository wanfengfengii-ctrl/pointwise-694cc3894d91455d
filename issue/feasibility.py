from dataclasses import dataclass

from ink.trial_plan import TrialPlan
from workshop import STATIONS


@dataclass(frozen=True)
class DirectionOffer:
    first: str
    second: str
    safe_colors: tuple[str, ...]


def evaluate_directions(plans: dict[str, TrialPlan], fixed_color=None):
    offers = []
    for first, second in (STATIONS, STATIONS[::-1]):
        later_sets = [set(option) for option in plans[second].options]
        guaranteed = set.intersection(*later_sets)
        if fixed_color is not None:
            guaranteed.intersection_update({fixed_color})
        if all(guaranteed.intersection(option) for option in plans[first].options):
            offers.append(DirectionOffer(first, second, tuple(sorted(guaranteed))))
    return tuple(offers)
