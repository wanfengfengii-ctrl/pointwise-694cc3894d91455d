"""JSON HTTP client used by trusted classroom endpoints to reach the paired B site."""
import json
from dataclasses import dataclass
from http.client import HTTPConnection, HTTPException
from urllib.parse import urlsplit

from workshop import BusinessError, dumps


class PeerUnavailable(BusinessError):
    """Raised when the remote trusted endpoint cannot be reached."""

    def __init__(self, message='paired peer is unreachable'):
        super().__init__('peer_unavailable', message, 202)


@dataclass(frozen=True)
class PeerReply:
    status: int
    body: dict


def loopback_origin(peer):
    target = urlsplit(peer)
    if target.scheme != 'http' or target.netloc != '127.0.0.1:{}'.format(target.port):
        raise BusinessError('invalid_input', 'the paired peer must be a loopback HTTP origin')
    return target


def call_peer(peer, path, body):
    """POST a JSON object to the trusted peer and return its decoded JSON reply."""
    target = loopback_origin(peer)
    connection = HTTPConnection('127.0.0.1', target.port, timeout=3)
    data = dumps(body).encode('utf-8')
    try:
        connection.request('POST', path, body=data,
                           headers={'Content-Type': 'application/json; charset=utf-8'})
        response = connection.getresponse()
        raw = response.read()
        status = response.status
    except (OSError, HTTPException) as error:
        raise PeerUnavailable() from error
    finally:
        connection.close()
    try:
        decoded = json.loads(raw.decode('utf-8'))
    except (ValueError, UnicodeError) as error:
        raise PeerUnavailable('paired peer returned an undecodable reply') from error
    if not isinstance(decoded, dict):
        raise PeerUnavailable('paired peer returned a malformed reply')
    # A 503 from the relay link is a transport phenomenon, not a business verdict.
    if status == 503:
        raise PeerUnavailable(decoded.get('message', 'paired link unavailable'))
    return PeerReply(status, decoded)
