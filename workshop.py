import hashlib
import json
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

STATIONS = ('A', 'B')


class BusinessError(Exception):
    def __init__(self, code, message, status=400, extra=None):
        super().__init__(message)
        self.code = code
        self.status = status
        self.extra = extra or {}


def require_fields(value, required, optional=()):
    if not isinstance(value, dict):
        raise BusinessError('invalid_input', 'an object is required')
    missing = set(required) - value.keys()
    extra = value.keys() - set(required) - set(optional)
    if missing or extra:
        raise BusinessError('invalid_input', f'missing fields {sorted(missing)}, extra fields {sorted(extra)}')
    return value


def identifier(value, field):
    if (not isinstance(value, str) or not value or len(value) > 128
            or value != value.strip() or not value.isprintable()):
        raise BusinessError('invalid_input', f'{field} must be a nonempty printable name of at most 128 characters')
    return value


def station_name(value):
    if value not in STATIONS:
        raise BusinessError('invalid_input', 'station must be A or B')
    return value


def dumps(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def stable_id(prefix, value):
    digest = hashlib.sha256(value.encode('utf-8')).hexdigest()
    return f'{prefix}-{digest}'


def connect(database):
    db = sqlite3.connect(database, isolation_level=None, timeout=5)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys = ON')
    return db


@contextmanager
def transaction(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def record_data(value):
    return value if isinstance(value, dict) else asdict(value)


def reject_constant(value):
    raise ValueError(f'non-JSON number {value}')


class JsonHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def respond(self, status, value):
        data = dumps(value).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def handle_business(self, action):
        try:
            value = action()
        except BusinessError as error:
            payload = {'error': error.code, 'message': str(error)}
            payload.update(error.extra)
            self.respond(error.status, payload)
        else:
            self.respond(200, record_data(value))

    def read_body(self):
        if self.headers.get_content_type() != 'application/json':
            raise BusinessError('invalid_input', 'Content-Type must be application/json', 415)
        try:
            length = int(self.headers.get('Content-Length', '0'))
        except ValueError as error:
            raise BusinessError('invalid_input', 'invalid Content-Length') from error
        if length < 1 or length > 131072:
            raise BusinessError('invalid_input', 'JSON body must be between 1 and 131072 bytes')
        try:
            text = self.rfile.read(length).decode('utf-8')
            body = json.loads(text, parse_constant=reject_constant)
            dumps(body).encode('utf-8')
        except (ValueError, UnicodeError, RecursionError) as error:
            raise BusinessError('invalid_input', 'invalid UTF-8 JSON') from error
        if not isinstance(body, dict):
            raise BusinessError('invalid_input', 'a JSON object is required')
        return body

    def run_post(self, routes):
        def action():
            url = urlsplit(self.path)
            handler = routes.get(url.path)
            if handler is None:
                raise BusinessError('unknown_route', 'unknown POST endpoint', 404)
            if url.query:
                raise BusinessError('invalid_input', 'send POST arguments as JSON')
            body = self.read_body()
            with closing(connect(self.server.database)) as db, transaction(db):
                return handler(db, body)

        self.handle_business(action)

    def run_get(self, routes, counts=None):
        def action():
            url = urlsplit(self.path)
            query = parse_qs(url.query, keep_blank_values=True)
            if url.path == '/counts' and counts is not None:
                if query:
                    raise BusinessError('invalid_input', 'counts does not require parameters')
                with closing(connect(self.server.database)) as db:
                    return counts(db)
            handler = routes.get(url.path)
            if handler is None:
                raise BusinessError('unknown_route', 'unknown GET endpoint', 404)
            if set(query) != {'id'} or len(query['id']) != 1:
                raise BusinessError('invalid_input', 'one id query parameter is required')
            key = identifier(query['id'][0], 'id')
            with closing(connect(self.server.database)) as db:
                return handler(db, key)

        self.handle_business(action)


def open_server(handler, database, port, **attributes):
    server = ThreadingHTTPServer(('127.0.0.1', port), handler)
    server.database = database
    for name, value in attributes.items():
        setattr(server, name, value)
    return server


def serve(handler, database, port, **attributes):
    with open_server(handler, database, port, **attributes) as server:
        print(f'Listening on http://127.0.0.1:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return
