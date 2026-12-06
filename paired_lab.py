import argparse
import json
from collections import deque
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from collection.service import SiteHandler, initialize_workshop, serve_site
from demo import request_json, running_server


def unavailable(message):
    return 503, "application/json", json.dumps({"error": "lab_link", "message": message}).encode()


class Relay:
    def __init__(self, target):
        self.target = target
        self.mode = "pass"
        self.held = deque()

    def forward(self, message):
        target = urlsplit(self.target)
        if target.scheme != "http" or target.netloc != "127.0.0.1:{}".format(target.port):
            raise ValueError("relay destination must be a loopback HTTP origin")
        method, path, headers, body = message
        connection = HTTPConnection("127.0.0.1", target.port, timeout=2)
        try:
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            return response.status, response.getheader("Content-Type", "application/json"), response.read()
        except (OSError, HTTPException):
            return unavailable("peer unavailable")
        finally:
            connection.close()

    def transmit(self, message):
        if self.mode == "cut":
            return unavailable("link cut")
        if self.mode == "hold":
            self.held.append(message)
            return unavailable("request held")
        result = self.forward(message)
        if self.mode == "lose_reply":
            return unavailable("reply lost")
        return result

    def release(self):
        return self.forward(self.held.popleft())

    def handler(self):
        relay = self

        class Handler(BaseHTTPRequestHandler):
            def dispatch(self):
                length = int(self.headers.get("Content-Length", "0"))
                headers = {key: value for key, value in self.headers.items()
                           if key.lower() not in {"host", "connection", "content-length"}}
                body = self.rfile.read(length) if length else None
                code, media_type, data = relay.transmit((self.command, self.path, headers, body))
                self.send_response(code)
                self.send_header("Content-Type", media_type)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = dispatch

            def log_message(self, format, *args):
                pass

        return Handler


def alternate_proof(revision):
    return {"lesson": "morning", "artwork": revision + "-art", "revision": revision,
            "halves": {"A": {"id": "willow-west", "seam": "river-notch"},
                       "B": {"id": "alternate-east", "seam": "river-notch"}}}


def expect(call, status):
    actual, body = call
    if actual != status:
        raise RuntimeError("expected HTTP {}, got {}: {}".format(status, actual, body))
    return body


def check():
    with TemporaryDirectory(prefix="qingting-lab-") as directory:
        a_db, b_db = [Path(directory) / (station + ".sqlite") for station in ("A", "B")]
        initialize_workshop(a_db)
        initialize_workshop(b_db)
        with running_server(SiteHandler, a_db) as a:
            with running_server(SiteHandler, b_db) as b:
                relay = Relay(b)
                with running_server(relay.handler(), None) as link:
                    relay.mode = "hold"
                    expect(request_json(link, "/proof", alternate_proof("willow-v2")), 503)
                    expect(request_json(b, "/revision", key="willow-v2"), 404)
                    delivered, _, _ = relay.release()
                    if delivered != 200:
                        raise RuntimeError("held request returned HTTP {}".format(delivered))
                    expect(request_json(b, "/revision", key="willow-v2"), 200)
                    relay.mode = "lose_reply"
                    expect(request_json(link, "/proof", alternate_proof("willow-v3")), 503)
                    expect(request_json(b, "/revision", key="willow-v3"), 200)
                    expect(request_json(a, "/revision", key="willow-v3"), 404)
            with running_server(SiteHandler, b_db) as reopened:
                revision = expect(request_json(reopened, "/revision", key="willow-v3"), 200)
                if revision["halves"] != {"A": "willow-west", "B": "alternate-east"}:
                    raise RuntimeError("reopened B has unexpected proof: {}".format(revision))
                print(json.dumps({"held_revision": "willow-v2", "reopened_B": revision, "A_status_for_v3": 404}))


def main():
    parser = argparse.ArgumentParser(description="Run the workshop service or check the transport fixture")
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("check")
    server = commands.add_parser("serve")
    server.add_argument("host", choices=("127.0.0.1",))
    server.add_argument("port", type=int)
    args = parser.parse_args()
    if args.action == "check":
        check()
        return
    with TemporaryDirectory(prefix="qingting-api-") as directory:
        database = Path(directory) / "workshop.sqlite"
        initialize_workshop(database)
        serve_site(database, args.port)


if __name__ == "__main__":
    main()
