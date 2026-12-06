import json
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from collection.service import SiteHandler, initialize_workshop
from issue.service import IssuerHandler
from workshop import dumps, open_server


def request_json(base, path, body=None, *, key=None):
    if key is not None:
        path = f'{path}?{urlencode({"id": key})}'
    data = dumps(body).encode('utf-8') if body is not None else None
    headers = {'Content-Type': 'application/json'} if data is not None else {}
    request = Request(base + path, data=data, headers=headers)
    try:
        response = urlopen(request, timeout=5)
    except HTTPError as error:
        with error:
            return error.code, json.load(error)
    with response:
        return response.status, json.load(response)


@contextmanager
def running_server(handler, database, **attributes):
    with open_server(handler, database, 0, **attributes) as server:
        thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True)
        thread.start()
        try:
            yield f'http://127.0.0.1:{server.server_port}'
        finally:
            server.shutdown()
            thread.join()


def expect_ok(base, path, body=None, *, key=None):
    status, result = request_json(base, path, body, key=key)
    if status != 200:
        raise RuntimeError(f'{path} returned {status}: {result}')
    return result


def demo_trial(site, ticket, station, colors):
    return expect_ok(site, '/trials', {
        'kind': 'actual', 'id': f'{ticket["request"]}-{station}', 'ticket': ticket['id'],
        'plan': ticket['terms']['plans'][station], 'station': station, 'colors': colors,
    })


def main():
    with TemporaryDirectory(prefix='qingting-demo-') as directory:
        database = Path(directory) / 'workshop.sqlite'
        initialize_workshop(database)
        issued = []
        with running_server(SiteHandler, database) as site:
            with running_server(IssuerHandler, database) as issuer:
                for kind in ('candidate', 'fixed'):
                    order = {'request': f'demo-{kind}', 'paper': f'paper-{kind}', 'revision': 'willow-v1',
                             'plans': [f'{kind}-a', f'{kind}-b']}
                    if kind == 'fixed':
                        order['fixed_color'] = '赭'
                    ticket = expect_ok(issuer, '/issue_ticket', order)
                    if ticket['terms']['first_station'] != 'A':
                        raise RuntimeError('the sample must start at station A')
                    actual_a = demo_trial(site, ticket, 'A', ['赭'])
                    first = expect_ok(site, '/impress', {'stage': 'first', 'op': f'demo-{kind}-first',
                                                         'ticket': ticket, 'station': 'A', 'trial': actual_a['id']})
                    issued.append((kind, order, ticket, first))
            sheets = []
            for kind, order, ticket, first in issued:
                later = ['蓝', '赭'] if kind == 'candidate' else ['赭']
                actual_b = demo_trial(site, ticket, 'B', later)
                second = expect_ok(site, '/impress', {'stage': 'second', 'op': f'demo-{kind}-second',
                                                      'ticket': ticket['id'], 'station': 'B', 'trial': actual_b['id'],
                                                      'half': first['half'], 'handoff': first['handoff']})
                receipts = [first['impression']['receipt'], second['impression']['receipt']]
                sheet = expect_ok(site, '/collect', {'ticket': ticket['id'], 'paper': order['paper'],
                                                    'receipts': receipts[::-1]})
                sheets.append((kind, order, ticket, later, receipts, sheet))
        with running_server(SiteHandler, database) as reopened:
            for kind, order, ticket, later, receipts, sheet in sheets:
                recovered = expect_ok(reopened, '/lookup', key=sheet['id'])
                actual = [[entry['station'], entry['color'], entry['sequence']] for entry in recovered['impressions']]
                expected = [['A', '赭', 1], ['B', '赭', 2]]
                downstream_actual = {'color': recovered['color'], 'receipts': [i['receipt'] for i in recovered['impressions']]}
                downstream_expected = {'color': '赭', 'receipts': receipts}
                if actual != expected or recovered != sheet or downstream_actual != downstream_expected:
                    raise RuntimeError(f'incorrect archived sample for {kind}: {recovered}')
                event = {'case_id': 'T5.follow_actual_color' if kind == 'candidate' else 'T5',
                         'input': {'order': order, 'actual_A': ['赭'], 'actual_B': later},
                         'expected': expected, 'actual': actual,
                         'downstream_expected': downstream_expected, 'downstream_actual': downstream_actual,
                         'code_paths': ['issue/feasibility.py', 'press/first.py', 'press/handoff.py',
                                        'press/join.py', 'collection/archive.py', 'collection/readback.py'],
                         'oracle': '甲实测只有赭，乙含赭。第一道是甲，第二道需继续赭，原执按实印顺序封存。'}
                print('POINTWISE_SCENARIO ' + dumps(event))


if __name__ == '__main__':
    main()
