#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options:  env: -"""

















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import hashlib, html, json, os, re, sys, time
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

MAX_PAGES = 40
MAX_IMAGES = 300
MAX_IMAGE_BYTES = 6 << 20
MAX_PAGE_BYTES = 8 << 20
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Sentinel-SaveACopy/1.0'
KEEP = {'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'p', 'br', 'ul', 'ol', 'li', 'pre', 'code', 'table', 'thead', 'tbody', 'tr', 'td',
        'th', 'b', 'strong', 'i', 'em', 'u', 'a', 'img', 'blockquote', 'hr', 'dl', 'dt', 'dd', 'sup', 'sub', 'figure', 'figcaption',
        'caption', 'small', 'tt', 'kbd'}
BLOCKLIKE = {'div', 'section', 'article', 'main', 'center', 'font'}
DROP = {'script', 'style', 'noscript', 'iframe', 'object', 'embed', 'form', 'input', 'button', 'select', 'textarea', 'svg',
        'canvas', 'video', 'audio', 'nav', 'header', 'footer', 'aside', 'template', 'link', 'meta', 'head', 'title', 'dialog'}
JUNK = re.compile(r'(^|[\s_-])(ad|ads|advert\w*|banner|sponsor\w*|promo\w*|sidebar|side-bar|nav\w*|menu\w*|footer|header|'
                  r'cookie\w*|consent|gdpr|comment\w*|share|social|newsletter|subscribe|related|breadcrumb\w*|popup|modal|toolbar)($|[\s_-])', re.I)
VOID = {'br', 'hr', 'img'}
VOID_ALL = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'}
CELL_ATTR = {'colspan', 'rowspan'}


class _Clean(HTMLParser):
    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base, self.out, self.skip, self.stack = base, [], 0, []
        self.title, self.author, self.images, self.next_links, self.text = '', '', [], [], []
        self._in_title = False

    def _junk(self, a):
        return any(JUNK.search(a.get(k) or '') for k in ('class', 'id', 'role')) or (a.get('aria-hidden') == 'true') or \
            'display:none' in (a.get('style') or '').replace(' ', '').lower()

    def handle_starttag(self, tag, attrs):
        a = {k: (v or '') for k, v in attrs}
        if tag == 'title':
            self._in_title = True
        if tag == 'meta' and (a.get('name', '').lower() == 'author' or a.get('property', '').lower() in ('article:author', 'og:author')):
            self.author = self.author or a.get('content', '').strip()[:120]
        if tag in ('a', 'link') and (a.get('rel', '').lower() == 'next' or re.fullmatch(r'\s*(next( page)?|next chapter|>>|&gt;&gt;|»)\s*', a.get('title', '') or '', re.I)):
            if a.get('href'):
                self.next_links.append(urljoin(self.base, a['href']))
        if self.skip:
            if tag not in VOID_ALL:
                self.skip += 1
            return
        if tag in DROP or (tag not in KEEP and tag not in BLOCKLIKE and tag not in ('span', 'body', 'html', 'label', 'abbr', 'cite', 'time', 'mark', 'q', 's', 'del', 'ins')):
            if tag not in VOID_ALL and tag in DROP:
                self.skip = 1
            return
        if self._junk(a) and tag not in ('a', 'img', 'b', 'i', 'strong', 'em', 'td', 'th', 'tr'):
            if tag not in VOID_ALL:
                self.skip = 1
            return
        if tag in BLOCKLIKE:
            self.out.append('\n')
            return
        if tag not in KEEP:
            return
        keep = ''
        if tag == 'a':
            h = urljoin(self.base, a.get('href', ''))
            if urlparse(h).scheme in ('http', 'https'):
                keep = f' href="{html.escape(h)}" rel="noreferrer noopener" target="_blank"'
        elif tag == 'img':
            s = a.get('src') or a.get('data-src') or ''
            s = urljoin(self.base, s)
            if urlparse(s).scheme not in ('http', 'https'):
                return
            self.images.append(s)
            keep = f' data-img="{len(self.images) - 1}" alt="{html.escape(a.get("alt", "")[:200])}"'
        elif tag in ('td', 'th'):
            keep = ''.join(f' {k}="{html.escape(a[k])}"' for k in CELL_ATTR if re.fullmatch(r'\d{1,2}', a.get(k, '')))
        self.out.append(f'<{tag}{keep}>')
        if tag not in VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag == 'title':
            self._in_title = False
        if self.skip:
            if tag not in VOID_ALL:
                self.skip -= 1
            return
        if tag in BLOCKLIKE:
            self.out.append('\n')
            return
        if tag in KEEP and tag not in VOID and tag in self.stack:
            while self.stack:
                t = self.stack.pop()
                self.out.append(f'</{t}>')
                if t == tag:
                    break

    def handle_data(self, data):
        if self._in_title:
            self.title += data
            return
        if self.skip:
            return
        self.out.append(html.escape(data, quote=False))
        if data.strip():
            self.text.append(data.strip())

    def result(self):
        while self.stack:
            self.out.append(f'</{self.stack.pop()}>')
        body = re.sub(r'\n{3,}', '\n\n', ''.join(self.out)).strip()
        if not self.author:
            m = re.search(r'\b(?:by|written by|author:?)\s+([A-Z][\w .\'-]{1,60})', ' '.join(self.text[:60]))
            self.author = m.group(1).strip() if m else ''
        return body


