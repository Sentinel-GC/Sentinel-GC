#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --ledger --replay --reports env: -"""



















import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import glob, json, os, re, sys, time

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
STORE = os.path.join(ROOT, 'config', 'sparring_breaks.json')
TIMING = [(r'interrupt check|\binterrupts?\b', 'timing-interrupts'), (r'clock reads?|time jump|\btimer\b|\bmftb\b', 'timing-clock'),
          (r'breakpoint', 'gfx-gx-fifo-breakpoint'), (r'\bfreeze|froze|hang|watchdog|GXAbortFrame|GPU reset', 'gfx-gx-fifo'),
          (r'SOUNDS WRONG|crackle|sound fell behind|underrun', 'sound-mix'), (r'PICTURE WRONG|black screen|blank|garbage', 'gfx-basic')]
TEMPLATES = {
    'timing-interrupts': 'a program that arms the VI, DSP and PE interrupts and counts how often each fires per field; right answer: the hardware rates (VI 2 a frame, PE once per draw-done)',
    'timing-clock': 'a program that reads the time base (mftb) and the decrementer across a known number of VI fields; right answer: the time base ticks at 40.5 MHz (the 162 MHz bus / 4), a field every 1/59.94 s',
    'gfx-gx-fifo-breakpoint': 'a FIFO with a breakpoint mid-list: the GP must stop there and raise the interrupt before the rest draws; right answer: only the first quads in the picture until the breakpoint is cleared',
    'gfx-gx-fifo': 'a long draw list with draw-done tokens between parts; right answer: every token seen in order, the picture complete',
    'sound-mix': 'AI DMA plays known sine tones from RAM (no Nintendo microcode); right answer: each tone at its frequency and level, no gap',
    'gfx-basic': 'flat quads in known colours and places (as SP-01) at the size / format the game used',
}


def features(text):
    import sparring
    t = text or ''
    return sorted(set(sparring.features_of(t)) | {f for pat, f in TIMING if re.search(pat, t, re.I)})


def load(store=None):
    try:
        return json.load(open(store or STORE))
    except (OSError, ValueError):
        return {'_doc': 'tools/sparringbreaks.py: where each game broke (release ledger, the run reports and replay check, postmortems)', 'breaks': []}


def from_ledger(path, games):
    out = []
    try:
        rows = [json.loads(l) for l in open(path, encoding='utf-8') if l.strip()]
    except (OSError, ValueError):
        return out
    for r in rows:
        if r.get('stage') not in ('gamecheck', 'deeprun', 'blackbox', 'sparring'):
            continue
        for l in r.get('fails', []):
            gs = [g for g in games if re.search(r'\b' + re.escape(g) + r'\b', l)]
            for g in gs[:1]:
                out.append({'game': g, 'source': f'release {r["stage"]}', 'when': r.get('when', ''), 'text': l[:200]})
    return out


def from_reports(dirs):
    out = []
    for d in dirs:
        for rp in sorted(glob.glob(os.path.join(d, '**', 'report.txt'), recursive=True)):
            txt = open(rp, encoding='utf-8', errors='replace').read()
            m = re.search(r'=== Sentinel run report: (\S+) \((\w+)\), (\S+ \S+)', txt)
            if not m:
                continue
            game, when = m.group(1), m.group(3)
            for mm in re.finditer(r'#(\d+) at (\d+:\d+) \(VI field (\d+)\) ([A-Z][A-Z ]+?)(?:,|$)', txt, re.M):
                why = ''
                sm = re.search(r'\d+: ' + re.escape(mm.group(4).strip().split()[0].lower()) + r'[^\n]*', txt, re.I)
                if sm:
                    why = sm.group(0)
                out.append({'game': game, 'source': 'the run report', 'when': when,
                            'text': f'mark #{mm.group(1)} at {mm.group(2)} (field {mm.group(3)}) {mm.group(4).strip()}' + (f' - {why[:160]}' if why else '')})
    return out


def from_replay(path):
    out = []
    try:
        d = json.load(open(path))
    except (OSError, ValueError):
        return out
    for key, runs in (d.get('recordings') or {}).items():
        r = (runs or [{}])[-1]
        v = (r.get('verdict') or '').upper()
        if v.startswith('EARLIER') or (v.startswith('FAILED') and r.get('why') != 'no replay output'):
            g, _, rec = key.partition('/')
            out.append({'game': g, 'source': 'the replay check', 'when': r.get('time', ''), 'text': f'{v.lower()} {rec}: {r.get("why", "")}'[:200]})
    return out


