#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --check --from --hours --kind --misses --on --said env: -"""




































import os as _o_, sys as _s_
_s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
if __name__ == '__main__':
    import clierr as _ce_; _ce_.guard(__doc__)
import collections, glob, json, math, os, statistics, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEDGER = os.path.join(ROOT, 'config', 'operator_predictions.json')
EST = os.path.join(ROOT, 'config', 'operator_estimates.json')
EST_KINDS = ('research', 'reader', 'repair', 'feature', 'tool', 'release')
EST_STATES = ('open', 'done', 'parked')
EST_MIN = 3
KINDS = ('textures', 'soundtrack', 'movies', 'models', 'moves', 'sfx', 'layers')
STATES = ('found', 'partial', 'none')


def _json(p, default=None):
    try:
        return json.load(open(p, encoding='utf-8'))
    except (OSError, ValueError):
        return default


def results(root=None):
    ""
    out = {}
    for p in sorted(glob.glob(os.path.join(root or ROOT, 'games', '*', 'discovery.json'))):
        d = _json(p, {}) or {}
        g = os.path.basename(os.path.dirname(p))
        row = {}
        for k in KINDS:
            r = d.get(k)
            if isinstance(r, dict) and r.get('status') in STATES:
                row[k] = (r['status'], sorted((r.get('formats') or {}).keys()))
        if row:
            out[g] = row
    return out


def predict(res, game, kind):
    ""
    formats = res[game][kind][1]
    others = [(g, r[kind]) for g, r in res.items() if g != game and kind in r]
    votes = collections.Counter()
    known = []
    for f in formats:
        seen = [st for _g, (st, fm) in others if f in fm]
        if seen:
            known.append(f)
            votes.update(seen)
    if votes:
        top = votes.most_common()
        best = sorted(top, key=lambda x: (-x[1], STATES.index(x[0])))[0][0]
        return best, f'{", ".join(known)}: {dict(votes)} in other games'
    if formats:
        return 'none', f'{", ".join(formats)}: in no other game'
    same = collections.Counter(st for _g, (st, fm) in others if not fm)
    if same:
        return same.most_common(1)[0][0], f'no format seen; other such games: {dict(same)}'
    return 'none', 'nothing to go on'


def backtest(res=None):
    ""
    res = res if res is not None else results()
    out = {}
    for k in KINDS:
        rows = [(g, r[k][0]) for g, r in res.items() if k in r]
        if len(rows) < 2:
            continue
        common = collections.Counter(st for _g, st in rows).most_common(1)[0]
        hits, misses = 0, []
        for g, real in rows:
            p, why = predict(res, g, k)
            if p == real:
                hits += 1
            else:
                misses.append((g, p, real, why))
        out[k] = {'n': len(rows), 'hits': hits, 'base': common[1], 'common': common[0], 'misses': misses}
    return out


def worklist(res=None):
    ""
    res = res if res is not None else results()
    by = collections.defaultdict(set)
    for g, r in res.items():
        for k, (st, fm) in r.items():
            if st != 'found':
                for f in fm or ['(no format seen)']:
                    by[(k, f)].add(g)
    return [(k, f, sorted(gs)) for (k, f), gs in sorted(by.items(), key=lambda x: (-len(x[1]), x[0]))]


def score_lines(bt=None):
    bt = bt if bt is not None else backtest()
    if not bt:
        return ['discovery: no results to score (no games/<g>/discovery.json)']
    n = sum(v['n'] for v in bt.values()); h = sum(v['hits'] for v in bt.values()); b = sum(v['base'] for v in bt.values())
    lines = [f'discovery, one game hidden: {h} of {n} right ({100 * h // n}%); always guessing the commonest answer: '
             f'{b} of {n} ({100 * b // n}%)']
    for k in KINDS:
        if k in bt:
            v = bt[k]
            mark = 'better than guessing' if v['hits'] > v['base'] else ('no better than guessing' if v['hits'] == v['base'] else 'WORSE than guessing')
            lines.append(f'  {k}: {v["hits"]} of {v["n"]} (guessing "{v["common"]}": {v["base"]}) - {mark}')
    return lines



def ledger(path=None):
    j = _json(path or LEDGER, {}) or {}
    return j if isinstance(j.get('predictions'), list) else {'predictions': []}


def save_ledger(j, path=None):
    with open(path or LEDGER, 'w', encoding='utf-8') as f:
        f.write(json.dumps(j, indent=1, ensure_ascii=False) + '\n')


