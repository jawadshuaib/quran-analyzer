"""Bring the notes under "See translation by X" (verse_alt_translations.reader_note) in line with our revised translation.

Each note quotes our wording. For every quoted phrase that is no longer in our text, a local model names the words of the new
text that render the same Arabic; the answer counts only if it stands word for word in the new text.

    python3 alt_notes_refresh.py run --new-db data/quran-preview.db --out FILE.jsonl [--limit N] [--workers 4]

apply_notes() writes the result (used by translation_release.py). A phrase without a usable answer is left out together with
its "while our translation renders it as ..." clause, so a note never quotes wording that is not ours.
"""
import argparse, json, os, re, sqlite3, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

URL = "http://localhost:1234/v1/chat/completions"
MODEL = "muse-glimmer-1.5-30b-mlx"
BATCH = 8
SYSTEM = """Reasoning strength: 1.
A Qur'an translation was reworded. For each numbered verse you get the Arabic in transliteration, the OLD and the NEW English, and a NOTE that quotes phrases from the OLD wording. For each PHRASE copy from the NEW wording exactly the words that render the same Arabic word(s): character for character, consecutive, whole words, about as long as the phrase. If the NEW wording leaves it out, answer "".
Reply with JSON only: {"<verse no>.<phrase no>": "...", ...}"""


def norm(t):
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", re.sub(r"[’'‘ʾʿ*‑-]", "", (t or "").lower()))).strip()


def within(q, t):
    return bool(norm(q)) and f" {norm(q)} " in f" {norm(t)} "


def quotes(note):
    return [m for m in re.finditer(r'[“"]([^“”"]+)[”"]', note)]


def jobs(newdb):
    Q = "SELECT chapter, verse, COALESCE(revised_text, translation_text) FROM ai_translations WHERE config_id=10"
    real = sqlite3.connect(f"file:{os.environ['QURAN_DB']}?mode=ro", uri=True)
    new = sqlite3.connect(f"file:{newdb}?mode=ro", uri=True)
    old_t = {(a, b): t for a, b, t in real.execute(Q)}
    new_t = {(a, b): t for a, b, t in new.execute(Q)}
    out = []
    for ch, v, who, text, tier, note in real.execute(
            "SELECT chapter, verse, translator, text, tier, reader_note FROM verse_alt_translations "
            "WHERE tier>0 AND COALESCE(reader_note,'')<>'' ORDER BY chapter, verse"):
        o, n = old_t[ch, v], new_t[ch, v]
        ph = []
        for m in quotes(note):
            q = m[1].strip(" .,;:")
            if within(q, text) and not within(q, o):
                continue                       # the other translator's wording
            if within(q, n) or not within(q, o):
                continue                       # still ours / not a quote from us
            before = re.findall(r"\*([^*]+)\*|for (\S+?),", note[:m.start()])
            tr = (before[-1][0] or before[-1][1]) if before else ""
            ph.append([q, tr])
        if ph:
            words = real.execute("SELECT m.translit, v2.w FROM (SELECT translit, word_pos FROM word_translit WHERE chapter=? AND "
                                 "verse=? ORDER BY word_pos) m LEFT JOIN (SELECT 1 k, NULL w) v2 ON 0", (ch, v)).fetchall()
            ar = real.execute("SELECT text_uthmani FROM verses WHERE chapter=? AND verse=?", (ch, v)).fetchone()[0]
            out.append(dict(ch=ch, v=v, tier=tier, note=note, alt=text, old=o, new=n, phrases=ph,
                            ar=ar, tr=" ".join(w[0] or "?" for w in words)))
    return out


def ask(js):
    """New wording for every phrase of a batch of verses: {(ch, v): [phrase, ...]}; '' = left out, None = unusable answer."""
    user = "\n\n".join(f"[{k}] ARABIC: {j['tr']}\nOLD: {j['old']}\nNEW: {j['new']}\nNOTE: {j['note']}\n" +
                       "\n".join(f"PHRASE {k}.{i}: {q}" for i, (q, _) in enumerate(j["phrases"], 1)) for k, j in enumerate(js, 1))
    body = {"model": MODEL, "temperature": 0.1, "max_tokens": 3500,
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]}
    for _ in range(3):
        try:
            r = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
            t = json.load(urllib.request.urlopen(r, timeout=400))["choices"][0]["message"]["content"]
            d = json.loads(re.search(r"\{[^{}]*\}", t.split("</think>")[-1], re.S)[0])
            out = {}
            for k, j in enumerate(js, 1):
                got = []
                for i in range(1, len(j["phrases"]) + 1):
                    g = d.get(f"{k}.{i}")
                    g = g.strip(" .,;:“”\"") if isinstance(g, str) else None
                    got.append(g if g == "" or (g and within(g, j["new"])) else None)
                out[j["ch"], j["v"]] = got
            return out
        except Exception:
            time.sleep(3)
    return {}


CLAUSE = re.compile(r',?\s*(?:while|whereas|where|but|and)\s+(?:our translation|ours)\b(?:(?!["“.;]).){0,60}["“][^"”]+["”]'
                    r'(?:(?:,| and|, and| or)\s*["“][^"”]+["”])*(?:\s+for\s+\*?[^\s*,.;]+\*?)?', re.I)


