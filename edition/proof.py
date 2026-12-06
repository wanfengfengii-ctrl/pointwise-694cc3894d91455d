from dataclasses import dataclass

from edition.artwork import Artwork
from workshop import BusinessError


@dataclass(frozen=True)
class Proof:
    artwork: Artwork
    seam: str


def check_proof(artwork):
    left_seam = artwork.halves['A'].seam
    right_seam = artwork.halves['B'].seam
    if left_seam != right_seam:
        raise BusinessError('bad_proof', 'the two halves have different seam marks', 409)
    return Proof(artwork, left_seam)
