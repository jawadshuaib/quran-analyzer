"""Shared Arabic runs whose staged English differs.  python3 translation_parallels.py [--min 5] [--max-groups 200] [--whole]"""
import argparse, collections, os, re, sqlite3
import translation_audit as t
ap = argparse.ArgumentParser(); ap.add_argument('--min', type=int, default=5); ap.add_argument('--whole', action='store_true'); ap.add_argument('--upto')
a = ap.parse_args()
T = t.texts(sqlite3.connect(os.environ['QURAN_DB']))
MARK = re.compile('[\u06d6-\u06ed\u08d0-\u08ff\u0640\u0653\u0654\u0655]')
def words(ar): return [w for w in (MARK.sub('', x) for x in ar.split()) if re.search('[\u0621-\u064a\u0671]', w)]
W = {r: words(v[0]) for r, v in T.items()}
norm = lambda s: re.sub(r'[^a-z ]', '', re.sub(r'\[[^\]]*\]', '', s.lower().replace('ʿ', '').replace('ʾ', '')))
if a.whole:
    g = collections.defaultdict(list)
    for r, w in W.items(): g[' '.join(w)].append(r)
    for k, rs in g.items():
        v = collections.defaultdict(list)
        for r in rs: v[re.sub(r'[“”‘’"\'.,!?;:]', '', T[r][2]).strip().lower()].append(r)
        if len(v) > 1: print('==', '; '.join(f"{','.join(x)}: {T[x[0]][2]}" for x in v.values()))
else:
    # maximal runs of >= min words shared by two or more verses
    idx = collections.defaultdict(set)
    for r, w in W.items():
        for i in range(len(w) - a.min + 1): idx[tuple(w[i:i + a.min])].add((r, i))
    seen, out = set(), collections.OrderedDict()
    for key, occ in idx.items():
        if len({r for r, _ in occ}) < 2: continue
        occ = sorted(occ)
        # extend to the right while every occurrence agrees; skip if it can be extended to the left
        left = {W[r][i - 1] if i else None for r, i in occ}
        if len(left) == 1 and None not in left: continue
        n = a.min
        while True:
            nxt = {W[r][i + n] if i + n < len(W[r]) else None for r, i in occ}
            if len(nxt) == 1 and None not in nxt: n += 1
            else: break
        r, i = occ[0]; out[' '.join(W[r][i:i + n])] = [r for r, _ in occ]
    # keep a run only if the English of its verses shares less than expected
    k = 0
    for ar, rs in sorted(out.items(), key=lambda x: (-len(x[0].split()), x[0])):
        sets = [norm(T[r][2]).split() for r in dict.fromkeys(rs)]
        n = len(ar.split())
        def grams(s, m=3): return {tuple(s[i:i + m]) for i in range(len(s) - m + 1)}
        g = [grams(s) for s in sets]; common = set.intersection(*g)
        if len(common) >= n * 0.9: continue
        k += 1; print(f"== {n}w {ar}\n   " + '\n   '.join(f"{r} {T[r][2]}" for r in list(dict.fromkeys(rs))[:6]))
    print(k, 'groups')
