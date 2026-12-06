from dataclasses import asdict, dataclass

from edition.proof import Proof
from edition.store import fetch_revision, insert_revision
from workshop import BusinessError, identifier


@dataclass(frozen=True)
class Revision:
    id: str
    lesson: str
    artwork: str
    seam: str
    halves: dict[str, str]


def freeze_revision(db, revision_id, proof: Proof):
    revision_id = identifier(revision_id, 'revision')
    artwork = proof.artwork
    revision = Revision(revision_id, artwork.lesson, artwork.id, proof.seam,
                        {station: half.id for station, half in artwork.halves.items()})
    body = asdict(revision)
    existing = fetch_revision(db, revision_id)
    if existing is None:
        insert_revision(db, revision_id, artwork.id, body)
    elif existing != body:
        raise BusinessError('revision_conflict', 'revision is frozen with different content', 409)
    return revision


def read_revision(db, revision_id):
    body = fetch_revision(db, revision_id)
    if body is None:
        raise BusinessError('unknown_revision', 'revision does not exist', 404)
    return Revision(**body)
