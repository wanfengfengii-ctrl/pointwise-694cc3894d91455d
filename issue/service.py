import argparse

from issue.readback import read_ticket, read_ticket_by_request
from issue.tickets import issue_ticket
from workshop import BusinessError, JsonHandler, serve


def lookup_request(db, request_id):
    result = read_ticket_by_request(db, request_id)
    if result is None:
        raise BusinessError('unknown_request', 'request has no issued ticket', 404)
    return result[1]


class IssuerHandler(JsonHandler):
    def do_POST(self):
        self.run_post({'/issue_ticket': issue_ticket})

    def do_GET(self):
        self.run_get({'/ticket': read_ticket, '/issue-request': lookup_request})


def serve_issuer(database, port=8711):
    serve(IssuerHandler, database, port)


def main():
    parser = argparse.ArgumentParser(description='Run the workshop ticket issuer')
    parser.add_argument('--db', required=True)
    parser.add_argument('--port', type=int, default=8711)
    options = parser.parse_args()
    serve_issuer(options.db, options.port)


if __name__ == '__main__':
    main()