def clean(page_html, base):
    ""
    p = _Clean(base)
    p.feed(page_html)
    p.close()
    body = p.result()
    return {'title': re.sub(r'\s+', ' ', html.unescape(p.title)).strip()[:200], 'author': p.author, 'html': body,
            'images': p.images, 'next': p.next_links, 'text': ' '.join(p.text)}


def fetch(url, limit=MAX_PAGE_BYTES, timeout=30):
    ""
    if urlparse(url).scheme not in ('http', 'https'):
        raise ValueError('only http(s) addresses')
    import http.client
    import urllib.request
    rq = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'text/html,image/*;q=0.8,*/*;q=0.5'})
    try:
        with urllib.request.urlopen(rq, timeout=timeout) as r:
            data = r.read(limit + 1)
            if len(data) > limit:
                raise ValueError('the page is too big to keep')
            return data, r.geturl(), r.headers.get('Content-Type', '')
    except http.client.HTTPException as e:
        raise OSError(f'the transfer was cut off ({type(e).__name__})') from None


def _decode(data, ctype):
    m = re.search(r'charset=([\w-]+)', ctype or '', re.I) or re.search(rb'<meta[^>]+charset=["\']?([\w-]+)', data[:4000], re.I)
    enc = (m.group(1).decode() if isinstance(m.group(1), bytes) else m.group(1)) if m else 'utf-8'
    try:
        return data.decode(enc, 'replace')
    except LookupError:
        return data.decode('utf-8', 'replace')


def _next_page(cur, nexts, seen):
    ""
    cu = urlparse(cur)
    for n in nexts:
        nu = urlparse(n)
        if nu.netloc == cu.netloc and n.split('#')[0] not in seen and os.path.dirname(nu.path.rstrip('/')) == os.path.dirname(cu.path.rstrip('/')):
            return n.split('#')[0]
    return None


def safe_key(key):
    return re.sub(r'[^\w.-]', '_', str(key))[:80] or 'game'


def gdir(root, key):
    return os.path.join(root, safe_key(key))


