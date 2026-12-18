import http.client
import json
import os
import re
import socket
import struct
import time
import uuid
from urllib.parse import urlencode
from .common import Fault, require


class UnixHTTP(http.client.HTTPConnection):
    def __init__(self, path, timeout=30):
        super().__init__('localhost', timeout=timeout)
        self.path = str(path)

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


class Docker:
    def __init__(self, path='/var/run/docker.sock'):
        self.path = path

    def call(self, method, path, body=None, timeout=30, raw=False, missing=False):
        c = UnixHTTP(self.path, timeout)
        try:
            data = None if body is None else json.dumps(body).encode()
            c.request(method, '/v1.45' + path, data, {'Content-Type': 'application/json'})
            r = c.getresponse()
            b = r.read(4 * 1024 * 1024)
            if missing and r.status == 404:
                return None
            if r.status == 400:
                try: message = json.loads(b).get('message', '')
                except (ValueError, AttributeError): message = ''
                match = re.fullmatch(r'Requested CPUs are not available - requested [0-9,-]+, available: ([0-9,-]{1,4096})', message)
                if match:
                    cpus = set()
                    for span in match[1].split(','):
                        ends = span.split('-'); first = int(ends[0]); last = int(ends[-1])
                        require(0 <= first <= last < 8192, 'Invalid Docker CPU availability.', 502)
                        cpus.update(range(first, last + 1))
                    error = Fault('Docker cannot use this CPU allocation. Choose another physical core in Overview & access.', 409)
                    error.available_cpus = sorted(cpus)
                    raise error
            require(r.status < 300 or r.status == 304, 'Engine operation failed (Docker %s).' % r.status, 502)
            return b if raw else json.loads(b or b'null')
        finally:
            c.close()

    def inspect(self, name):
        return self.call('GET', '/containers/' + name + '/json', missing=True)

    def logs(self, name, tail=120, since=0):
        b = self.call('GET', '/containers/' + name + '/logs?' + urlencode({
            'stdout': 1, 'stderr': 1, 'tail': tail, 'since': since}), raw=True)
        parts = []
        while len(b) >= 8 and b[0] in (0, 1, 2) and b[1:4] == b'\0\0\0':
            size = struct.unpack('>I', b[4:8])[0]
            parts.append(b[8:8 + size]); b = b[8 + size:]
        parts.append(b)
        return b''.join(parts).decode('utf-8', 'replace')

    def input(self, name, text):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(5)
        try:
            s.connect(self.path)
            request = ('POST /v1.45/containers/' + name + '/attach?stdin=1&stream=1 HTTP/1.1\r\n'
                       'Host: localhost\r\nConnection: Upgrade\r\nUpgrade: tcp\r\nContent-Length: 0\r\n\r\n')
            s.sendall(request.encode())
            b = b''
            while b'\r\n\r\n' not in b and len(b) < 8192:
                part = s.recv(4096)
                require(part, 'Engine console closed.', 502)
                b += part
            require(b.startswith(b'HTTP/1.1 101'), 'Engine console is unavailable.', 502)
            s.sendall(text.encode())
        finally:
            s.close()

    def bridge(self, name, operation, argument='', key=''):
        require(operation in ('status', 'save', 'broadcast', 'kick'), 'Unsupported live action.')
        require(len(argument) <= 512 and '\n' not in argument and '\r' not in argument,
                'Keep messages on one line, at most 512 characters.')
        nonce = uuid.uuid4().hex
        # JSON quoting is valid for these ASCII NWScript string literals; reject
        # other control characters rather than permitting script/code injection.
        for v in (argument, key):
            require(v.isascii() and all(32 <= ord(c) < 127 for c in v), 'Use plain text for engine messages.')
        values = {'REQUEST': nonce, 'OPERATION': operation, 'ARGUMENT': argument, 'KEY': key}
        code = ' '.join('SetLocalString(GetModule(),"NWHOST_%s",%s);' % (k, json.dumps(v)) for k, v in values.items())
        since = int(time.time()) - 1
        self.input(name, 'eval ' + code + '\nrunscript nh_bridge\n')
        marker = 'NWHOST:' + nonce + ':'
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            logs = self.logs(name, tail=150, since=since)
            for line in logs.splitlines():
                if marker in line:
                    result = json.loads(line.split(marker, 1)[1])
                    require(not result.get('error'), result.get('error', ''), 409)
                    return result
            time.sleep(.15)
        raise Fault('The world did not answer the live request. Check its engine log.', 504)
