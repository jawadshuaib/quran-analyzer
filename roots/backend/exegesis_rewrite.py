"""Rewrite the exegesis notes in the plain style of docs/exegesis-style.md (owner, 2026-12-25). Staging only.

    python3 exegesis_rewrite.py next [--limit 15] [--from 2:1]   # print the next notes with everything needed to check them
    python3 exegesis_rewrite.py save FILE [--go]                 # check (and store) a file of rewritten notes
    python3 exegesis_rewrite.py stats
    python3 exegesis_rewrite.py show 2:1 ...

FILE holds "## <id>" followed by the note; lines starting with "%%" are a log (corrected or dropped claims, or
"%% ok: word" to allow a word from the list below). Rewrites go to the table exegesis_rewrites, never to verse_exegesis.

Verses without a note (177 of them; owner, 2026-12-25: add one where there is something of value, else skip) are printed in
their place as NEW. In FILE they are "## new 2:12", followed by a note, or by "%% skip: reason" alone. They are stored with
exeg_id = -(1000*chapter+verse), old_markdown '' and, when skipped, new_markdown ''.
"""
import argparse, collections, contextlib, io, os, re, sqlite3, sys

DB = os.environ["QURAN_DB"]
TAG = "batch1"
SCHEMA = """CREATE TABLE IF NOT EXISTS exegesis_rewrites (
    exeg_id INTEGER PRIMARY KEY, chapter INTEGER NOT NULL, verse INTEGER NOT NULL, old_markdown TEXT NOT NULL,
    new_markdown TEXT NOT NULL, log TEXT, model TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT)"""
REF = re.compile(r"(?<![\d:])(\d{1,3}):(\d{1,3})(?:\s?[-–]\s?(\d{1,3}))?(?!\d|:\d)")
DRAMA = (r"verdict|startl\w+|quiet\w*|sharp\w*|lands on|landed|bites?|hinge\w*|jolt\w*|sting\w*|stun\w*|devastat\w+|shatter\w*|"
         r"collaps\w+|refuses to|pivot\w*|machinery|architecture|engine|audit|ledger|load-bearing|breathtaking|exquisite|"
         r"uncanny|arresting|relentless\w*|unflinching|razor|blade|whisper\w*|does the work|carries the weight|the weight of|"
         r"in one breath|same breath|the seam|smuggl\w+|unmask\w*|indict\w*|braced?|welded|bolted|cash value|currency")
DRAMA = re.compile(rf"(?<![\w*])(?:{DRAMA})(?!\w)", re.I)
HOUSE = [(re.compile(p, f), m) for p, f, m in [
    (r"—", 0, "em dash"), (r"\b(?:grammar|departure|translation|these|the|our) notes?\b", re.I, "mentions the notes"),
    (r"\b(?:Allah|Hereafter|Muslims?|Islam\w*|hadith|sharia|disbeli\w+|unbeli\w+|believers?|believed?|pray(?:ers?|ed|ing|s)?)\b", re.I, "house wording"),
    (r"(?:^|[.!?]\s+|\n)(?:Notice|Watch|Take the|Listen|Hear|Set (?:the|this|that|side)|Sit with|Read the|Weigh)\b", 0, "command to the reader")]]


def connect():
    c = sqlite3.connect(DB, timeout=60)
    c.execute(SCHEMA)
    return c


def spelling(t: str) -> str:
    """surah / ayah / Qur’an everywhere; words inside *italics* that are Arabic (sūratun, āyāt) are left alone."""
    t = re.sub(r"\bQur[’'ʾʼ`]?[aā]n(ic|s)?\b", lambda m: "Qur’an" + (m[1] or ""), t)
    t = re.sub(r"\b([Ss])(?:ūra|ūrah|ura)(s?)(?![\w’'ʾ-])", lambda m: m[1] + "urah" + m[2], t)
    t = re.sub(r"(?<![\w*’'ʾʿ-])([ĀāAa])ya(?:h)?(s?)(?![\w*’'ʾ-])", lambda m: ("A" if m[1] in "ĀA" else "a") + "yah" + m[2], t)
    return t


def curly(t: str) -> str:
    t = re.sub(r"(^|[\s(\[“—–/])(\*?)\"(?=\S)", r"\1\2“", t, flags=re.M).replace('"', "”")
    t = re.sub(r"(^|[\s(\[“])'(?=\S)", r"\1‘", t, flags=re.M)
    return re.sub(r"'", "’", t)