def refreshed(note, alt, old, new, answers):
    """The note with our side brought up to date; '' when nothing true can be said. answers: {old phrase: new phrase}."""
    def fits(q):
        return within(q, new) or bool(answers.get(q.strip(" .,;:")))

    def swap(t):
        def one(m):
            q = m[1].strip(" .,;:")
            if within(q, new) or q not in answers:
                return m[0]
            tail = m[1][len(m[1].rstrip(" .,;:")):]
            return m[0][0] + answers[q] + tail + m[0][-1]
        return re.sub(r'[“"]([^“”"]+)[”"]', one, t)

    def clause(m):
        qs = [x[1] for x in quotes(m[0])]
        return swap(m[0]) if all(fits(q) for q in qs) else ""
    t = CLAUSE.sub(clause, note)
    kept = []
    for part in re.split(r"(?<=[.;])\s+|(?<=[.;][”\"])\s+", t):
        ours = [x[1].strip(" .,;:") for m in CLAUSE.finditer(part) for x in quotes(m[0])]
        rest = [x[1].strip(" .,;:") for x in quotes(CLAUSE.sub("", part))]
        if not rest or any(not within(q, alt) for q in rest) or re.search(r"\bour(s|\b)", CLAUSE.sub("", part)):
            return ""                                    # an unusual sentence with a quote we cannot place
        if all(within(q, new) for q in rest) or any(norm(o) == norm(q) for o in ours for q in rest):
            continue                                     # ours says the same now: no longer a difference
        kept.append(part)
    if not kept:
        return ""
    out = " ".join(kept).strip()
    out = re.sub(r"[;,]$", ".", out)
    out = re.sub(r',([”"])(?=\.(?:\s|$))', r"\1", out)
    out = re.sub(r',([”"])(?=\s+(?:It|For|Pickthall|Yusuf Ali)\b)', r".\1", out)
    if not re.match(r"(Pickthall|Yusuf Ali)", out):
        who = re.match(r"(Pickthall|Yusuf Ali)", note)
        if not who:
            return ""
        out = re.sub(r"^(It also|It|also)\b", who[0] + "'s translation", out)
        if not out.startswith(who[0]):
            out = re.sub(r"^For (.+?), (?:it|Pickthall|Yusuf Ali) ", who[0] + r"'s translation, for \1, ", out)
        if not out.startswith(who[0]):
            return ""
    return out if out.endswith((".", '."', ".”")) else out + "."


def apply_notes(conn, old_texts, jsonl):
    """Write the refreshed notes; originals are read from the backup table when there is one."""
    ans = {}
    if os.path.exists(jsonl):
        for d in map(json.loads, open(jsonl)):
            ans[d["ch"], d["v"]] = {q: g for (q, _), g in zip(d["phrases"], d["got"]) if g}
    new_t = {(a, b): t for a, b, t in conn.execute(
        "SELECT chapter, verse, COALESCE(revised_text, translation_text) FROM ai_translations WHERE config_id=10")}
    src = "verse_alt_translations_before_release_20261226"
    n = dict(same=0, full=0, shortened=0, blank=0)
    for ch, v, alt, note in conn.execute(f"SELECT chapter, verse, text, reader_note FROM {src} WHERE COALESCE(reader_note,'')<>''").fetchall():
        o, w = old_texts[ch, v], new_t[ch, v]
        stale = [m[1] for m in quotes(note) if within(m[1], o) and not within(m[1], w) and not (within(m[1], alt) and not within(m[1], o))]
        if not stale:
            n["same"] += 1
            t = note
        else:
            t = refreshed(note, alt, o, w, ans.get((ch, v), {}))
            n["blank" if not t else "full" if re.search(r"\bours?\b", t) else "shortened"] += 1
        conn.execute("UPDATE verse_alt_translations SET reader_note=? WHERE chapter=? AND verse=?", (t, ch, v))
    from alt_notes_hand import HAND
    n["by hand"], n["by hand, not found"] = 0, []
    for ref, start, new in HAND:
        ch, v = map(int, ref.split(":"))
        t = conn.execute("SELECT reader_note FROM verse_alt_translations WHERE chapter=? AND verse=?", (ch, v)).fetchone()[0] or ""
        S = re.split(r'(?<!\.\.\.)(?<=[.”"])\s+(?=[A-Z])', t)      # not after an ellipsis
        k = [i for i, x in enumerate(S) if x.startswith(start)]
        if not k:
            n["by hand, not found"].append((ref, start)); continue
        S[k[0]] = new
        conn.execute("UPDATE verse_alt_translations SET reader_note=? WHERE chapter=? AND verse=?", (" ".join(x for x in S if x), ch, v)); n["by hand"] += 1
    conn.execute("UPDATE verse_alt_translations SET reader_note=REPLACE(reader_note, ?, ?) WHERE chapter=25 AND verse=63", ('\\"', "'"))
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run"])
    ap.add_argument("--new-db", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    done = {(d["ch"], d["v"]) for d in map(json.loads, open(a.out))} if os.path.exists(a.out) else set()
    J = [j for j in jobs(a.new_db) if (j["ch"], j["v"]) not in done]
    print(len(J), "to do,", len(done), "done", flush=True)
    J = J[:a.limit] if a.limit else J
    lock, t0, n = threading.Lock(), time.time(), 0

    def work(js):
        nonlocal n
        got = ask(js)
        with lock:
            n += len(js)
            with open(a.out, "a") as f:
                for j in js:
                    if (j["ch"], j["v"]) in got:
                        f.write(json.dumps(dict(ch=j["ch"], v=j["v"], phrases=j["phrases"], got=got[j["ch"], j["v"]]),
                                           ensure_ascii=False) + "\n")
            print(n, f"{(time.time() - t0) / n:.2f}s each", flush=True)
    with ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(work, [J[i:i + BATCH] for i in range(0, len(J), BATCH)]))
    print("finished", n, f"{time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
