from dataclasses import dataclass

from edition.lesson import read_lesson_revision
from workshop import BusinessError, identifier, require_fields


@dataclass(frozen=True)
class Palette:
    lesson: str
    colors: tuple[str, ...]


def initialize_palette(db):
    db.execute('''CREATE TABLE IF NOT EXISTS palette_colors (
        lesson TEXT NOT NULL REFERENCES lessons(id),
        color TEXT NOT NULL,
        PRIMARY KEY (lesson, color)
    )''')


def normalize_colors(raw_colors, palette=None):
    if not isinstance(raw_colors, list) or not raw_colors:
        raise BusinessError('invalid_colors', 'a nonempty array of colors is required')
    colors = tuple(sorted({identifier(color, 'color') for color in raw_colors}))
    if palette is not None:
        unknown = set(colors).difference(palette.colors)
        if unknown:
            raise BusinessError('unknown_color', f'colors outside the lesson palette: {sorted(unknown)}')
    return colors


def read_palette(db, lesson):
    read_lesson_revision(db, lesson)
    rows = db.execute('SELECT color FROM palette_colors WHERE lesson = ? ORDER BY color', (lesson,))
    return Palette(lesson, tuple(row['color'] for row in rows))


def register_palette(db, request):
    require_fields(request, ('lesson', 'colors'))
    lesson = identifier(request['lesson'], 'lesson')
    read_lesson_revision(db, lesson)
    colors = normalize_colors(request['colors'])
    db.executemany('''INSERT INTO palette_colors VALUES (?, ?)
        ON CONFLICT(lesson, color) DO NOTHING''', ((lesson, color) for color in colors))
    return read_palette(db, lesson)