def grab(url, fetcher=fetch):
    ""
    seen, pages, cur = [], [], url
    while cur and len(seen) < MAX_PAGES:
        data, final, ctype = fetcher(cur)
        seen.append(cur.split('#')[0])
        if final.split('#')[0] != cur.split('#')[0]:
            seen.append(final.split('#')[0])
        c = clean(_decode(data, ctype), final)
        pages.append(c)
        cur = _next_page(final, c['next'], seen)
    first = pages[0]
    imgs, parts = [], []
    for i, c in enumerate(pages):
        off = len(imgs)
        imgs += c['images']
        h = re.sub(r'data-img="(\d+)"', lambda m: f'data-img="{int(m.group(1)) + off}"', c['html'])
        parts.append(h if i == 0 else f'<hr><p class="gcpage">Page {i + 1}</p>{h}')
    return {'title': first['title'] or urlparse(url).netloc, 'author': next((c['author'] for c in pages if c['author']), ''),
            'html': '\n'.join(parts), 'images': imgs, 'text': ' '.join(c['text'] for c in pages)}, seen


def save(root, key, url, name='', fetcher=fetch):
    ""
    page, seen = grab(url, fetcher)
    gid = hashlib.sha1(url.encode()).hexdigest()[:12]
    d = os.path.join(gdir(root, key), gid)
    os.makedirs(d, exist_ok=True)
    kept = {}
    for i, iu in enumerate(page['images'][:MAX_IMAGES]):
        try:
            data, _f, ctype = fetcher(iu, MAX_IMAGE_BYTES)
        except Exception:
            continue
        ext = {'image/png': '.png', 'image/gif': '.gif', 'image/webp': '.webp', 'image/jpeg': '.jpg'}.get((ctype or '').split(';')[0].strip(), '')
        if not ext:
            m = re.search(r'\.(png|gif|webp|jpe?g)(\?|$)', iu, re.I)
            ext = '.' + m.group(1).lower().replace('jpeg', 'jpg') if m else ''
        if not ext:
            continue
        fn = f'img{i:03d}{ext}'
        open(os.path.join(d, fn), 'wb').write(data)
        kept[i] = fn
    body = re.sub(r'<img data-img="(\d+)"', lambda m: f'<img src="{kept[int(m.group(1))]}"' if int(m.group(1)) in kept else '<img hidden', page['html'])
    meta = {'id': gid, 'title': (name or page['title'])[:120], 'page_title': page['title'], 'author': page['author'], 'url': url,
            'saved': time.strftime('%Y-%m-%d %H:%M'), 'pages': len(seen), 'images': len(kept),
            'hash': hashlib.sha1(page['text'].encode('utf-8', 'replace')).hexdigest()}
    open(os.path.join(d, 'page.html'), 'w', encoding='utf-8').write(body)
    open(os.path.join(d, 'page.txt'), 'w', encoding='utf-8').write(text_version(meta, body))
    json.dump(meta, open(os.path.join(d, 'meta.json'), 'w', encoding='utf-8'), indent=1)
    return meta


TEXT_COLS = 100


def text_version(meta, body):
    ""

    import textwrap
    t = re.sub(r'(?is)<h[1-6][^>]*>(.*?)</h[1-6]>', lambda m: '\n\n' + re.sub(r'<[^>]+>', '', m.group(1)).strip().upper() + '\n\n', body)
    t = re.sub(r'(?i)<img[^>]*alt="([^"]*)"[^>]*>', lambda m: f'[picture: {m.group(1)}]' if m.group(1) else '[picture]', t)
    t = re.sub(r'(?i)<li[^>]*>', '\n- ', t)
    t = re.sub(r'(?i)</t[dh]>\s*<t[dh][^>]*>', ' | ', t)
    t = re.sub(r'(?i)<br\s*/?>|</p>|</tr>|</li>|<hr>|</pre>|</blockquote>|</dt>|</dd>', '\n', t)
    t = re.sub(r'<[^>]+>', '', t)
    t = html.unescape(t)
    out = [meta.get('page_title') or meta.get('title', ''), ('by ' + meta['author']) if meta.get('author') else '', 'From ' + meta.get('url', ''), '']
    for para in re.split(r'\n', t):
        para = re.sub(r'[ \t]+', ' ', para).strip()
        if not para:
            if out and out[-1] != '':
                out.append('')
            continue
        out += textwrap.wrap(para, TEXT_COLS, subsequent_indent='  ' if para.startswith('- ') else '') or ['']
    return '\n'.join(x for x in out if x is not None).strip('\n') + '\n'


