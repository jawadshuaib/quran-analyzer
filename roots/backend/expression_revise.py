"""Bring the /expressions entries into line with the staged translation.

`draft` carries every quotation of an old verse wording over to the matching words of the new verse (word alignment of
old and new text) and replaces the plain terms; a reviewer then reads each entry whole and corrects it. Nothing is
written to the live table `expressions`; translation_preview.py and the release apply the approved rows.

    python3 expression_revise.py draft
    python3 expression_revise.py show --limit 12
    python3 expression_revise.py verdict --file verdicts.json      [{"slug": .., "edit": {"text now": "better text"}}]
    python3 expression_revise.py lookup 2:62 5:69
"""
import argparse
import collections
import difflib
import json
import os
import re
import sqlite3

import exegesis_revise as er
import translation_notes as tn
import translation_revise as tr

TAG = "batch1"
SHOWN = os.path.join(tr.HERE, "eval", "translation_runs", "expressions-shown.json")
FIELDS = ["title", "gloss", "summary", "explanation", "variation"]
HEAD = re.compile(r"^@(\w+)(?: (\S+))?$")
# plain terms that mean the same thing wherever these entries use them; the rest is the reviewer's
PLAIN = [(r"\bAllah\b", "God"), (r"\bthe Day of Resurrection\b", "the Day of Standing"), (r"\bLord of (?:all )?the worlds\b", "Lord of all realms"),
         (r"\bthe Merciful\b", "the Ever-Merciful"), (r"\b[Tt]he Hereafter\b", "the later life"), (r"\bmankind\b", "people")]