def plain(t):
    t = t.replace("ٰ", "")
    return re.sub("[\u064b-\u065f\u06d6-\u06ed\u0640]", "", t.replace("ٱ", "ا"))


def verses(c):
    return {(a, b): (ar, en) for a, b, ar, en in c.execute(
        "SELECT v.chapter, v.verse, v.text_uthmani, COALESCE(r.final_text, a.revised_text, a.translation_text) FROM verses v "
        "JOIN ai_translations a ON a.chapter=v.chapter AND a.verse=v.verse AND a.config_id=10 LEFT JOIN translation_revisions r "
        "ON r.chapter=v.chapter AND r.verse=v.verse AND r.run_tag=? AND r.status IN ('approved','edited')", (TAG,))}


def notes(c):
    return c.execute(
        "SELECT e.id, e.chapter, e.verse, COALESCE(NULLIF(r.new_markdown,''), e.exegesis_markdown), w.new_markdown "
        "FROM verse_exegesis e LEFT JOIN exegesis_revisions r ON r.exeg_id=e.id AND r.run_tag=? AND r.status IN ('approved','edited') "
        "LEFT JOIN exegesis_rewrites w ON w.exeg_id=e.id UNION ALL "
        "SELECT -(1000*v.chapter+v.verse), v.chapter, v.verse, '', w.new_markdown FROM verses v "
        "LEFT JOIN exegesis_rewrites w ON w.exeg_id=-(1000*v.chapter+v.verse) "
        "WHERE NOT EXISTS (SELECT 1 FROM verse_exegesis e WHERE e.chapter=v.chapter AND e.verse=v.verse) ORDER BY 2, 3", (TAG,)).fetchall()


def refs(t, own=None):
    out = []
    for m in REF.finditer(t):
        s, x, y = int(m[1]), int(m[2]), int(m[3] or m[2])
        for z in range(x, min(y, x + 12) + 1):
            if (s, z) not in out and (s, z) != own:
                out.append((s, z))
    return out


STOP = set("the a an and or of to in for on is are was were be he him his it that this those who they them their you your we our i my not no with from by as at but so then if what which will has have had do does did".split())


def relevant(en, note, own=False):
    if own or len(en.split()) <= 45:
        return en
    w = {x for x in re.findall(r"[a-zāīūḥṣṭ]+", note.lower()) if x not in STOP}
    s = re.split(r"(?<=[.?!”])\s+", en)
    score = [len({x for x in re.findall(r"[a-zāīūḥṣṭ]+", z.lower()) if x not in STOP} & w) / (1 + len(z.split()) ** .5) for z in s]
    top = sorted(sorted(range(len(s)), key=lambda i: -score[i])[:2])
    return " … ".join(s[i] for i in top)


_M = {}


def morph(c):
    """the whole morphology table once: verse -> words, (lemma, root) -> verses, root -> verses"""
    if not _M:
        W, L, R = collections.defaultdict(dict), collections.defaultdict(set), collections.defaultdict(set)
        for a, b, p, lem, root, form in c.execute("SELECT chapter, verse, word_pos, lemma_buckwalter, root_buckwalter, form_arabic FROM morphology WHERE root_buckwalter<>'' ORDER BY rowid"):
            w = W[a, b].setdefault(p, [lem, root, ""]); w[2] += form or ""
            L[lem, root].add((a, b)); R[root].add((a, b))
        _M.update(W=W, L=L, R=R)
    return _M["W"], _M["L"], _M["R"]


def words(c, k):
    """content words of the verse with how often the lemma and the root occur; short lists are written out"""
    out = []; W, L, R = morph(c); f = lambda s: " ".join(f"{a}:{b}" for a, b in sorted(s))
    for _, (lem, root, form) in sorted(W[k].items()):
        l, r = L[lem, root], R[root]
        if len(l) <= 4 or len(r) <= 6:
            out.append(f"{plain(form)}[{lem}]={f(l)}" + (f" root {root}={f(r) if len(r) <= 7 else len(r)}" if len(r) != len(l) else ""))
    return " | ".join(dict.fromkeys(out))