def ids(path=None):
    return {p.get('id') for p in ledger(path)['predictions']}


def add(predicts, on, check, source='', path=None):
    j = ledger(path)
    n = max([int(p['id'][1:]) for p in j['predictions'] if str(p.get('id', ''))[1:].isdigit()] + [0]) + 1
    p = {'id': f'P{n}', 'made': time.strftime('%Y-%m-%d'), 'predicts': predicts, 'on': on, 'check': check,
         'from': source, 'result': 'open', 'seen': ''}
    j['predictions'].append(p)
    save_ledger(j, path)
    return p


def settle(pid, result, seen, path=None):
    if result not in ('right', 'wrong'):
        raise ValueError('a prediction is settled as right or wrong')
    j = ledger(path)
    for p in j['predictions']:
        if p.get('id') == pid:
            p['result'], p['seen'], p['settled'] = result, seen, time.strftime('%Y-%m-%d')
            save_ledger(j, path)
            return p
    raise KeyError(f'no prediction {pid}')


def ledger_problems(path=None):
    ""
    out = []
    for p in ledger(path)['predictions']:
        for k in ('id', 'predicts', 'on', 'check'):
            if not str(p.get(k) or '').strip():
                out.append(f'prediction {p.get("id", "?")}: no "{k}" - it cannot be scored')
        if p.get('result') not in ('open', 'right', 'wrong'):
            out.append(f'prediction {p.get("id", "?")}: result is not open / right / wrong')
        if p.get('result') in ('right', 'wrong') and not str(p.get('seen') or '').strip():
            out.append(f'prediction {p.get("id", "?")}: settled without what was seen')
    return out


def ledger_line(path=None):
    ps = ledger(path)['predictions']
    c = collections.Counter(p.get('result') for p in ps)
    done = c['right'] + c['wrong']
    rate = f'{c["right"]} of {done} right' if done else 'none settled yet'
    return f'its own predictions: {len(ps)} made, {c["open"]} open, {rate}'



def estimates(path=None):
    j = _json(path or EST, {}) or {}
    return j if isinstance(j.get('estimates'), list) else {'estimates': []}


def save_estimates(j, path=None):
    with open(path or EST, 'w', encoding='utf-8') as f:
        f.write(json.dumps(j, indent=1, ensure_ascii=False) + '\n')


def est_hours(text):
    ""
    t = str(text).strip().replace('–', '-')
    try:
        lo, hi = (float(x) for x in (t.split('-', 1) if '-' in t else (t, t)))
    except ValueError:
        raise ValueError(f'hours are a number or low-high (not {text!r})') from None
    if not (0 < lo <= hi and math.isfinite(hi)):
        raise ValueError(f'hours are above 0, the low figure first (not {text!r})')
    return lo, hi


def est_add(what, kind, hours, said='', source='', path=None):
    if kind not in EST_KINDS:
        raise ValueError(f'the kind of work is one of {", ".join(EST_KINDS)} (not {kind!r})')
    if not str(what).strip():
        raise ValueError('an estimate says what the work is')
    lo, hi = est_hours(hours)
    j = estimates(path)
    n = max([int(e['id'][1:]) for e in j['estimates'] if str(e.get('id', ''))[1:].isdigit()] + [0]) + 1
    e = {'id': f'E{n}', 'made': time.strftime('%Y-%m-%d'), 'what': what, 'kind': kind, 'low_h': lo, 'high_h': hi, 'said': said,
         'from': source, 'result': 'open', 'took_h': None, 'why': ''}
    j['estimates'].append(e)
    save_estimates(j, path)
    return e


def _est_close(eid, result, took, why, path):
    if not str(why).strip():
        raise ValueError('say why: the reason is what the next estimate learns from')
    j = estimates(path)
    for e in j['estimates']:
        if e.get('id') == eid:
            e['result'], e['took_h'], e['why'], e['settled'] = result, took, why, time.strftime('%Y-%m-%d')
            save_estimates(j, path)
            return e
    raise KeyError(f'no estimate {eid}')


def est_done(eid, took_h, why, path=None):
    took = est_hours(took_h)[0]
    return _est_close(eid, 'done', took, why, path)


def est_park(eid, why, path=None):
    return _est_close(eid, 'parked', None, why, path)


