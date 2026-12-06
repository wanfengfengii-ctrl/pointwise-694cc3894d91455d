import argparse

from issue.readback import read_ticket, read_ticket_by_request
from issue.tickets import issue_ticket
from paired.issue import issue_paired_ticket
from paired.load import load_draft, withdraw_backup
from paired.readback import read_paired_view
from paired.store import initialize_issuer_paired
from workshop import BusinessError, JsonHandler, identifier, serve


def lookup_request(db, request_id):
    result = read_ticket_by_request(db, request_id)
    if result is None:
        raise BusinessError('unknown_request', 'request has no issued ticket', 404)
    return result[1]


class IssuerHandler(JsonHandler):
    def do_POST(self):
        peer = getattr(self.server, 'pair_peer', None)
        self.run_post({
            '/issue_ticket': issue_ticket,
            '/paired/tickets': issue_paired_ticket,
            '/paired/load': lambda db, body: load_draft(db, body, peer),
            '/paired/withdraw': lambda db, body: withdraw_backup(db, body, peer),
        })

    def do_GET(self):
        self.run_get({
            '/ticket': read_ticket, '/issue-request': lookup_request,
            '/paired/ticket': read_paired_view,
        })


def initialize_issuer(database):
    from contextlib import closing

    from workshop import connect, transaction
    with closing(connect(database)) as db, transaction(db):
        initialize_issuer_paired(db)


def serve_issuer(database, port=8711, pair_peer=None):
    initialize_issuer(database)
    serve(IssuerHandler, database, port, pair_peer=pair_peer)


def main():
    import sys
    parser = argparse.ArgumentParser(description='Run the workshop ticket issuer')
    parser.add_argument('--db', required=True)
    parser.add_argument('--port', type=int, default=8711)
    parser.add_argument('--pair-peer', default=None)
    # Accept an optional leading "serve" subcommand for symmetry with the site service.
    if len(sys.argv) > 1 and sys.argv[1] == 'serve':
        sys.argv.pop(1)
    options = parser.parse_args()
    serve_issuer(options.db, options.port, options.pair_peer)


if __name__ == '__main__':
    main()