def listing(root, key):
    d = gdir(root, key)
    out = []
    for gid in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        try:
            out.append(json.load(open(os.path.join(d, gid, 'meta.json'), encoding='utf-8')))
        except (OSError, ValueError):
            continue
    return sorted(out, key=lambda m: m.get('saved', ''))


def check(root, key, gid, fetcher=fetch):
    ""
    m = json.load(open(os.path.join(gdir(root, key), gid, 'meta.json'), encoding='utf-8'))
    page, _seen = grab(m['url'], fetcher)
    h = hashlib.sha1(page['text'].encode('utf-8', 'replace')).hexdigest()
    return {'changed': h != m.get('hash'), 'when': time.strftime('%Y-%m-%d %H:%M')}


def remove(root, key, gid):
    import shutil
    d = os.path.join(gdir(root, key), gid)
    if re.fullmatch(r'[0-9a-f]{12}', gid) and os.path.isdir(d):
        shutil.rmtree(d)
        return True
    return False


VIEW_CSS = ('body{font:16px/1.6 Segoe UI,system-ui,sans-serif;max-width:860px;margin:24px auto;padding:0 20px;color:#1d2230;background:#fbfaf7}'
            'img{max-width:100%;height:auto}pre{white-space:pre-wrap;background:#f0eee8;padding:10px;border-radius:6px}'
            'table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:4px 8px}.gchead{font-size:13px;color:#596079;border-bottom:1px solid #ddd;'
            'padding-bottom:10px;margin-bottom:18px}.gcpage{font-size:13px;color:#888}a{color:#1f55c9}mark{background:#ffe35a}')


def view_html(root, key, gid, q=''):
    ""

    d = os.path.join(gdir(root, key), gid)
    m = json.load(open(os.path.join(d, 'meta.json'), encoding='utf-8'))
    body = open(os.path.join(d, 'page.html'), encoding='utf-8').read()
    if q:
        body = re.sub(r'<img src="(img\d{3}\.(?:png|gif|webp|jpg))"', lambda mm: f'<img src="{mm.group(1)}{html.escape(q)}"', body)
    head = (f'<div class="gchead"><b>{html.escape(m["page_title"] or m["title"])}</b>' + (f' &middot; by {html.escape(m["author"])}' if m.get('author') else '')
            + f'<br>From <a href="{html.escape(m["url"])}" target="_blank" rel="noreferrer noopener">{html.escape(m["url"])}</a> &middot; saved {html.escape(m["saved"])}'
            + (f' &middot; {m["pages"]} pages joined' if m.get('pages', 1) > 1 else '') + '</div>')
    return (f'<!doctype html><html><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src \'self\'; style-src \'unsafe-inline\'">'
            f'<style>{VIEW_CSS}</style><title>{html.escape(m["title"])}</title></head><body>{head}{body}</body></html>')


def main(a):
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); return 0 if a else 2
    if a[0] == 'save' and len(a) == 4:
        m = save(a[1], a[2], a[3]); print(json.dumps(m)); return 0
    if a[0] == 'list' and len(a) == 3:
        for m in listing(a[1], a[2]):
            print(f'  {m["id"]}  {m["saved"]}  {m["title"]}  ({m["url"]})')
        return 0
    if a[0] == 'check' and len(a) == 4:
        print(json.dumps(check(a[1], a[2], a[3]))); return 0
    if a[0] == 'clean' and len(a) in (2, 3):
        print(clean(open(a[1], encoding='utf-8', errors='replace').read(), a[2] if len(a) == 3 else 'http://example.invalid/')['html']); return 0
    sys.stderr.write('guidecopy: error: unknown command (see --help)\n')
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
