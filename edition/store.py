import json

from workshop import dumps


def initialize_edition(db):
    db.execute('''CREATE TABLE IF NOT EXISTS artworks (
        id TEXT PRIMARY KEY,
        body TEXT NOT NULL
    )''')
    db.execute('''CREATE TABLE IF NOT EXISTS revisions (
        id TEXT PRIMARY KEY,
        artwork TEXT NOT NULL REFERENCES artworks(id),
        body TEXT NOT NULL
    )''')
    db.execute('''CREATE TABLE IF NOT EXISTS lessons (
        id TEXT PRIMARY KEY,
        revision TEXT NOT NULL REFERENCES revisions(id)
    )''')


def insert_artwork(db, artwork_id, body):
    db.execute('INSERT INTO artworks VALUES (?, ?)', (artwork_id, dumps(body)))


def fetch_artwork(db, artwork_id):
    row = db.execute('SELECT body FROM artworks WHERE id = ?', (artwork_id,)).fetchone()
    return json.loads(row['body']) if row else None


def insert_revision(db, revision_id, artwork_id, body):
    db.execute('INSERT INTO revisions VALUES (?, ?, ?)', (revision_id, artwork_id, dumps(body)))


def fetch_revision(db, revision_id):
    row = db.execute('SELECT body FROM revisions WHERE id = ?', (revision_id,)).fetchone()
    return json.loads(row['body']) if row else None


def set_lesson_revision(db, lesson, revision_id):
    db.execute('''INSERT INTO lessons VALUES (?, ?)
        ON CONFLICT(id) DO UPDATE SET revision = excluded.revision''', (lesson, revision_id))


def fetch_lesson_revision(db, lesson):
    row = db.execute('SELECT revision FROM lessons WHERE id = ?', (lesson,)).fetchone()
    return row['revision'] if row else None