GENERAL = re.compile(r"\b(?:a person|whoever|someone|everyone|anyone|nobody|(?<!no )one (?:can|could|may|should|might)|(?:many|most|other)? ?people (?:often|everywhere|tend|usually|like))\b", re.I)


def moral(t):
    p = re.split(r"\n\s*\n", t.strip())[-1]
    return not re.search(r"“|\d+:\d+|\*", p) and bool(GENERAL.search(p))


def ok_words(log):
    return [w.strip() for x in log if x.startswith("ok:") for w in x[3:].split("|")]


def drifted(t):
    """new notes written in the preaching voice of the middle batches (see check)"""
    bare = re.sub(r"“[^”]*”", "", t); us = r"\b(?:we|our|us|ourselves)\b"
    return len(re.findall(us, bare, re.I)) > 2 or bool(re.search(us, re.split(r"(?<=[.?!])\s+", bare.strip())[-1], re.I))


def show(c, V, r, ar=False):
    i, a, b, old, new = r
    print(f"\n#### {i}  {a}:{b}  ({len(old.split())}w)" if i > 0 else f"\n#### new {a}:{b}  (NEW, no note yet)")
    print("AR", re.sub("[\u06d6-\u06ed]", "", V[a, b][0]))
    print("EN", V[a, b][1])
    for d, n in ((-1, "PREV"), (1, "NEXT")):
        if (a, b + d) in V and f"{a}:{b+d}" not in old:
            print(n, V[a, b + d][1][:170 if i > 0 else 400])
    if i < 0:
        for (x,) in c.execute("SELECT reason FROM exegesis_skipped WHERE chapter=? AND verse=?", (a, b)): print("SKIPPED BEFORE:", x)
    for (x,) in c.execute("SELECT log FROM exegesis_rewrites WHERE exeg_id=? AND log IS NOT NULL", (i,)): print("LOG", x)
    if i < 0 and new: print("DRIFTED", new)
    if old: print("OLD", old.replace("\n\n", "\n"))
    for k in refs(old, (a, b)):
        if k in V:
            p = plain(V[k][0]); long = len(p.split()) > 24
            print(f"  {k[0]}:{k[1]}", ("" if long or not ar else p + " = ") + relevant(V[k][1], old))
        else:
            print("  ?? no such verse", k)
    w = words(c, (a, b))
    if w:
        print("RARE", w)


def nxt(args):
    c = connect(); V = verses(c)
    todo = [r for r in notes(c) if (r[4] and (drifted(r[4]) or moral(r[4])) if args.redo else r[4] is None)]
    if args.start:
        s = tuple(map(int, args.start.split(":"))); todo = [r for r in todo if (r[1], r[2]) >= s]
    part, size, buf = 1, 0, []
    for r in todo[args.skip:args.skip + args.limit]:
        if not args.split:
            show(c, V, r); continue
        with contextlib.redirect_stdout(io.StringIO()) as s:
            show(c, V, r)
        x = s.getvalue(); n = len(x.encode())
        if buf and size + n > 38000:
            open(f"{args.split}{part}.txt", "w").write("".join(buf)); part, size, buf = part + 1, 0, []
        buf.append(x); size += n
    if buf:
        open(f"{args.split}{part}.txt", "w").write("".join(buf)); print("files:", part)
    print("\nleft", len(todo))


def parse(path):
    out, cur = [], None
    for line in open(path, encoding="utf-8"):
        m = re.match(r"## (?:(\d+)|new (\d+):(\d+))\s*$", line)
        if m:
            cur = [int(m[1]) if m[1] else -(1000 * int(m[2]) + int(m[3])), [], []]; out.append(cur)
        elif line.startswith("## "):
            sys.exit("bad heading: " + line)
        elif line.startswith("%%"):
            cur[2].append(line[2:].strip())
        elif cur:
            cur[1].append(line)
    return [(i, re.sub(r"\n{3,}", "\n\n", "".join(t).strip()), l) for i, t, l in out]


def norm(q):
    return re.sub(r"\s+", " ", re.sub(r"\([^)]*\)|[*\[\]“”‘]|’(?!\w)", "", spelling(q))).strip(" .,;:?!…‘’“”").lower()


