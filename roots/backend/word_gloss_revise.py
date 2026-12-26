#!/usr/bin/env python3
"""Bring the word-by-word English in line with the revised verse translation.

The gloss under each Arabic word (`ai_word_meanings.preferred_translation`, else `word_glosses`) was written before the
translation was revised, so 57:7 showed "believe" under a verse that says "Trust". A local model (LM Studio) reads one
verse at a time and names, for every word, the words of the verse that carry it and the gloss to show. Code gates the
answer. Everything lands in the staging table `word_gloss_revisions`; `apply` (after review) writes the live column.

  python3 word_gloss_revise.py draft [--refs 57:7 2:3 | --limit N] [--workers 2] [--minutes M]
  python3 word_gloss_revise.py stats
  python3 word_gloss_revise.py show 57:7
  python3 word_gloss_revise.py pairs [--limit 60] [--min 1]     changes not yet reviewed, grouped by lemma, old and new gloss
  python3 word_gloss_revise.py verdict FILE                     {"<pair id>": "ok" | "keep" | "<other gloss>", ...}
  python3 word_gloss_revise.py apply [--go]
"""
from __future__ import annotations
import argparse, collections, concurrent.futures as cf, hashlib, json, os, re, sqlite3, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.environ.get("QURAN_DB") or os.path.join(HERE, "data", "quran.db")
URL = os.environ.get("LMSTUDIO_URL", "http://localhost:1234/v1/chat/completions")
MODEL = "muse-glimmer-1.5-30b-mlx"
G = json.load(open(os.path.join(HERE, "translation_glossary.json")))

SYSTEM = """Reasoning strength: 2.
You check the small English gloss printed under each Arabic word of the Qur'an against our finished translation of the verse. The translation is right and fixed. The glosses are older and may use other words.
For every numbered word give two things:
 a = the words of the TRANSLATION that carry this Arabic word, copied exactly ("" if no word carries it).
 g = the gloss to print under the word.
How to choose g:
1. Keep the current gloss, letter for letter, when it already says the same thing as a. Another grammatical form, a more literal form of the same idea, or a small difference of phrasing is fine: a gloss stands alone, a sentence flows.
2. Write a new gloss when the current one uses a different idea or a different key word than a (believe where the verse says trust; disbelieve where it says cover over the truth; Allah where it says God), when it is an odd coinage ("split-originated"), or when it is simply wrong for this Arabic word (for example the gloss of the neighbouring word). Use the key word of a.
3. A gloss covers only what is inside that one Arabic word: its own "and", "so", "the", "to", "in", "His", "their". Never take over the meaning of a neighbouring word, even if the translation joins them.
4. If the translation carries the word only through the sense of the whole phrase, g is the plain literal meaning of the word.
5. Lower case unless it is a name, God, or a pronoun for God. One to five words. No brackets, no slashes, no hyphenated coinages, no final punctuation. Words the translation keeps in Arabic stay in Arabic (dīn, ṣalāh), without asterisks.
Answer with JSON only, every number present: {"1": {"a": "...", "g": "..."}, "2": ...}"""


def db():
    c = sqlite3.connect(DB, timeout=60)
    c.execute("""CREATE TABLE IF NOT EXISTS word_gloss_revisions(
        chapter INTEGER, verse INTEGER, word_pos INTEGER, lemma TEXT, old_gloss TEXT, new_gloss TEXT, carried_by TEXT,
        flags TEXT, status TEXT, final_gloss TEXT, model TEXT, created_at TEXT DEFAULT (datetime('now')), reviewed_at TEXT,
        PRIMARY KEY(chapter, verse, word_pos))""")
    return c


STOP = set("""a an the of to in on at by for with from and or but so then that which who whom whose is are was were be been being am
has have had do does did not no nor it its he him his she her they them their you your we us our i me my this these those there
as if when what one ones o will would shall may into upon out up over than also""".split())
IRR = dict(gave="give", given="give", said="say", says="say", took="take", taken="take", made="make", sent="send", came="come",
           went="go", gone="go", saw="see", seen="see", knew="know", known="know", men="man", women="woman", brought="bring",
           told="tell", heard="hear", found="find", kept="keep", left="leave", spent="spend", lost="lose", stood="stand",
           chose="choose", chosen="choose", drove="drive", driven="drive", fell="fall", fallen="fall", held="hold", led="lead",
           spoke="speak", spoken="speak", struck="strike", taught="teach", thought="think", wrote="write", written="write",
           ate="eat", eaten="eat", drank="drink", sought="seek", bore="bear", born="bear", broke="break", broken="break",
           hidden="hide", hid="hide", slain="slay", slew="slay", swore="swear", sworn="swear", dealt="deal", fought="fight")