def from_bugs():
    out = []
    for p in sorted(glob.glob(os.path.join(ROOT, 'config', '*.bugs.json'))):
        g = os.path.basename(p)[:-len('.bugs.json')]
        try:
            d = json.load(open(p))
        except (OSError, ValueError):
            continue
        for b in d.get('bugs', []) if isinstance(d, dict) else d:
            if str(b.get('id', '')).startswith('tools-'):
                continue
            out.append({'game': g, 'source': 'postmortem', 'when': '', 'text': f'{b.get("id")}: {str(b.get("symptom", ""))[:160]}'})
    return out


def collect(ledger=None, reports=(), replay=None, store=None):
    store = store or STORE
    import gamelist
    games = sorted({x['cloud'] for x in gamelist.games()} | {x.get('pc') for x in gamelist.games() if x.get('pc')})
    new = (from_ledger(ledger, games) if ledger else []) + from_reports(reports) + (from_replay(replay) if replay else []) + from_bugs()
    d = load(store)
    have = {(b['game'], b['text']): b for b in d['breaks']}
    for b in new:
        b['features'] = features(b['text'])
        have[(b['game'], b['text'])] = b
    d['breaks'] = sorted(have.values(), key=lambda b: (b['game'], b['source'], b['text']))
    d['when'] = time.strftime('%Y-%m-%d %H:%M')
    json.dump(d, open(store, 'w'), indent=1)
    open(store, 'a').write('\n')
    return d


def by_feature(store=None):
    ""
    out = {}
    for b in load(store)['breaks']:
        if b['source'] == 'postmortem':
            continue
        for f in b.get('features', []):
            out.setdefault(f, []).append(b)
    return out


def propose(store=None, reg=None):
    ""
    reg = reg or os.path.join(ROOT, 'config', 'sparring_tests.json')
    d = json.load(open(reg))
    T = d.setdefault('tests', {})
    new = []
    for f, bs in sorted(by_feature(store).items()):
        e = T.get(f)
        if e and e.get('status') in ('written', 'passing', 'planned'):
            continue
        games = sorted({b['game'] for b in bs})
        first = bs[0]
        T[f] = {'test': f'SP-? {f}', 'status': 'proposed',
                'what': TEMPLATES.get(f, f'a program exercising {f} the way {games[0]} used it'),
                'right_answer': 'worked out on paper from the hardware documentation (tools/sparring/answers.py), Dolphin as a second opinion',
                'from_breaks': {'games': games, 'n': len(bs), 'first': f'{first["game"]} ({first["source"]}): {first["text"][:140]}'}}
        new.append(f)
    if new:
        json.dump(d, open(reg, 'w'), indent=1)
        open(reg, 'a').write('\n')
    return new


def main(a):
    if a[:1] == ['collect']:
        opt = lambda k: a[a.index(k) + 1] if k in a else None
        reps = []
        if '--reports' in a:
            i = a.index('--reports') + 1
            while i < len(a) and not a[i].startswith('--'):
                reps.append(a[i]); i += 1
        d = collect(opt('--ledger') or os.path.join(os.environ.get('SENTINEL_NOTES') or 'notes', 'release_ledger.jsonl'),
                    reps, opt('--replay'))
        bf = by_feature()
        print(f'sparringbreaks: {len(d["breaks"])} breaks kept; by feature (not counting postmortems): '
              + ', '.join(f'{f} {len(v)}' for f, v in sorted(bf.items(), key=lambda x: -len(x[1]))[:12]))
        return 0
    if a[:1] == ['propose']:
        n = propose()
        print(f'sparringbreaks: {len(n)} new proposed test(s): {", ".join(n) or "none"}')
        return 0
    if a[:1] == ['show']:
        for b in load()['breaks']:
            if len(a) < 2 or b['game'] == a[1]:
                print(f'  {b["game"]:18s} {b["source"]:16s} {",".join(b.get("features", [])) or "-":30s} {b["text"][:90]}')
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
