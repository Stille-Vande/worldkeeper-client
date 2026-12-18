#!/usr/bin/env python3
"""Download, verify and install Worldkeeper on a Linux Docker host."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

BASE = 'https://client.dungeon-master.ai'
MAX_RELEASE = 64 * 1024**2
MAX_EXTRACTED = 128 * 1024**2


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise RuntimeError('Unexpected download redirect.')


def fetch(path, limit):
    opener = urllib.request.build_opener(NoRedirect())
    request = urllib.request.Request(
        BASE + path, headers={'User-Agent': 'Worldkeeper-Python-Installer/1.0'})
    with opener.open(request, timeout=60) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise RuntimeError('Installer download exceeded its size limit.')
    return data


def release_info(raw):
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise RuntimeError('Invalid release manifest.')
    name, sha, size = (value.get(key) for key in ('filename', 'sha256', 'bytes'))
    if not (isinstance(name, str) and re.fullmatch(
            r'worldkeeper-client-[0-9]+\.[0-9]+\.[0-9]+\.tar\.gz', name)
            and isinstance(sha, str) and re.fullmatch('[a-f0-9]{64}', sha)
            and type(size) is int and 0 < size <= MAX_RELEASE):
        raise RuntimeError('Invalid release manifest.')
    return name, sha, size


def unpack(archive, target):
    seen, total = set(), 0
    with tarfile.open(archive, 'r:gz') as tar:
        for member in tar:
            name = member.name.rstrip('/') if member.isdir() else member.name
            parts = name.split('/')
            if (not name or '\\' in name or any(p in ('', '.', '..') for p in parts)
                    or any(ord(c) < 32 for c in name)
                    or parts[0] != 'worldkeeper-client' or name in seen
                    or not (member.isdir() or member.isfile()) or member.sparse):
                raise RuntimeError('Unsafe installer archive.')
            seen.add(name)
            total += member.size
            if total > MAX_EXTRACTED or len(seen) > 2000:
                raise RuntimeError('Installer archive exceeded its limits.')
            path = target.joinpath(*parts)
            if member.isdir():
                path.mkdir(parents=True, exist_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                with tar.extractfile(member) as source, path.open('xb') as dest:
                    shutil.copyfileobj(source, dest)
                # Build contexts need readable source files, inside the private temp directory.
                path.chmod(0o644)
    root = target / 'worldkeeper-client'
    if not (root / 'install.py').is_file():
        raise RuntimeError('Installer package is incomplete.')
    return root


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prefix', help='Installation directory (default: /opt/worldkeeper)')
    parser.add_argument('--listen', help='Loopback or trusted LAN IPv4 address')
    parser.add_argument('--hostname', help='Optional DNS hostname for this host')
    parser.add_argument('--port', type=int, choices=[5121], help='Client TCP/UDP port (5121)')
    args = parser.parse_args(argv)
    if sys.platform != 'linux' or os.uname().machine not in ('x86_64', 'amd64'):
        raise RuntimeError('Worldkeeper requires Linux x86-64.')
    if os.geteuid() != 0:
        raise RuntimeError('Run this installer with sudo python3 install.py.')
    if not shutil.which('docker'):
        raise RuntimeError('Install Docker Engine and the Compose plugin first: https://docs.docker.com/engine/install/')
    print('Downloading and verifying the latest Worldkeeper release…', flush=True)
    name, sha, size = release_info(fetch('/releases/latest.json', 16384))
    raw = fetch('/releases/' + name, size)
    if len(raw) != size or hashlib.sha256(raw).hexdigest() != sha:
        raise RuntimeError('Installer checksum verification failed.')
    with tempfile.TemporaryDirectory(prefix='worldkeeper-install-') as temporary:
        work = Path(temporary)
        archive = work / 'release.tar.gz'
        archive.write_bytes(raw)
        target = work / 'release'
        target.mkdir()
        root = unpack(archive, target)
        forwarded = []
        for key, value in vars(args).items():
            if value is not None:
                forwarded.extend(['--' + key, str(value)])
        subprocess.run([sys.executable, str(root / 'install.py'), *forwarded], check=True)


if __name__ == '__main__':
    try:
        main()
    except (Exception, KeyboardInterrupt) as error:
        raise SystemExit('Installation stopped: ' + str(error)) from None
