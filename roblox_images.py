"""Repair only the Roblox thumbnail CDN DNS entry on Windows."""
import concurrent.futures
import ctypes
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.request

HOST = 'tr.rbxcdn.com'
HOSTS = Path(os.environ['SystemRoot']) / 'System32/drivers/etc/hosts'
MARK = b'# roblox.bat: thumbnail CDN'
CURL = Path(os.environ['SystemRoot']) / 'System32/curl.exe'

IPCONFIG = CURL.with_name('ipconfig.exe')
# Public game artwork. A real WebP response is required before changing hosts.
COVER = '180DAY-096f7ee8ea38e673371f4963a0956d1e/384/216/Image/Webp/noFilter'


def fetch(path, ip=None):
    args = [str(CURL), '--disable', '--noproxy', '*', '--silent', '--fail', '--max-time', '5', '--max-filesize', '4194304']
    if ip:
        args += ['--resolve', f'{HOST}:443:{ip}']
    p = subprocess.run(args + ['https://' + HOST + '/' + path], capture_output=True)
    return p.returncode == 0 and p.stdout[:4] == b'RIFF' and p.stdout[8:12] == b'WEBP'


def resolve(url):
    try:
        request = urllib.request.Request(url, headers={'Accept': 'application/dns-json'})
        with urllib.request.urlopen(request, timeout=5) as response:
            answers = json.load(response).get('Answer', [])
        return [str(ip) for a in answers if a.get('type') == 1
                for ip in [ipaddress.IPv4Address(a['data'])] if ip.is_global][:3]
    except (OSError, ValueError):
        return []


def update(ip, hosts=HOSTS):
    # Preserve unrelated bytes (including comments and original encoding).
    with hosts.open('r+b') as f:
        before = f.read()
        lines = before.splitlines(keepends=True)
        keep = [line for line in lines if not re.fullmatch(
            rb'[0-9.]+[ \t]+tr\.rbxcdn\.com[ \t]+' + re.escape(MARK), line.rstrip(b'\r\n'))]
        if ip and any(HOST.encode() in line.partition(b'#')[0].lower().split()[1:] for line in keep):
            raise RuntimeError('Existing custom hosts entry for tr.rbxcdn.com. No edit made.')
        after = b''.join(keep)
        if ip:
            if after and not after.endswith(b'\n'):
                after += b'\r\n'
            after += ip.encode('ascii') + b' ' + HOST.encode() + b' ' + MARK + b'\r\n'
        if after == before:
            return False
        try:
            f.seek(0)
            f.write(after)
            f.truncate()
            f.flush()
            os.fsync(f.fileno())
        except OSError:
            f.seek(0)
            f.write(before)
            f.truncate()
            raise
        return True


def find_address():
    urls = ['https://dns.google/resolve?name=tr.rbxcdn.com&type=A',
            'https://cloudflare-dns.com/dns-query?name=tr.rbxcdn.com&type=A']
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        ips = dict.fromkeys(ip for group in pool.map(resolve, urls) for ip in group)
        if not ips:
            raise RuntimeError('No public DNS answers from Google or Cloudflare.')
        probes = {pool.submit(fetch, COVER, ip): ip for ip in ips}
        for result in concurrent.futures.as_completed(probes):
            if result.result():
                return probes[result]
    raise RuntimeError('No verified WebP response from the CDN. Check your connection or the sample URL.')


def flush():
    if subprocess.run([str(IPCONFIG), '/flushdns'], capture_output=True).returncode:
        print('Could not refresh DNS cache. Restart Windows if necessary.')


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument('--check', action='store_true', help='test without editing hosts')
    options.add_argument('--undo', action='store_true', help='remove only the managed entry')
    args = parser.parse_args()
    if args.check:
        print('Windows image download:', 'OK' if fetch(COVER) else 'FAILED')
        print('Verified CDN address:', find_address())
        return
    if not ctypes.windll.shell32.IsUserAnAdmin():
        raise RuntimeError('Run roblox.bat as administrator to edit hosts.')
    if args.undo:
        if update(None):
            flush()
            print('Removed the Roblox image override.')
        else:
            print('No managed override found.')
        return
    if fetch(COVER):
        print('Roblox images are already reachable. No changes needed.')
        return
    address = find_address()
    previous = HOSTS.read_bytes()
    changed = update(address)
    applied = HOSTS.read_bytes()
    try:
        flush()
        for attempt in range(3):
            if fetch(COVER):
                print('Image downloaded. Reopen Roblox to reload thumbnails.')
                return
            time.sleep(1)
        raise RuntimeError('Image verification failed.')
    except Exception:
        if changed and HOSTS.read_bytes() == applied:
            HOSTS.write_bytes(previous)
            flush()
            print('Restored the previous hosts file.')
        raise


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print('ERROR:', error)
        sys.exit(1)