def ensure(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS expression_revisions (
        slug TEXT NOT NULL, run_tag TEXT NOT NULL, old_doc TEXT NOT NULL, auto_doc TEXT NOT NULL, new_doc TEXT,
        status TEXT DEFAULT 'pending', review_note TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP, reviewed_at TEXT,
        PRIMARY KEY (slug, run_tag))""")


def curl(t: str) -> str:
    """'quoted' and "quoted" -> “quoted”; apostrophes stay."""
    t = re.sub(r'"([^"\n]{1,600}?)"', r"“\1”", t)
    t = re.sub(r"(?<![\wʿʾāīū’])['‘]((?:[^'‘’\n“”]|['’](?=\w)|“[^”\n]*”){1,600}?)['’](?!\w)", r"“\1”", t)
    return re.sub(r"(?<=\w)'(?=\w)", "’", t)


def to_doc(r) -> str:
    out = []
    for f in FIELDS:
        if r[f]:
            out += [f"@{f}", curl(r[f]).strip()]
    for o in json.loads(r["occurrences_json"] or "[]"):
        out += [f"@at {o['ref']}", curl(o["role"]).strip()]
    for q in json.loads(r["for_researchers_json"] or "[]"):
        out += ["@ask", curl(q).strip()]
    return "\n".join(out)


def from_doc(doc: str) -> dict:
    out, key, ref, buf = {"occurrences": [], "for_researchers": []}, None, None, []

    def close():
        text = "\n".join(buf).strip()
        if key == "at":
            out["occurrences"].append({"ref": ref, "role": text})
        elif key == "ask":
            out["for_researchers"].append(text)
        elif key:
            out[key] = text
    for line in doc.split("\n"):
        m = HEAD.match(line)
        if m:
            close()
            key, ref, buf = m.group(1), m.group(2), []
        else:
            buf.append(line)
    close()
    return out


def refs_of(r, doc: str) -> list[tuple[int, int]]:
    out = [tuple(map(int, x.split(":"))) for x in json.loads(r["refs_json"] or "[]")]
    return list(dict.fromkeys(out + er.cited(doc, out[0])))


def words(t: str) -> list[str]:
    return t.split()


_PAIR: dict[tuple[str, str], float] = {}


def learn(st: dict) -> None:
    """Which new words stand for which old ones, counted over the replaced stretches of all verses."""
    both, left_, right = collections.Counter(), collections.Counter(), collections.Counter()
    for old, new in st.values():
        a, b = [w for w in map(tn.norm, words(old)) if w], [w for w in map(tn.norm, words(new.replace("*", ""))) if w]
        for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
            if op == "replace" and max(i2 - i1, j2 - j1) <= 8:
                x, y = set(a[i1:i2]), set(b[j1:j2])
                left_.update(x), right.update(y)
                both.update((p, q) for p in x for q in y)
    for (p, q), n in both.items():
        if n > 1:
            _PAIR[p, q] = n / (left_[p] * right[q]) ** 0.5


def like(p: str, q: str) -> float:
    if p == q:
        return 1.0 if len(p) > 3 else 0.7
    same = 0.8 if len(p) > 4 and len(q) > 4 and p[:5] == q[:5] else 0.0
    return max(same, min(0.75, 1.6 * _PAIR.get((p, q), 0.0)))


def align(a: list[str], b: list[str]) -> dict[int, int]:
    """Best monotone pairing of old words with new words."""
    n, m, gap = len(a), len(b), -0.12
    score = [[0.0] * (m + 1) for _ in range(n + 1)]
    step = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        for j in range(m + 1):
            if not i or not j:
                score[i][j], step[i][j] = gap * (i + j), 1 if i else 2
                continue
            s = like(a[i - 1], b[j - 1])
            score[i][j], step[i][j] = max((score[i - 1][j - 1] + (s if s > 0.15 else -1), 0),
                                          (score[i - 1][j] + gap, 1), (score[i][j - 1] + gap, 2))
    out, i, j = {}, n, m
    while i and j:
        if step[i][j] == 0:
            out[i - 1] = j - 1
            i, j = i - 1, j - 1
        elif step[i][j] == 1:
            i -= 1
        else:
            j -= 1
    return out


def carry(q: str, old: str, new: str) -> str | None:
    """The words of `new` that stand where the quotation q stood in `old`."""
    new = new.replace("*", "")
    if "…" in q or "..." in q:
        parts = [carry(p.strip(), old, new) if tn.norm(p) else "" for p in re.split(r"…|\.\.\.", q)]
        return None if any(p is None for p in parts) else "… ".join(parts).strip()
    want = [w for w in map(tn.norm, words(q)) if w]
    ow, nw = [w for w in words(old) if tn.norm(w)], [w for w in words(new) if tn.norm(w)]
    a, b = [tn.norm(w) for w in ow], [tn.norm(w) for w in nw]
    i = next((k for k in range(len(a) - len(want) + 1) if a[k:k + len(want)] == want), None)
    if i is None or not want:
        return None
    at, j = align(a, b), i + len(want)
    inside = [at[k] for k in range(i, j) if k in at]
    if len(inside) * 2 < len(want) and len(inside) < 2:
        return None
    s, e = min(inside), max(inside) + 1
    if i not in at:          # the first word has no partner: take in the unpaired new words before it
        prev = max((at[k] for k in at if k < i), default=-1)
        s = max(prev + 1, s - 3)
    if j - 1 not in at:
        nxt = min((at[k] for k in at if k >= j), default=len(b))
        e = min(nxt, e + 3)
    out = " ".join(nw[s:e]).strip("“”‘ ")
    out = re.sub(r"[,.;:—–-]+$", "", out).strip("“”‘ ")
    if out.count("[") != out.count("]"):
        out = re.sub(r"\s*\[[^\]]*$", "", out) if out.count("[") > out.count("]") else out.replace("]", "", 1)
    if re.search(r"[.?!][”’]? ", out) and not re.search(r"[.?!][”’]? ", q):
        return None
    return out or None


def texts(conn) -> dict:
    st, _ = er.load(conn, TAG)
    for c, v, t in conn.execute("SELECT chapter, verse, COALESCE(revised_text, translation_text) FROM ai_translations WHERE config_id=?", (tr.CONFIG_ID,)):
        st.setdefault((c, v), (t, tr.to_god(t)))
    if not _PAIR:
        learn(st)
    return st


def auto(doc: str, refs, st) -> str:
    def fix(m):
        q = m.group(1)
        now = [st[k][1] for k in refs if k in st]
        end = re.search(r"[,.;:!?]*$", q).group(0)
        if any(tn.quoted_in(q, n) for n in now):
            return m.group(0)
        near = [tuple(map(int, x)) for x in re.findall(r"(\d{1,3}):(\d{1,3})", doc[m.end():m.end() + 60])]
        for k in [k for k in near if k in st] + [k for k in refs if k in st]:
            if len(tn.norm(q)) > 3 and tn.quoted_in(q, st[k][0]):
                got = carry(q, *st[k])
                if got:
                    if q[0].islower() and got.split()[0].lower() not in er.KEEP_CAP:
                        got = got[0].lower() + got[1:]
                    return f"“{got}{end if not re.search(r'[!?]$', got) else ''}”"
        return m.group(0)
    out = re.sub(r"“([^“”]{2,400})”", fix, doc)
    for p, new in PLAIN:
        out = re.sub(p, new, out)
    return out


def left(doc: str, refs, st) -> list[str]:
    """What still looks old: stale quotes, replaced terms."""
    now = [st[k][1].replace("*", "") for k in refs if k in st]
    out = []
    for q in re.findall(r"“([^“”]{2,400})”", doc):
        if len(tn.norm(q)) > 3 and not any(tn.quoted_in(q, n) for n in now):
            at = [f"{k[0]}:{k[1]}" for k in refs if k in st and tn.quoted_in(q, st[k][0])]
            out.append(f"{'STALE' if at else 'loose'} “{q[:90]}” {' '.join(at[:3])}")
    for key, rx, _ in er.TERMS:
        out += [f"{key}: {m.group(0)}" for m in rx.finditer(doc)]
    return list(dict.fromkeys(out))


def draft(args):
    conn = sqlite3.connect(args.db, timeout=60)
    conn.row_factory = sqlite3.Row
    ensure(conn)
    st, n = texts(conn), 0
    for r in conn.execute("SELECT * FROM expressions ORDER BY first_ref_key").fetchall():
        have = conn.execute("SELECT status FROM expression_revisions WHERE slug=? AND run_tag=?", (r["slug"], TAG)).fetchone()
        if have and have[0] != "pending":
            continue
        old = to_doc(r)
        conn.execute("INSERT OR REPLACE INTO expression_revisions (slug, run_tag, old_doc, auto_doc) VALUES (?,?,?,?)",
                     (r["slug"], TAG, old, auto(old, refs_of(r, old), st)))
        n += 1
    conn.commit()
    print("drafted", n)


def rows(conn, status, limit=10**6):
    return conn.execute("SELECT v.*, e.* FROM expression_revisions v JOIN expressions e ON e.slug=v.slug WHERE v.run_tag=? AND v.status=? "
                        "ORDER BY e.hidden, e.first_ref_key, e.slug LIMIT ?", (TAG, status, limit)).fetchall()


def near(verse: str, doc: str, pad: int = 45) -> str:
    """The part of a verse that the entry quotes, with a little around it; the start of the verse when it quotes nothing."""
    if len(verse) < 190:
        return verse
    low, span = verse.lower(), []
    for q in re.findall(r"“([^“”]{3,400})”", doc):
        for part in re.split(r"…|\.\.\.", q):
            i = low.find(part.lower().strip(" .,;:!?"))
            if len(part) > 8 and i >= 0:
                span.append((i, i + len(part)))
    if not span:
        return verse[:170] + "…"
    a, b = max(0, min(x for x, _ in span) - pad), max(y for _, y in span) + pad
    return ("…" if a else "") + verse[a:b] + ("…" if b < len(verse) else "")


def show(args):
    """Every entry whole, without its Arabic (◌), then what still looks old, then the current verses it quotes."""
    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    st = texts(conn)
    todo = rows(conn, "pending", args.limit)
    for r in todo:
        doc, refs = r["auto_doc"], refs_of(r, r["old_doc"])
        print(f"##### {r['slug']} [{r['kind']}] {r['transliteration']}")
        text = re.sub(r"[\u0600-\u06FF]+(?:[ .…]+[\u0600-\u06FF]+)*", "◌", doc)
        print(re.sub(r"^(@\S+(?: \d+:\d+)?)\n", r"\1 ", text, flags=re.M))
        lst = left(doc, refs, st)
        if lst:
            print("!!", " | ".join(lst))
        print("NOW", " ".join(f"{k[0]}:{k[1]} {near(st[k][1].replace('*', ''), doc)}" for k in refs[:args.verses] if k in st))
    json.dump([r["slug"] for r in todo], open(SHOWN, "w"))
    print(f"shown {len(todo)}; pending {len(rows(conn, 'pending'))}")


def verdict(args):
    conn = sqlite3.connect(args.db, timeout=60)
    conn.row_factory = sqlite3.Row
    st, done, bad = texts(conn), 0, 0
    items = {x["slug"]: x for x in json.load(open(args.file, encoding="utf-8"))}
    if args.rest:
        for s in json.load(open(SHOWN)):
            items.setdefault(s, {"slug": s})
    for slug, it in items.items():
        r = conn.execute("SELECT v.*, e.* FROM expression_revisions v JOIN expressions e ON e.slug=v.slug WHERE v.run_tag=? AND v.slug=?",
                         (TAG, slug)).fetchone()
        if not r:
            print("!!", slug, "unknown")
            bad += 1
            continue
        doc, fails = (r["new_doc"] if r["new_doc"] and args.again else r["auto_doc"]), []
        for a, b in (it.get("edit") or {}).items():
            if " ~> " in a:              # "from ~> to": the whole stretch between the two, both ends included
                x, y = a.split(" ~> ", 1)
                m = re.findall(re.escape(x) + r"(?:(?!\n@).)*?" + re.escape(y), doc, re.S)
                a = m[0] if len(m) == 1 else a
            every = a.startswith("@@")   # "@@text": every place
            a = a[2:] if every else a
            n = doc.count(a)
            if n == 0 or (n > 1 and not every):
                fails.append(f"'{a[:70]}' occurs {n} times")
            else:
                doc = doc.replace(a, b)
        refs = refs_of(r, r["old_doc"])
        was, now = from_doc(r["old_doc"]), from_doc(doc)
        if [o["ref"] for o in was["occurrences"]] != [o["ref"] for o in now["occurrences"]] or set(was) != set(now):
            fails.append("structure changed")
        lost = set(tn.ARABIC.findall(r["old_doc"])) - set(tn.ARABIC.findall(doc))
        if lost and not it.get("ok"):
            fails.append(f"Arabic lost {lost}")
        gone = set(er.FORMULA.findall(r["old_doc"])) - set(er.FORMULA.findall(doc))
        if gone:
            fails.append(f"references lost {gone}")
        if doc.count("“") != doc.count("”") or '"' in doc:
            fails.append("quotation marks")
        lft = left(doc, refs, st)
        stale = [x for x in lft if x.startswith("STALE") or x.startswith("god:")]
        if stale and not it.get("ok"):
            fails.append(f"still old: {stale[:4]}")
        if fails:
            print("!!", slug, fails)
            bad += 1
            continue
        rest = [x for x in lft if not x.startswith("loose") and not x.startswith("STALE")]
        if rest and not args.quiet:
            print("  terms left in", slug, rest[:6])
        conn.execute("UPDATE expression_revisions SET new_doc=?, status=?, review_note=?, reviewed_at=CURRENT_TIMESTAMP WHERE slug=? AND run_tag=?",
                     (doc, "edited" if it.get("edit") else "approved", it.get("note", ""), slug, TAG))
        done += 1
    conn.commit()
    print(f"saved {done}, problems {bad}, pending {len(rows(conn, 'pending'))}")


def lookup(args):
    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    st = texts(conn)
    for x in args.refs:
        print(x, st[tuple(map(int, x.split(":")))][1])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=os.environ.get("QURAN_DB", os.path.join(tr.HERE, "data", "quran.db")))
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("draft").set_defaults(fn=draft)
    p = sub.add_parser("show")
    p.add_argument("--limit", type=int, default=10)
    p.add_argument("--verses", type=int, default=14)
    p.set_defaults(fn=show)
    p = sub.add_parser("verdict")
    p.add_argument("--file", required=True)
    p.add_argument("--rest", action="store_true")
    p.add_argument("--again", action="store_true")
    p.add_argument("--quiet", action="store_true")
    p.set_defaults(fn=verdict)
    p = sub.add_parser("lookup")
    p.add_argument("refs", nargs="+")
    p.set_defaults(fn=lookup)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
