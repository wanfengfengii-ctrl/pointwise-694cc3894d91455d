from dataclasses import asdict, dataclass

from edition.store import fetch_artwork, insert_artwork
from workshop import BusinessError, STATIONS, dumps, identifier, require_fields


@dataclass(frozen=True)
class Half:
    id: str
    seam: str


@dataclass(frozen=True)
class Artwork:
    id: str
    lesson: str
    halves: dict[str, Half]


def read_artwork(db, artwork_id):
    body = fetch_artwork(db, artwork_id)
    if body is None:
        raise BusinessError('unknown_artwork', 'artwork does not exist', 404)
    halves = {station: Half(**half) for station, half in body['halves'].items()}
    return Artwork(body['id'], body['lesson'], halves)


def register_artwork(db, artwork_id, lesson, raw_halves):
    artwork_id = identifier(artwork_id, 'artwork')
    lesson = identifier(lesson, 'lesson')
    require_fields(raw_halves, STATIONS)
    halves = {}
    for station in STATIONS:
        half = require_fields(raw_halves[station], ('id', 'seam'))
        halves[station] = Half(identifier(half['id'], 'half id'), identifier(half['seam'], 'seam'))
    if halves['A'].id == halves['B'].id:
        raise BusinessError('invalid_input', 'the two halves must have distinct names')
    artwork = Artwork(artwork_id, lesson, halves)
    body = asdict(artwork)
    existing = fetch_artwork(db, artwork_id)
    if existing is None:
        insert_artwork(db, artwork_id, body)
    elif dumps(body) != dumps(existing):
        raise BusinessError('artwork_conflict', 'artwork name already has different content', 409)
    return read_artwork(db, artwork_id)