def stem(w):
    w = IRR.get(w, w)
    for s in ("nesses", "ness", "ings", "ing", "edly", "ied", "ies", "ed", "ers", "er", "est", "es", "s", "ly", "ful"):
        if w.endswith(s) and len(w) - len(s) >= 3:
            w = w[:-len(s)]
            break
    if len(w) > 4 and w[-1] == w[-2]:
        w = w[:-1]
    return w.rstrip("ey")


def stems(t):
    return {stem(w) for w in re.findall(r"[^\W\d_]+", (t or "").lower().replace("’s", "").replace("'s", "")) if w not in STOP}


def entries_for(lemmas, ref):
    return [e for e in G["entries"] if set(e.get("lemmas") or []) & lemmas and ref not in (e.get("exceptions") or {})]


def rx(p):
    return re.compile(p[4:]) if p.startswith("(?-i)") else re.compile(p, re.I)


def verse(c, ch, v):
    W = collections.OrderedDict()
    for p, seg, ar, tag, pos, root, lem, lar, form, voice in c.execute(
            "SELECT word_pos, segment, form_arabic, tag, pos, root_buckwalter, lemma_buckwalter, lemma_arabic, verb_form, voice "
            "FROM morphology WHERE chapter=? AND verse=? ORDER BY word_pos, segment", (ch, v)):
        w = W.setdefault(p, dict(ar="", lemmas=set(), info=[], pre=[], suf=False, lemma="", root=""))
        w["ar"] += ar.replace("@", "۟").replace(".", "ۦ") if ar else ""
        if tag == "PREFIX":
            w["pre"].append(ar)
        elif tag == "SUFFIX":
            w["suf"] = True
        else:
            if lem:
                w["lemmas"].add(lem)
                if root or not w["lemma"]:
                    w["lemma"], w["root"] = lem, root or ""
            w["info"].append(" ".join(x for x in (lar, (pos or "").lower(), form and "form " + form, (voice or "").lower() == "passive" and "passive") if x))
    cur = dict(c.execute("SELECT word_pos, translation_en FROM word_glosses WHERE chapter=? AND verse=?", (ch, v)))
    for p, t in c.execute("SELECT word_pos, COALESCE(NULLIF(preferred_translation,''), meaning_short) FROM ai_word_meanings WHERE chapter=? AND verse=? ORDER BY config_id", (ch, v)):
        cur[p] = t
    for p, w in W.items():
        w["old"] = (cur.get(p) or "").strip()
    en = c.execute("SELECT COALESCE(NULLIF(revised_text,''), translation_text) FROM ai_translations WHERE chapter=? AND verse=? AND config_id=10", (ch, v)).fetchone()[0]
    return W, en.replace("*", "")


def ask(W, en, ref):
    note = []
    for e in entries_for(set().union(*(w["lemmas"] for w in W.values())), ref):
        note.append(f"{e['arabic']}: {e['rendering']}")
    user = f"VERSE {ref}\nTRANSLATION: {en}\n" + ("HOUSE WORDS: " + "; ".join(note[:12]) + "\n" if note else "") + "WORDS (Arabic | dictionary form | current gloss):\n" + \
        "\n".join(f"{p}. {w['ar']} | {' + '.join(w['info'])} | {w['old'] or '(none)'}" for p, w in W.items())
    body = {"model": MODEL, "temperature": 0.1, "max_tokens": 400 + 45 * len(W),
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]}
    for k in range(3):
        try:
            r = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
            t = json.load(urllib.request.urlopen(r, timeout=400))["choices"][0]["message"]["content"].split("</think>")[-1]
            return json.loads(t[t.index("{"):t.rindex("}") + 1])
        except Exception:
            time.sleep(2)
            body["max_tokens"] += 600
    return None