def est_ratio(e):
    ""
    try:
        return e['took_h'] / ((e['low_h'] + e['high_h']) / 2) if e.get('result') == 'done' else None
    except (KeyError, TypeError, ZeroDivisionError):
        return None


def est_factor(kind='', path=None, skip=None):
    ""

    done = [e for e in estimates(path)['estimates'] if est_ratio(e) is not None and e.get('id') != skip]
    own = [e for e in done if e.get('kind') == kind]
    use, which = (own, 'kind') if len(own) >= EST_MIN else (done, 'all')
    if len(use) < EST_MIN:
        return None, len(use), which
    return statistics.median(est_ratio(e) for e in use), len(use), which


def est_eta(kind, hours, path=None):
    lo, hi = est_hours(hours)
    f, n, which = est_factor(kind, path)
    return {'said': (lo, hi), 'factor': f, 'n': n, 'from': which, 'corrected': None if f is None else (lo * f, hi * f)}


def est_backtest(path=None):
    ""

    rows = []
    for e in estimates(path)['estimates']:
        r = est_ratio(e)
        if r is None:
            continue
        f, _n, _w = est_factor(e.get('kind', ''), path, skip=e.get('id'))
        if f is None:
            continue
        said = (e['low_h'] + e['high_h']) / 2
        rows.append((e['id'], said, said * f, e['took_h']))
    closer = sum(1 for _i, said, cor, took in rows if abs(math.log(cor / took)) < abs(math.log(said / took)))
    return {'n': len(rows), 'closer': closer, 'rows': rows}


def est_problems(path=None):
    ""
    out = []
    for e in estimates(path)['estimates']:
        i = e.get('id', '?')
        if not str(e.get('what') or '').strip() or e.get('kind') not in EST_KINDS:
            out.append(f'estimate {i}: no "what" or an unknown kind of work - it cannot be scored')
        if not (isinstance(e.get('low_h'), (int, float)) and isinstance(e.get('high_h'), (int, float)) and 0 < e['low_h'] <= e['high_h']):
            out.append(f'estimate {i}: its hours are not a figure above 0 (low first)')
        if e.get('result') not in EST_STATES:
            out.append(f'estimate {i}: result is not open / done / parked')
        if e.get('result') == 'done' and not (isinstance(e.get('took_h'), (int, float)) and e['took_h'] > 0):
            out.append(f'estimate {i}: finished without the hours it took')
        if e.get('result') in ('done', 'parked') and not str(e.get('why') or '').strip():
            out.append(f'estimate {i}: closed without the reason')
    return out


def _x(r):
    return f'{r:.2f}'.rstrip('0').rstrip('.') + 'x'


def est_verdict(closer, n):
    ""
    return 'better than the figure said' if closer * 2 > n else 'no better than the figure said'


def est_line(path=None):
    es = estimates(path)['estimates']
    c = collections.Counter(e.get('result') for e in es)
    rs = sorted(r for r in (est_ratio(e) for e in es) if r is not None)
    if not rs:
        return f'its own time estimates: {len(es)} made, {c["open"]} open, none finished yet'
    bt = est_backtest(path)
    judged = f'; corrected by the others, {bt["closer"]} of {bt["n"]} came closer than the figure said - {est_verdict(bt["closer"], bt["n"])}' if bt['n'] else ''
    return (f'its own time estimates: {len(es)} made, {c["open"]} open, {c["parked"]} parked, {len(rs)} finished: the work took '
            f'{_x(rs[0])} to {_x(rs[-1])} of what was said (middle {_x(statistics.median(rs))}){judged}')


def report():
    return score_lines() + [ledger_line(), est_line()]


def delivery_section():
    ""
    try:
        lines = report()
        log = _json(os.path.join(ROOT, 'build', 'oplearn', 'log.json'), []) or []
        if log:
            lines.append(f'newest run ({log[-1].get("when", "?")}): {str(log[-1].get("line", "")).split(" | ")[0]}')
    except Exception as ex:
        lines = [f'the scoreboard could not be read ({type(ex).__name__}: {ex})']
    return '\n## What the Operator learned (tools/opscore.py report)\n' + '\n'.join(f'- {x.strip()}' for x in lines) + '\n'


