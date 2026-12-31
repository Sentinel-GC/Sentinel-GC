#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""












import hashlib
import json
import os
import re
import time
import urllib.request
import http.client

REPO = 'Sentinel-GC/Sentinel-GC'
API = 'https://api.github.com/repos/%s/releases/latest' % REPO
DL = 'https://github.com/%s/releases/download/' % REPO
PAGE = 'https://github.com/%s/releases/latest' % REPO
ASSET = 'engine.zip'
EVERY = 24 * 3600
MAX_ZIP = 200 << 20
AGENT = 'Sentinel-GC-update-check'


class UpdateError(Exception):
    pass


def api_url():
    return os.environ.get('SENTINEL_UPDATE_API') or API


def dl_prefix():
    return os.environ.get('SENTINEL_UPDATE_DL') or DL


def vtuple(text):
    ""
    m = re.fullmatch(r'v?(\d+(?:\.\d+){0,3})', (text or '').strip())
    return tuple(int(x) for x in m.group(1).split('.')) if m else None


def newer(tag, mine):
    a, b = vtuple(tag), vtuple(mine)
    if not a or not b:
        return False
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) > b + (0,) * (n - len(b))


def release_of(engine_dir):
    ""
    try:
        t = open(os.path.join(engine_dir, 'RELEASE'), encoding='utf-8').read().strip()
    except OSError:
        return ''
    return t if vtuple(t) else ''


def offer(rel, mine):
    ""

    if not isinstance(rel, dict) or rel.get('draft') or rel.get('prerelease'):
        return None
    tag = str(rel.get('tag_name') or '')
    if not newer(tag, mine):
        return None
    out = {'version': '.'.join(str(x) for x in vtuple(tag)), 'url': '', 'size': 0, 'sha256': '', 'page': PAGE}
    for a in rel.get('assets') or []:
        if not isinstance(a, dict) or a.get('name') != ASSET:
            continue
        url, size = str(a.get('browser_download_url') or ''), a.get('size')
        dig = str(a.get('digest') or '')
        m = re.fullmatch(r'sha256:([0-9a-fA-F]{64})', dig)
        if url.startswith(dl_prefix()) and isinstance(size, int) and 0 < size <= MAX_ZIP and m:
            out.update(url=url, size=size, sha256=m.group(1).lower())
        break
    return out


def _get(url, timeout=8):
    req = urllib.request.Request(url, headers={'User-Agent': AGENT, 'Accept': 'application/vnd.github+json'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(4 << 20)


def check(mine, cache, now=None, force=False):
    ""

    if not vtuple(mine):
        return None
    now = time.time() if now is None else now
    try:
        c = json.load(open(cache, encoding='utf-8'))
    except (OSError, ValueError):
        c = {}
    if not force and isinstance(c, dict) and c.get('api') == api_url() and 0 <= now - float(c.get('at') or 0) < EVERY:
        return offer(c.get('release'), mine)
    try:
        rel = json.loads(_get(api_url()).decode('utf-8', 'replace'))
    except (OSError, ValueError, http.client.HTTPException):
        return offer(c.get('release'), mine) if isinstance(c, dict) and c.get('api') == api_url() else None
    keep = {'tag_name': rel.get('tag_name'), 'draft': rel.get('draft'), 'prerelease': rel.get('prerelease'),
            'assets': [{k: a.get(k) for k in ('name', 'browser_download_url', 'size', 'digest')}
                       for a in (rel.get('assets') or []) if isinstance(a, dict) and a.get('name') == ASSET]} \
        if isinstance(rel, dict) else None
    try:
        tmp = cache + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump({'at': now, 'api': api_url(), 'release': keep}, f)
        os.replace(tmp, cache)
    except OSError:
        pass
    return offer(keep, mine)


def download(off, prog, progress=None):
    ""

    if not off or not off.get('url') or not off.get('sha256'):
        raise UpdateError('this release has no engine.zip with a listed checksum: download it from the release page')
    if not off['url'].startswith(dl_prefix()):
        raise UpdateError('the update address is not the project release address: nothing was downloaded')
    part, dst = os.path.join(prog, 'engine.zip.part'), os.path.join(prog, 'engine.zip')
    h, got = hashlib.sha256(), 0
    try:
        req = urllib.request.Request(off['url'], headers={'User-Agent': AGENT})
        with urllib.request.urlopen(req, timeout=30) as r, open(part, 'wb') as f:
            while True:
                b = r.read(1 << 16)
                if not b:
                    break
                got += len(b)
                if got > off['size']:
                    raise UpdateError('the download is larger than the release says: nothing was installed')
                h.update(b)
                f.write(b)
                if progress:
                    progress(got, off['size'])
        if got != off['size']:
            raise UpdateError('the download was cut off (%d of %d bytes): try again' % (got, off['size']))
        if h.hexdigest() != off['sha256']:
            raise UpdateError('the downloaded file does not match the release checksum: nothing was installed')
        os.replace(part, dst)
    except (OSError, http.client.HTTPException) as e:
        _rm(part)
        raise UpdateError('the update could not be downloaded (%s): try again' % (getattr(e, 'reason', None) or e))
    except UpdateError:
        _rm(part)
        raise
    return dst


def _rm(p):
    try:
        os.remove(p)
    except OSError:
        pass


if __name__ == '__main__':
    import sys
    import clierr as _ce_; _ce_.guard(__doc__)
    if len(sys.argv) == 2 and vtuple(sys.argv[1]):
        print(json.dumps(check(sys.argv[1], os.path.join(os.environ.get('TEMP') or '/tmp', 'sentinel_update_check.json'), force=True)))
    else:
        sys.stderr.write('usage: selfupdate.py <my release, e.g. 1.0.1>   - asks GitHub and prints the update offered (or null)\n')
        sys.exit(2)