def check(i, own, old, new, log, V):
    fail, warn = [], []
    ok = " ".join(x[3:] for x in log if x.startswith("ok:")).lower()
    outside = re.sub(r"“[^”]*”", "“”", new)
    for m in DRAMA.finditer(outside):
        if m[0].lower() not in ok: fail.append(f"drama: {m[0]}")
    for rx, msg in HOUSE:
        for m in rx.finditer(outside):
            if m[0].strip().lower() not in ok: fail.append(f"{msg}: {m[0].strip()}")
    if new.count("“") != new.count("”"): fail.append("quotation marks")
    if len(re.findall(r"(?<!\*)\*(?!\*)", new)) % 2 or "**" in new: fail.append("asterisks")
    if not re.search(r"[.?!”)]$", new): fail.append("end")
    rs = refs(new, own)
    for k in rs:
        if k not in V: fail.append(f"no verse {k}")
    text = " ¦ ".join(norm(V[k][1]) for k in [own] + rs if k in V)
    near = " ¦ ".join(norm(V[own[0], own[1] + d][1]) for d in (-2, -1, 1, 2) if (own[0], own[1] + d) in V)
    odd = [q for q in re.findall(r"“([^”]*)”", new) if norm(q) and not all(norm(p) in text for p in q.split("…"))]
    if odd: warn.append("quotes not in a cited verse: " + " | ".join(q + (" (neighbour)" if norm(q) in near else "") for q in odd))
    lost = [f"{a}:{b}" for a, b in refs(old, own) if (a, b) not in rs]
    if lost: warn.append("refs dropped: " + " ".join(lost))
    it = lambda t: {re.sub(r"[ʾʿ’'‘-]", "", w).lower() for s in re.findall(r"\*([^*]+)\*", t) for w in s.split()}
    newit = [w for w in it(new) - it(old) - {"ṣalāh", "dīn", "zakāh"} if re.search(r"[āīūḥṣḍṭẓ]", w)]
    if newit: warn.append("new Arabic: " + " ".join(newit))
    n, o = len(new.split()), len(old.split())
    # The approved samples have about 170 words, explain the Arabic, and never preach. Later batches drifted.
    bare = re.sub(r"“[^”]*”", "", new); we = len(re.findall(r"\b(?:we|our|us|ourselves)\b", bare, re.I))
    if we > 2: fail.append(f"preaching voice: we/our/us {we} times")
    if re.search(r"\b(?:we|our|us|ourselves)\b", re.split(r"(?<=[.?!])\s+", bare.strip())[-1], re.I): fail.append("ends with a lesson for 'us'")
    # A last paragraph with no quotation, reference or Arabic that talks about "a person" is a general lesson, not exegesis.
    if moral(new) and "ending" not in ok_words(log): fail.append("ends with a general lesson: " + new.strip().split("\n\n")[-1][:90])
    g = len(GENERAL.findall(bare))
    if g > 3: warn.append(f"general remarks: {g}")
    nw = len(bare.split())
    if nw > 245: warn.append(f"WORDY: {nw} words")
    if n > 240: warn.append(f"long: {n} words")
    if not re.search(r"\*[^*]+\*", new): warn.append("no Arabic word explained")
    if o and (n < .4 * o or n > 1.1 * o): warn.append(f"length {o} -> {n}")
    long = [s for s in re.split(r"(?<=[.?!”)])(?<![^.?!]”)(?<![^.?!]\))\s+", re.sub(r"“[^”]*?([.?!]?)”", r"“\1”", new)) if len(s.split()) > 38]
    if long: warn.append("long sentence: " + " / ".join(s[:70] for s in long))
    return fail, warn


def save(args):
    c = connect(); V = verses(c); N = {r[0]: r for r in notes(c)}
    good = bad = 0; tot = [0, 0]
    for i, t, log in parse(args.file):
        _, a, b, old, _n = N[i]; new = spelling(curly(t))
        skip = i < 0 and not new and any(x.startswith("skip:") for x in log)
        fail, warn = ([], []) if skip else check(i, (a, b), old, new, log, V)
        tot[0] += len(old.split()); tot[1] += len(new.split())
        for x in fail: print(f"FAIL {i} {a}:{b} {x}")
        for x in warn: print(f"  .. {i} {a}:{b} {x}")
        if fail: bad += 1; continue
        good += 1
        if args.go:
            c.execute("INSERT INTO exegesis_rewrites(exeg_id,chapter,verse,old_markdown,new_markdown,log,model) VALUES(?,?,?,?,?,?,'claude-opus-5-6') "
                      "ON CONFLICT(exeg_id) DO UPDATE SET new_markdown=excluded.new_markdown, log=excluded.log, updated_at=CURRENT_TIMESTAMP",
                      (i, a, b, old, new, "\n".join(x for x in log if not x.startswith("ok:")) or None))
    c.commit()
    print(f"{'saved' if args.go else 'fine'} {good}, failed {bad}, words {tot[0]} -> {tot[1]}")