def main(a):
    cmd = a[0] if a else ''
    if cmd == 'discovery':
        bt = backtest()
        print('\n'.join(score_lines(bt)))
        if '--misses' in a:
            for k in KINDS:
                for g, p, real, why in (bt.get(k) or {}).get('misses', []):
                    print(f'  wrong: {g} {k}: predicted {p}, really {real} ({why})')
        return 0
    if cmd == 'worklist':
        for k, f, gs in worklist():
            print(f'{k}: {f}: {len(gs)} game(s) - {", ".join(gs)}')
        return 0
    if cmd == 'ledger':
        want = a[1] if len(a) > 1 else ''
        for p in ledger()['predictions']:
            if not want or p.get('result') == want:
                print(f'{p["id"]} [{p.get("result")}] {p.get("predicts")} | on: {p.get("on")} | check: {p.get("check")}'
                      + (f' | seen: {p["seen"]}' if p.get('seen') else ''))
        print(ledger_line())
        return 0
    if cmd == 'add' and len(a) > 1:
        def opt(name):
            return a[a.index(name) + 1] if name in a and a.index(name) + 1 < len(a) else ''
        if not opt('--on') or not opt('--check'):
            print('opscore: add "<what it predicts>" --on <game> --check "<how it is checked>"'); return 2
        p = add(a[1], opt('--on'), opt('--check'), opt('--from'))
        print(f'{p["id"]} added'); return 0
    if cmd == 'settle' and len(a) > 3:
        try:
            p = settle(a[1], a[2], a[3])
        except (KeyError, ValueError) as ex:
            print(f'opscore: {ex}'); return 2
        print(f'{p["id"]} is {p["result"]}'); return 0
    if cmd in ('estimate', 'done', 'park', 'eta', 'estimates'):
        def opt(name):
            return a[a.index(name) + 1] if name in a and a.index(name) + 1 < len(a) else ''
        h1 = lambda x: f'{x:.1f}'.rstrip('0').rstrip('.') if x >= 0.95 else f'{x:.2f}'.rstrip('0').rstrip('.')
        hrs = lambda lo, hi: f'{h1(lo)} h' if lo == hi else f'{h1(lo)}-{h1(hi)} h'
        try:
            if cmd == 'estimate' and len(a) > 1 and opt('--kind') and opt('--hours'):
                e = est_add(a[1], opt('--kind'), opt('--hours'), opt('--said'), opt('--from'))
                t = est_eta(e['kind'], opt('--hours'))
                print(f'{e["id"]} added: {hrs(e["low_h"], e["high_h"])} said'
                      + (f'; what finished work says ({t["n"]} finished, middle {_x(t["factor"])}): {hrs(*t["corrected"])}' if t['corrected'] else ''))
                return 0
            if cmd == 'done' and len(a) > 3:
                e = est_done(a[1], a[2], a[3])
                print(f'{e["id"]} took {e["took_h"]:g} h: {_x(est_ratio(e))} of what was said'); return 0
            if cmd == 'park' and len(a) > 2:
                print(f'{est_park(a[1], a[2])["id"]} is parked'); return 0
            if cmd == 'eta' and len(a) > 2:
                t = est_eta(a[1], a[2])
                if not t['corrected']:
                    print(f'said {hrs(*t["said"])}; only {t["n"]} finished estimate(s) on file - no correction yet'); return 0
                print(f'said {hrs(*t["said"])}; finished work ({t["n"]} estimate(s), {"this kind" if t["from"] == "kind" else "all kinds"}) took a middle '
                      f'{_x(t["factor"])} of what was said: {hrs(*t["corrected"])}'); return 0
            if cmd == 'estimates':
                want = a[1] if len(a) > 1 else ''
                for e in estimates()['estimates']:
                    if not want or e.get('result') == want:
                        r = est_ratio(e)
                        print(f'{e["id"]} [{e.get("result")}] {e.get("kind")}: {e.get("what")} | said {hrs(e["low_h"], e["high_h"])}'
                              + (f' ("{e["said"]}")' if e.get('said') else '') + (f' | took {e["took_h"]:g} h = {_x(r)}' if r is not None else '')
                              + (f' | why: {e["why"]}' if e.get('why') else ''))
                print(est_line()); return 0
        except (KeyError, ValueError) as ex:
            print(f'opscore: {ex.args[0] if ex.args else ex}'); return 2
        print(__doc__.split('usage:')[1].join(['usage:', ''])); return 2
    if cmd == 'report':
        print('\n'.join(report())); return 0
    print(__doc__.split('usage:')[1].join(['usage:', ''])); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