def flags(w, g, en, ref):
    f = []
    for e in entries_for(w["lemmas"], ref):
        if e.get("forbidden") and rx(e["forbidden"]).search(g):
            f.append("forbidden:" + e["key"])
    if re.search(r"\bAllah\b", g):
        f.append("allah")
    if len(g.split()) > 6:
        f.append("long")
    if re.search(r"[\[\]/()*]", g):
        f.append("marks")
    new = stems(g) - stems(w["old"]) - stems(en)
    if new:
        f.append("not in verse:" + ",".join(sorted(new)))
    lead = g.lower()
    if "وَ" in w["pre"][:1] and re.match(r"(and|while|when|by|nor|but|or|with|yet|even|as|though)\b", w["old"].lower()) and not re.match(r"(and|while|when|by|nor|but|or|with|yet|even|as|though)\b", lead):
        f.append("lost and")
    if "فَ" in w["pre"][:1] and re.match(r"(so|then|and|for|but|thus|therefore)\b", w["old"].lower()) and not re.match(r"(so|then|and|for|but|thus|therefore)\b", lead):
        f.append("lost so")
    return f


def draft(a):
    c = db()
    done = {(x, y) for x, y in c.execute("SELECT DISTINCT chapter, verse FROM word_gloss_revisions")}
    refs = [tuple(map(int, r.split(":"))) for r in a.refs] if a.refs else \
        [r for r in c.execute("SELECT chapter, verse FROM ai_translations WHERE config_id=10 ORDER BY chapter, verse") if r not in done]
    if a.limit:
        refs = refs[:a.limit]
    end = time.time() + a.minutes * 60 if a.minutes else None
    jobs = {r: verse(c, *r) for r in refs}
    t0 = time.time(); n = bad = 0

    def work(r):
        if end and time.time() > end:
            return r, "stop"
        return r, ask(*jobs[r], f"{r[0]}:{r[1]}")
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for r, d in ex.map(work, refs):
            if d == "stop":
                continue
            if d is None:
                bad += 1; print("no answer", r, flush=True); continue
            W, en = jobs[r]; ref = f"{r[0]}:{r[1]}"
            for p, w in W.items():
                x = d.get(str(p)); x = x if isinstance(x, dict) else {}
                g = re.sub(r"\s+", " ", str(x.get("g") or "")).strip(" .,;:“”\"*") or w["old"]
                same = g.lower() == w["old"].lower().strip(" .,;:")
                f = flags(w, g, en, ref) if (not same or re.search(r"\bAllah\b", g) or entries_for(w["lemmas"], ref)) else []
                st = "same" if same and not f else "new"
                c.execute("INSERT OR REPLACE INTO word_gloss_revisions(chapter,verse,word_pos,lemma,old_gloss,new_gloss,carried_by,flags,status,model) VALUES(?,?,?,?,?,?,?,?,?,?)",
                          (*r, p, w["lemma"], w["old"], g, str(x.get("a") or ""), "; ".join(f), st, MODEL))
            c.commit(); n += 1
            if n % 25 == 0:
                print(n, f"{(time.time() - t0) / n:.2f}s per verse", flush=True)
    print("done", n, "verses,", bad, "without an answer,", round(time.time() - t0), "s")


def pid(l, o, n):
    return hashlib.md5(f"{l}|{o.lower()}|{n.lower()}".encode()).hexdigest()[:6]


def pairs(c):
    P = collections.defaultdict(list)
    for ch, v, p, l, o, n, a, f in c.execute("SELECT chapter,verse,word_pos,lemma,old_gloss,new_gloss,carried_by,flags FROM word_gloss_revisions WHERE status='new' ORDER BY 1,2,3"):
        P[l, o.lower(), n.lower()].append((ch, v, p, o, n, a, f))
    return P