def tail(args):
    """change only parts of saved notes: '## id', then lines '- text' (drop this sentence), '= old => new', or a new last paragraph; DEL drops it"""
    c = connect(); V = verses(c); N = {r[0]: r for r in notes(c)}; good = bad = 0
    for i, t, log in parse(args.file):
        _, a, b, old, cur = N[i]; ps = re.split(r"\n\s*\n", cur.strip()); err = []
        for line in filter(None, (x.strip() for x in t.split("\n"))):
            if line == "DEL": ps.pop()
            elif line[:2] in ("- ", "= "):
                x, y = (curly(line[2:]), "") if line[0] == "-" else map(curly, line[2:].split(" => "))
                hit = [k for k, q in enumerate(ps) if q.count(x) == 1]
                if len(hit) != 1: err.append(f"not found once: {x[:60]}"); continue
                q = ps[hit[0]].replace(x, y); ps[hit[0]] = re.sub(r"  +", " ", q).strip()
            else: ps[-1] = curly(line)
        new = spelling("\n\n".join(q for q in ps if q))
        lg = [x for (y,) in c.execute("SELECT log FROM exegesis_rewrites WHERE exeg_id=?", (i,)) if y for x in y.split("\n")]
        fail, warn = check(i, (a, b), old, new, lg + log, V)
        had = check(i, (a, b), old, cur, lg + log, V)[0]; fail = [x for x in fail if x not in had or "lesson" in x]
        for x in err + fail: print(f"FAIL {i} {a}:{b} {x}")
        for x in warn:
            if x.startswith(("quotes", "general")): print(f"  .. {i} {a}:{b} {x}")
        if err or fail: bad += 1; continue
        good += 1
        if args.go: c.execute("UPDATE exegesis_rewrites SET new_markdown=?, updated_at=CURRENT_TIMESTAMP WHERE exeg_id=?", (new, i))
    c.commit(); print(f"{'saved' if args.go else 'fine'} {good}, failed {bad}")


def stats(args):
    c = connect(); n = notes(c); m = [r for r in n if r[0] < 0]; n = [r for r in n if r[0] > 0]; d = [r for r in n if r[4]]
    print(f"verses without a note: {len(m)}; added {sum(bool(r[4]) for r in m)}, skipped {sum(r[4] == '' for r in m)}")
    print(f"{len(d)} of {len(n)} rewritten; last {d[-1][1]}:{d[-1][2]}" if d else f"0 of {len(n)}")
    print("words", sum(len(r[3].split()) for r in d), "->", sum(len(r[4].split()) for r in d))
    L = [x for (x,) in c.execute("SELECT log FROM exegesis_rewrites WHERE log IS NOT NULL")]
    print("logged", collections.Counter(z.split(":")[0] for x in L for z in x.split("\n")).most_common(8))


def shown(args):
    c = connect()
    for r in notes(c):
        if f"{r[1]}:{r[2]}" in args.refs: print(f"## {r[0]} {r[1]}:{r[2]}\n{r[4] or '(not rewritten)'}\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(); s = p.add_subparsers(required=True)
    q = s.add_parser("next"); q.add_argument("--limit", type=int, default=11); q.add_argument("--skip", type=int, default=0); q.add_argument("--from", dest="start"); q.add_argument("--split"); q.add_argument("--redo", action="store_true"); q.set_defaults(f=nxt)
    q = s.add_parser("save"); q.add_argument("file"); q.add_argument("--go", action="store_true"); q.set_defaults(f=save)
    q = s.add_parser("tail"); q.add_argument("file"); q.add_argument("--go", action="store_true"); q.set_defaults(f=tail)
    q = s.add_parser("stats"); q.set_defaults(f=stats)
    q = s.add_parser("show"); q.add_argument("refs", nargs="+"); q.set_defaults(f=shown)
    a = p.parse_args(); a.f(a)
