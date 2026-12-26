"""Quotes in reviewed translation notes and exegesis swaps that follow a verse wording changed by the audit.
Old wording: the table in SYNC_OLD (default translation_revisions_before_inna2_20261224); new: translation_revisions.  python3 translation_note_sync.py notes|exegesis [--apply]"""
import collections, difflib, json, os, re, sqlite3, sys
import translation_notes as tn
c = sqlite3.connect(os.environ['QURAN_DB'], timeout=60)
OLD = {(a, b): t for a, b, t in c.execute("select chapter,verse,final_text from " + os.environ.get('SYNC_OLD', 'translation_revisions_before_inna2_20261224') + " where run_tag='batch1'")}
NEW = {(a, b): t for a, b, t in c.execute("select chapter,verse,final_text from translation_revisions where run_tag='batch1'")}
CH = {k for k in NEW if k in OLD and OLD[k] != NEW[k]}
def moved(q, k):
    """The new wording of quote q of verse k, or None when it cannot be told"""
    o, n = OLD[k], NEW[k]
    core = q.strip(' .,;:!?')
    i = o.lower().find(core.lower())
    if i < 0 or '…' in q: return None
    sm = difflib.SequenceMatcher(None, re.findall(r'\S+|\s+', o), re.findall(r'\S+|\s+', n), autojunk=False)
    ot, nt = re.findall(r'\S+|\s+', o), re.findall(r'\S+|\s+', n)
    pos, a, b = 0, None, None
    for x, w in enumerate(ot):
        if a is None and pos + len(w) > i: a = x
        if pos < i + len(core): b = x + 1
        pos += len(w)
    na = nb = None
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if na is None and i1 <= a < i2: na = j1 + (a - i1 if tag == 'equal' else 0)
        if i1 < b <= i2: nb = j2 - (i2 - b if tag == 'equal' else 0)
    if na is None or nb is None: return None
    return ''.join(nt[na:nb]).strip()
if __name__ == '__main__':
    st = collections.Counter(); ex = []
    if sys.argv[1] == 'notes':
        rows = c.execute("select id,chapter,verse,final_para from translation_note_revisions where run_tag='batch1' and status in('approved','edited') and coalesce(final_para,'')<>''").fetchall()
        for id_, a, b, p in rows:
            for q in tn.quotes_in(p):
                ks = [(a, b)] + [tuple(map(int, r.split(':'))) for r in tn.REF.findall(p)]
                for k in ks:
                    if k in CH and tn.quoted_in(q, OLD[k]) and not tn.quoted_in(q, NEW[k]):
                        m = moved(q, k); st['own' if k == (a, b) else 'other'] += 1; ex.append((id_, f'{a}:{b}', f'{k[0]}:{k[1]}', q, m)); break
    print(len(CH), 'verses changed;', dict(st))
    for e in ex[::max(1, len(ex) // 25)]: print(e)
