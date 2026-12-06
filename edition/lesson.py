from dataclasses import asdict

from edition.artwork import register_artwork
from edition.proof import check_proof
from edition.revisions import freeze_revision, read_revision
from edition.store import fetch_lesson_revision, fetch_revision, set_lesson_revision
from workshop import BusinessError, identifier, require_fields


def publish_lesson_revision(db, request):
    require_fields(request, ('lesson', 'artwork', 'revision', 'halves'))
    revision_id = identifier(request['revision'], 'revision')
    artwork = register_artwork(db, request['artwork'], request['lesson'], request['halves'])
    proof = check_proof(artwork)
    was_frozen = fetch_revision(db, revision_id) is not None
    revision = freeze_revision(db, revision_id, proof)
    if not was_frozen:
        set_lesson_revision(db, revision.lesson, revision.id)
    return {'revision': asdict(revision), 'proof': {'artwork': artwork.id, 'seam': proof.seam}}


def read_lesson_revision(db, lesson):
    revision = fetch_lesson_revision(db, lesson)
    if revision is None:
        raise BusinessError('unknown_lesson', 'lesson has no frozen revision', 404)
    return read_revision(db, revision)