def main():
    ap = argparse.ArgumentParser(); s = ap.add_subparsers(dest="cmd", required=True)
    d = s.add_parser("draft"); d.add_argument("--refs", nargs="*"); d.add_argument("--limit", type=int); d.add_argument("--workers", type=int, default=2); d.add_argument("--minutes", type=float)
    s.add_parser("stats"); x = s.add_parser("show"); x.add_argument("ref", nargs="+")
    q = s.add_parser("pairs"); q.add_argument("--limit", type=int, default=60); q.add_argument("--min", type=int, default=1)
    w = s.add_parser("verdict"); w.add_argument("file")
    y = s.add_parser("apply"); y.add_argument("--go", action="store_true")
    a = ap.parse_args(); c = db()
    if a.cmd == "draft":
        draft(a)
    elif a.cmd == "stats":
        print(c.execute("SELECT COUNT(DISTINCT chapter*1000+verse) FROM word_gloss_revisions").fetchone()[0], "of 6236 verses drafted;",
              dict(c.execute("SELECT status, COUNT(*) FROM word_gloss_revisions GROUP BY 1")), "pairs to review:", len(pairs(c)))
    elif a.cmd == "show":
        for r in a.ref:
            ch, v = map(int, r.split(":")); print(r, verse(c, ch, v)[1])
            for t in c.execute("SELECT word_pos, old_gloss, new_gloss, carried_by, flags, status, final_gloss FROM word_gloss_revisions WHERE chapter=? AND verse=? ORDER BY 1", (ch, v)):
                print("  ", t[0], "|", t[1], "|", "=" if t[1].lower() == t[2].lower() else "-> " + t[2], "| verse:", t[3], "|", t[4] or "", "|", t[5], t[6] or "")
    elif a.cmd == "pairs":
        P = pairs(c); shown = collections.defaultdict(list)
        for k, x in P.items():
            if len(x) >= a.min:
                shown[k[0]].append((k, x))
        k = 0
        for l, L in sorted(shown.items(), key=lambda z: -sum(len(x) for _, x in z[1])):
            print(f"## {l}")
            for key, x in sorted(L, key=lambda z: -len(z[1])):
                fl = {t for y in x for t in y[6].split("; ") if t}
                print(f"  {pid(*key)} {x[0][3]} -> {x[0][4]}  x{len(x)}  {x[0][0]}:{x[0][1]} “{x[0][5]}”" + (f"  !{', '.join(sorted(fl))[:80]}" if fl else "")); k += 1
            if k >= a.limit:
                break
    elif a.cmd == "verdict":
        V = json.load(open(a.file)); n = collections.Counter()
        for key, x in pairs(c).items():
            r = V.get(pid(*key))
            if r is None:
                continue
            for ch, v, p, o, g, _, _ in x:
                fin = g if r == "ok" else o if r == "keep" else r
                c.execute("UPDATE word_gloss_revisions SET status=?, final_gloss=?, reviewed_at=datetime('now') WHERE chapter=? AND verse=? AND word_pos=?",
                          ("kept" if r == "keep" else "approved", fin, ch, v, p)); n["kept" if r == "keep" else "approved"] += 1
        c.commit(); print(dict(n))
    elif a.cmd == "apply":
        rows = c.execute("SELECT chapter,verse,word_pos,old_gloss,final_gloss FROM word_gloss_revisions WHERE status IN ('approved','applied') AND final_gloss<>old_gloss").fetchall()
        print(len(rows), "glosses to write")
        if a.go:
            c.execute("CREATE TABLE IF NOT EXISTS word_gloss_before AS SELECT chapter,verse,word_pos,config_id,preferred_translation,preferred_source FROM ai_word_meanings")
            c.execute("CREATE TABLE IF NOT EXISTS word_glosses_before AS SELECT * FROM word_glosses")
            c.execute("""UPDATE ai_word_meanings AS m SET (preferred_translation, preferred_source) = (SELECT b.preferred_translation, b.preferred_source
                         FROM word_gloss_before b WHERE (b.chapter,b.verse,b.word_pos,b.config_id)=(m.chapter,m.verse,m.word_pos,m.config_id)) WHERE preferred_source='verse_2026_12'""")
            c.execute("INSERT OR REPLACE INTO word_glosses SELECT * FROM word_glosses_before")
            n = collections.Counter()
            for ch, v, p, o, g in rows:
                k = c.execute("UPDATE ai_word_meanings SET preferred_translation=?, preferred_source='verse_2026_12' WHERE chapter=? AND verse=? AND word_pos=?", (g, ch, v, p)).rowcount
                if not k:
                    k = c.execute("UPDATE word_glosses SET translation_en=? WHERE chapter=? AND verse=? AND word_pos=?", (g, ch, v, p)).rowcount
                    n["word_glosses"] += k
                else:
                    n["ai_word_meanings"] += 1
            c.commit(); print(dict(n))


if __name__ == "__main__":
    main()
