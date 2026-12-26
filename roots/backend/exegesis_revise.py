"""Bring the exegesis notes into line with the staged translation.

Each note keeps its text word for word except for the phrases that no longer match: quotes of a
verse whose wording changed, and the traditional renderings the glossary has replaced. The model
proposes exact phrase swaps; nothing else in the note can change.

    export QURAN_DB=/path/to/quran.db
    python3 exegesis_revise.py find    --tag batch1
    python3 exegesis_revise.py draft   --tag batch1 --model <lm-studio-model> --scope quotes --workers 4
    python3 exegesis_revise.py queue   --tag batch1 --limit 25
    python3 exegesis_revise.py verdict --tag batch1 --file verdicts.json

Writes only to the staging table exegesis_revisions. verse_exegesis is never touched here.
"""
import argparse
import concurrent.futures
import json
import os
import re
import sqlite3
import time

import translation_notes as tn
import translation_revise as tr

PROMPT_VERSION = "x7"

# What the old wording was for -> how the translation now puts it.
TERMS = [
    ("trust", r"\bbeliev(?:e|es|ed|ing|er|ers)\b|\bbeliefs?\b|\bfaith(?:ful|fully|fulness)?\b",
     "āmana / īmān / muʾmin: 'trust', 'those who trust', 'one who trusts'. Never believe, belief, believer, faith. "
     "('Faithful' to a covenant, a promise or one's word is wafāʾ, not īmān: leave it.)"),
    ("cover", r"\b(?:dis|un)believ\w*|\bdisbelief\b|\bunbelief\b|\bdeniers?\b|\binfidels?\b",
     "kafara / kufr / kāfir: 'cover over the truth', 'covering over the truth', 'those who cover over the truth'. "
     "Never disbelieve, disbeliever, denier. ('Deny' and 'denier' stay where the Arabic is kadhdhaba / mukadhdhib.)"),
    ("partners", r"\bpolytheis\w*|\bidolat\w*|\bassociat(?:e|es|ed|ing|or|ors)\b",
     "ashraka / shirk / mushrik: 'set up partners with God', 'those who set up partners with God'."),
    ("standing", r"\bDay of (?:Resurrection|Rising)\b|\bResurrection Day\b", "yawm al-qiyāmah: 'the Day of Standing'."),
    ("wary", r"\bmindful\w*|\bGod-?conscious\w*|\bpiety\b|\bpious\b|\bGod-?fearing\b",
     "ittaqā / taqwā / muttaqī: 'be wary of God', 'wariness', 'those who are wary'."),
    ("sound", r"\brighteous\w*", "ṣāliḥ / ṣāliḥāt: 'sound', 'sound deeds', 'the sound'."),
    ("break_away", r"\bdefiantly\b|\bdefiant(?:ly)? (?:disobedient|deviant)\b",
     "fāsiq / fisq: 'those who break away from God's command', 'breaking away'."),
    ("realms", r"\bLord of (?:the |all the )?worlds\b", "rabb al-ʿālamīn: 'Lord of all realms'."),
    ("god", r"\bAllah\b", "Allāh: 'God'."),
    ("later_life", r"\b(?:the )?hereafter\b(?! of)", "al-ākhirah: 'the later life'. (Leave the plain adverb 'hereafter' / 'thereafter'.)"),
    ("people", r"\bmankind\b|\bhumankind\b", "al-nās: 'people' ('O people'); insān: 'human beings'; bashar: 'human beings'."),
    ("garden", r"\bparadise\b", "al-jannah: 'the Garden'; jannāt: 'gardens'."),
    ("hell", r"\bhellfire\b", "al-jaḥīm / al-saʿīr: 'the Blaze'; jahannam: 'Hell'; al-nār: 'the Fire'."),
    ("devils", r"\bdevils?\b", "al-shayṭān: 'Satan'; shayāṭīn: 'satans'."),
    ("raising", r"\bresurrect\w*", "baʿth: 'raising up'; nushūr: 'raising the dead'; al-qiyāmah: 'the Standing'. In prose: 'the raising of the dead', "
     "'being brought back to life'."),
    ("salah", r"\bprayers?\b|\bpray(?:s|ed|ing)?\b", "ṣalāh stays Arabic: '*ṣalāh*', 'uphold the *ṣalāh*'. Only where the word stands for ṣalāh. "
     "A call or plea to God (duʿāʾ, or a verse that asks God for something) may stay 'prayer' in prose; duʿāʾ in a quote is 'call'."),
    ("zakah", r"\balms\w*|\bzak[aā]t\b", "zakāh stays Arabic: '*zakāh*'; ṣadaqah: 'gift of charity', 'charity'."),
    ("din", r"\breligions?\b", "dīn stays Arabic: '*dīn*'. In prose, 'religion' may stay where it does not stand for the Arabic word."),
    ("turn_back", r"\brepent\w*", "tāba / tawbah: 'turn back (to God)', 'turning back'; of God: 'turn back toward' them. 'Repentance for X' becomes 'turning back [to God] from X'. Never repent, repentance."),
    ("endure", r"\bpatien(?:t|tly|ce)\b", "ṣabr: 'endure', 'endurance'; ṣābirūn: 'those who endure'."),
    ("banish", r"\bcurs(?:e|es|ed|ing)\b", "laʿana / laʿnah: 'banish from mercy', 'banishment'. ('Curse' may stay only where the Arabic is another word.)"),
    ("torment", r"\btorment\w*", "ʿadhāb from God: 'punishment'. ('Torment' stays for rijz, and where people inflict it on people.)"),
    ("submit", r"\bmuslims?\b|\bislam\w*", "muslim: 'one who submits'; islām: 'submission'. Leave 'pre-Islamic'."),
    ("post", tn.POST_QURANIC.pattern, "Words from later tradition do not belong in the note; use the Qur'an's own word."),
]
TERMS = [(k, re.compile(p, re.I if k != "god" else 0), g) for k, p, g in TERMS]
TRANSLIT = re.compile(r"[A-Za-z'’ʿʾ-]*[āīūḥṣḍṭẓʿʾġḫ][A-Za-zāīūḥṣḍṭẓʿʾġḫ'’-]*")
LITERAL = re.compile(r"\bliteral(?:ly)?\b[^.“”]{0,30}$", re.I)   # "literally “…”": a gloss of the Arabic, not the verse's wording
# *rāfiʿuka* ("raising you"): the note's own gloss of a transliterated word, in brackets right after it
GLOSS = re.compile(r"\*[^*\n]*[āīūḥṣḍṭẓʿʾġḫ][^*\n]*\*{1,3}[,;:]?\s*\(\s*$")
FORMULA = re.compile(r"\b(\d{1,3}):(\d{1,3})(?:[–-](\d{1,3}))?")

SYSTEM = """Reasoning strength: {reasoning}.

You keep a set of teaching notes on the Qur'an in line with its translation. The translation has changed some of its wording. You are given one note, the current English of the verses it quotes, and the phrases in the note that no longer match. You answer with exact phrase swaps. Everything you do not swap stays as it is.

RULES
1. Swap only what the lists of flagged quotes and flagged words call for, plus a word or two around it when the grammar needs it (is/are, a/the, who/whom). A gloss of an Arabic word that nobody flagged stays as it is, even if you would put it another way: *rāfiʿuka* ("raising you") does not become "raising you up".
2. A phrase the note presents as the verse's own words must agree with the current English given for that verse. Take a piece that stands on its own and answers to the Arabic quoted beside it: for *istazallahumu l-shayṭānu* write "Satan made them slip", not "only Satan who made them slip"; for *wa-taktumū l-ḥaqq* leave out "knowingly", which renders other words. It may stay shortened, and it keeps its own markup (*, **, “ ”).
3. Outside quotes, use the replacement given for the term, in plain readable English. In running prose write it without brackets: "those who cover over the truth". Vary between "those who trust", "the one who trusts" and "a person of trust" only as the sentence needs.
4. The note's argument must still hold. If it depends on the old English word (a play on "faith", say), rewrite that one phrase so that the point rests on the Arabic word or on the new one. If the note sets two Arabic words, or two forms, against each other (*ghaḍab* and *sakhaṭ*, "are ranks" and "have ranks"), their English must stay different. "Deniers" of the truth, the signs or a messenger (*kadhdhaba*) → "those who denied", not "those who cover over". If that cannot be done in a phrase, leave it and say so in "concern". Where the point rests on the Arabic word's literal sense and the current English is freer, the old phrase may stay as a gloss: write "literally" in front of it, and only there.
5. Leave a flagged word alone when it is ordinary English and not a rendering of the Arabic term ("hard to believe", "in good faith", "faithful to the root", "associated with", "a belief" in the sense of an opinion or a claim someone holds ("the verse calls that belief false"), "what they believe about themselves", a "prayer" that asks God for something). List it in "kept".
6. Never add a claim, a source or a verse reference. Never use hadith, commentators or later doctrine. Never change Arabic or transliterated words, or verse numbers.
7. "old" is copied from the note exactly, character for character, long enough to occur only once. Swaps must not overlap.
8. Read the whole sentence once more with the swap in it. It must be good English with one clear meaning. If a verse's words now have another person, tense or number, take the piece of the verse that fits the sentence (a full sentence cannot follow "its", "called", "abiding," or "say"), or widen the swap to take in the verb and the pronouns that follow ("the believer sells; he…" → "those who trust sell; they…").
9. "Those who trust" must not run into a noun after it, or it reads as what they trust: not "pays those who trust their wages" but "pays the wages of those who trust"; not "demands of those who trust in their dealings" but "demands of the one who trusts, in his dealings". Adjectives go with the verb: "the true believer" → "the one who truly trusts", "later believers" → "those who trust later", "the steadfast believer" → "the one who trusts and holds steady", "a righteous person" → "someone sound"; "a righteous deed" → "a sound deed", but *birr* → "goodness". Never "true ones who trust" or "those who trust's". A transliterated word inside an English quote ("no *bashar* has touched me") stays.
10. Do not repeat a long phrase inside one sentence. After "covering over the truth" has been said once, say "it", "doing so" or "covering it".

Answer with JSON only:
{{"swaps": [{{"old": "exact text from the note", "new": "replacement"}}], "kept": ["flagged words left as they are, with the reason"], "concern": "empty, or what a reviewer should look at"}}"""


def ensure_table(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS exegesis_revisions (
        id INTEGER PRIMARY KEY, exeg_id INTEGER NOT NULL, chapter INTEGER NOT NULL, verse INTEGER NOT NULL,
        run_tag TEXT NOT NULL, model TEXT, prompt_version TEXT, old_markdown TEXT NOT NULL, flags_json TEXT,
        swaps_json TEXT, new_markdown TEXT, kept_json TEXT, concern TEXT, gate_fails_json TEXT, gate_warns_json TEXT,
        attempts INTEGER, elapsed_s REAL, status TEXT DEFAULT 'pending', review_note TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP, reviewed_at TEXT, UNIQUE (exeg_id, run_tag))""")
    if "check_json" not in [r[1] for r in conn.execute("PRAGMA table_info(exegesis_revisions)")]:
        conn.execute("ALTER TABLE exegesis_revisions ADD COLUMN check_json TEXT")  # what the proofreader still objects to
    conn.commit()


# These English words are flagged only when a verse the note cites has the root: elsewhere they are ordinary English.
NEEDS_ROOT = {"salah": {"Slw"}, "endure": {"Sbr"}, "banish": {"lEn"}, "din": {"dyn"}, "turn_back": {"twb"}, "torment": {"E*b"},
              "raising": {"bEv", "n$r", "qwm"}, "submit": {"slm"}}
_ROOTS: dict[tuple[int, int], set[str]] = {}


def load(conn, tag: str):
    """(staged verse texts, all notes)"""
    if not _ROOTS:
        for a, b, root in conn.execute("SELECT DISTINCT chapter, verse, root_buckwalter FROM morphology WHERE root_buckwalter IS NOT NULL"):
            _ROOTS.setdefault((a, b), set()).add(root)
    st = {(r["chapter"], r["verse"]): (r["pre_text"], r["t"]) for r in conn.execute(
        "SELECT chapter, verse, pre_text, COALESCE(final_text, draft_text) t FROM translation_revisions "
        "WHERE run_tag=? AND status IN ('approved','edited')", (tag,))}
    notes = conn.execute("SELECT id, chapter, verse, exegesis_markdown m FROM verse_exegesis "
                         "WHERE review_status='approved' AND COALESCE(hidden,0)=0 ORDER BY chapter, verse, id").fetchall()
    return st, notes


def cited(note: str, own: tuple[int, int]) -> list[tuple[int, int]]:
    out = [own]
    for a, b, e in FORMULA.findall(note):
        for v in range(int(b), min(int(e), int(b) + 4) + 1 if e else int(b) + 1):
            if (int(a), v) not in out:
                out.append((int(a), v))
    return out


def is_gloss(q: str, before: str) -> bool:
    """A gloss of the Arabic, not a quotation of the verse: it may keep its own English."""
    before = before.rstrip("“\"‘*")
    if LITERAL.search(before.rstrip("( ")):
        return True
    return len(q.split()) <= 4 and GLOSS.search(before) is not None and not any(rx.search(q) for _, rx, _ in TERMS)


def opened(q: str, para: str) -> list[int]:
    """Where the words stand as a quotation; the same words in running prose do not count."""
    at = [m.start() for m in re.finditer(re.escape(q), para)]
    return [i for i in at if i and para[i - 1] in "\"“‘'*("] or at


def flags(note: str, own: tuple[int, int], st: dict) -> tuple[list[str], list[str]]:
    """(stale quotes, replaced terms) in the note"""
    quotes, now = [], [st[k][1] for k in cited(note, own) if k in st]
    for k in cited(note, own):
        if k in st:
            for para in note.split("\n"):
                if k == own or f"{k[0]}:{k[1]}" in para:
                    quotes += [f"{q}  (now differs from {k[0]}:{k[1]})" for q in tn.stale_quotes(para, *st[k])
                               if not all(is_gloss(q, para[:i]) for i in opened(q, para))]
    quotes = [x for x in quotes if not any(tn.quoted_in(x.split("  (now differs")[0], n) for n in now)]
    terms = []
    has = set().union(*(_ROOTS.get(k, set()) for k in cited(note, own)))
    for key, rx, _ in TERMS:
        if key in NEEDS_ROOT and _ROOTS and not NEEDS_ROOT[key] & has:
            continue
        for m in rx.finditer(note):
            terms.append(f"{key}: …{note[max(0, m.start() - 35):m.end() + 35]}…".replace("\n", " "))
    return list(dict.fromkeys(quotes)), terms


def apply_swaps(note: str, swaps: list[dict]) -> tuple[str, list[str]]:
    fails, spans = [], []
    for s in swaps:
        old, new = str(s.get("old") or ""), str(s.get("new") or "")
        n = note.count(old) if old else 0
        if n != 1:
            fails.append(f"'{old[:80]}' occurs {n} times in the note; copy a longer exact piece")
            continue
        i = note.index(old)
        spans.append((i, i + len(old), new))
    spans.sort()
    for a, b in zip(spans, spans[1:]):
        if b[0] < a[1]:
            fails.append(f"two swaps overlap near '{note[b[0]:b[0] + 40]}'")
    if fails:
        return note, fails
    out, at = [], 0
    for i, j, new in spans:
        out += [note[at:i], new]
        at = j
    return "".join(out + [note[at:]]), []


EDGE = re.compile(r"^([\"“‘*(\[]*)(\w+)")
TAIL = re.compile(r"([.,;:!?]?)([\"”’*)]*)$")
KEEP_CAP = {"god", "i", "o", "lord", "satan", "hell", "he", "him", "his", "we", "us", "our", "my", "you", "your", "moses", "jesus",
            "abraham", "noah", "pharaoh", "mary", "allah", "adam", "joseph", "david", "solomon", "lot", "messenger", "all"}


def tidy(note: str, s: dict) -> dict:
    """Fit a swapped-in piece to its place: the note's own end punctuation and first capital, no brackets in prose."""
    old, new = str(s.get("old") or ""), str(s.get("new") or "")
    if note.count(old) != 1 or not old or not new:
        return s
    before = note[:note.index(old)]
    a, b = TAIL.search(old), TAIL.search(new)
    if a.group(2) and a.group(2) == b.group(2) and a.group(1) != b.group(1) and b.group(1) not in ("!", "?") and a.group(1) not in ("!", "?"):
        new = new[:b.start()] + a.group(1) + b.group(2)
    a, b = EDGE.match(old), EDGE.match(new)
    if a and b and a.group(2)[0].islower() and b.group(2)[0].isupper() and b.group(2).lower() not in KEEP_CAP:
        new = new[:b.start(2)] + b.group(2)[0].lower() + new[b.start(2) + 1:]
    elif a and b and a.group(2)[0].isupper() and b.group(2)[0].islower() and not TRANSLIT.match(b.group(2)):
        new = new[:b.start(2)] + b.group(2)[0].upper() + new[b.start(2) + 1:]
    line = before.split("\n")[-1]
    inside = line.count("“") > line.count("”") or line.count('"') % 2 == 1
    if not inside and not re.search(r"[\"“”]", new):
        new = re.sub(r"\[(from mercy|the truth|with God|with Him|from God’s command|from His command)\]", r"\1", new)
    return italics(note, {**s, "new": new})


KEPT_WORDS = re.compile(r"(?<![\w*])(ṣalāh|ṣalawāt|zakāh|dīn|ribā|ḥanīf|ṣalli|ṣallū|muṣallīn)(?![\w*])")


def italics(note: str, s: dict) -> dict:
    """Words kept in Arabic are set in italics, unless the piece already stands inside italics."""
    if note.count(s["old"]) != 1:
        return s
    line, new = note[:note.index(s["old"])].split("\n")[-1], s["new"]
    # *you have a *dīn* of wishes*: no italics inside italics
    new = re.sub(r"(?<!\*)\*(%s)\*(?!\*)" % KEPT_WORDS.pattern.split("(", 2)[2].split(")")[0], lambda m: m.group(1)
                 if (line + new[:m.start()]).replace("**", "").count("*") % 2 else m.group(0), new)

    def fix(m):
        return m.group(0) if (line + new[:m.start()]).replace("**", "").count("*") % 2 else f"*{m.group(0)}*"
    return {**s, "new": KEPT_WORDS.sub(fix, new)}


def gate(old: str, new: str, own: tuple[int, int], st: dict) -> tuple[list[str], list[str]]:
    fails, warns = [], []
    if sorted(FORMULA.findall(old)) != sorted(FORMULA.findall(new)):
        fails.append("the verse references changed")
    if sorted(tn.ARABIC.findall(old)) != sorted(tn.ARABIC.findall(new)):
        fails.append("Arabic words changed")
    lost = set(TRANSLIT.findall(old)) - set(TRANSLIT.findall(new))
    if lost:
        fails.append(f"transliterated words lost: {sorted(lost)[:6]}")
    for ch in ("**", "*", "“", "”"):
        # “ and ” are compared with each other below: dropping a whole pair is fine
        if ("*" in ch and new.count(ch) % 2 != old.count(ch) % 2) or abs(new.count(ch) - old.count(ch)) > 6 + 2 * len(KEPT_WORDS.findall(new.replace("*", ""))):
            fails.append(f"markup or quotation marks out of balance: {ch}")
    if new.count("“") - new.count("”") != old.count("“") - old.count("”"):
        fails.append("quotation marks out of balance")
    q, t = flags(new, own, st)
    if q:
        fails.append(f"still quotes the old wording: {q[:4]}")
    if t:
        warns.append(f"old terms still there: {t[:8]}")
    was = {tn.norm(x) for x in tn.quotes_in(old)}
    bare = lambda x: re.sub(r"^[*\s]*(?:and|but|so|then|for)\b", "", x, flags=re.I)
    odd = [x for x in tn.quotes_in(new) if len(tn.norm(x).split()) > 2 and tn.norm(x) not in was
           and not any(tn.quoted_in(bare(x), st[k][1]) for k in cited(new, own) if k in st)]
    if odd:
        warns.append(f"new quotes that are not the wording of a cited verse: {odd[:6]}")
    m = tn.HISTORY.search(new)
    if m and not tn.HISTORY.search(old):
        fails.append(f"talks about the revision: '{m.group(0)}'")
    if abs(len(new) - len(old)) > 0.2 * len(old) + 60:
        fails.append("the note changed too much in length")
    return fails, warns


CLAIMS = os.path.join(tr.HERE, "eval", "translation_runs", "exegesis-claims.json")   # notes handed to Claude agents


def claims() -> set[int]:
    return set(json.load(open(CLAIMS))) if os.path.exists(CLAIMS) else set()


def settled(conn, tag: str, exeg_id: int, markdown: str) -> bool:
    """A draft of this very text is there already: reviewed, or waiting for review."""
    have = conn.execute("SELECT old_markdown, status, prompt_version FROM exegesis_revisions WHERE exeg_id=? AND run_tag=?",
                        (exeg_id, tag)).fetchone()
    return bool(have and have[0] == markdown and (have[1] != "pending" or have[2] == PROMPT_VERSION))


def verse_lines(conn, note: str, own: tuple[int, int], st: dict) -> list[str]:
    out = []
    for k in cited(note, own)[:14]:
        row = conn.execute("SELECT text_uthmani FROM verses WHERE chapter=? AND verse=?", k).fetchone()
        if row:
            en = st[k][1] if k in st else tr.to_god(tr.current_text(conn, *k))
            out.append(f"{k[0]}:{k[1]} {en}" + (f"\n   ({row[0]})" if k == own else ""))
    return out


def draft(args):
    conn = sqlite3.connect(args.db, timeout=60)
    conn.row_factory = sqlite3.Row
    ensure_table(conn)
    st, notes = load(conn, args.tag)
    todo = []
    for r in notes:
        own = (r["chapter"], r["verse"])
        ref = f"{own[0]}:{own[1]}"
        if args.refs and ref not in args.refs:
            continue
        q, t = flags(r["m"], own, st)
        if not q and (args.scope == "quotes" or not t):
            continue
        if settled(conn, args.tag, r["id"], r["m"]) and not args.force:
            continue
        verses = verse_lines(conn, r["m"], own, st)
        keys = {x.split(":")[0] for x in t}
        rules = [f"- {g}" for key, _, g in TERMS if key in keys]
        user = (f"NOTE ON {ref}:\n{r['m']}\n\nCURRENT ENGLISH OF THE VERSES IT CITES:\n" + "\n".join(verses)
                + "\n\nFLAGGED QUOTES (old wording of a verse):\n" + ("\n".join(f"- {x}" for x in q) or "- none")
                + "\n\nFLAGGED WORDS (old renderings):\n" + ("\n".join(f"- {x}" for x in t) or "- none")
                + ("\n\nHOW THE TRANSLATION NOW PUTS THEM:\n" + "\n".join(rules) if rules else ""))
        todo.append((r, own, q, t, user))
    todo = todo[:args.limit] if args.limit else todo

    def work(job):
        r, own, q, t, user = job
        ro = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True, timeout=60)
        ro.row_factory = sqlite3.Row
        msgs = [{"role": "system", "content": SYSTEM.format(reasoning=args.reasoning)}, {"role": "user", "content": user}]
        t0, best, n, proofed = time.time(), None, 0, False
        if not args.force and (r["id"] in claims() or settled(ro, args.tag, r["id"], r["m"])):
            return job, "taken", 0, 0.0
        while n < 4:
            n += 1
            for wait in (30, 60, 120, 240, 0):  # the server reloads after a crash; not a failed attempt
                try:
                    content, _ = tr.call_model(args.model, msgs)
                    break
                except Exception as ex:
                    print(f"  model error on {own[0]}:{own[1]}, retry in {wait}s: {ex}", flush=True)
                    time.sleep(wait)
            else:
                return job, best, n, time.time() - t0
            js = tr.parse_json(content) or {}
            swaps = [s for s in js.get("swaps") or [] if isinstance(s, dict) and s.get("old") != s.get("new")]
            swaps = [tidy(r["m"], s) for s in swaps]
            new, fails = apply_swaps(r["m"], swaps)
            warns, notes = [], None
            if not fails:
                fails, warns = gate(r["m"], new, own, st)
            if not fails:
                notes = proofread(args.model, ro, r["m"], own, swaps, st)
            # fewer failed checks first, then fewer objections
            if best is None or (len(fails), len(notes or [])) < (len(best[2]), len(best[5] or [])):
                best = (js, new, fails, warns, swaps, notes)
            if not fails and (not notes or proofed):
                break
            if fails:
                ask = "These checks failed:\n- " + "\n- ".join(fails) + "\nFix exactly these"
            else:
                proofed = True
                ask = ("A proofreader objects to these swaps:\n- " + "\n- ".join(
                    f"\"{f['old'][:200]}\": {f.get('why')} Suggested: {f.get('fix') or '-'}" for f in notes)
                    + "\nChange the swap where the objection is right, and keep it where it is not. Keep all the other swaps")
            msgs = msgs[:2] + [{"role": "assistant", "content": content[:6000] or "(no answer)"},
                               {"role": "user", "content": ask + " and return the whole JSON again."}]
        return job, best, n, time.time() - t0

    with concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
        for i, fut in enumerate(concurrent.futures.as_completed([pool.submit(work, j) for j in todo]), 1):
            (r, own, q, t, _), best, n, el = fut.result()
            if best == "taken" or (not args.force and settled(conn, args.tag, r["id"], r["m"])):
                continue
            if best is None:
                print(f"[{i}/{len(todo)}] {own[0]}:{own[1]} not drafted: the model server did not answer", flush=True)
                continue
            js, new, fails, warns, swaps, notes_ = best
            conn.execute("INSERT OR REPLACE INTO exegesis_revisions (exeg_id, chapter, verse, run_tag, model, prompt_version, "
                         "old_markdown, flags_json, swaps_json, new_markdown, kept_json, concern, gate_fails_json, "
                         "gate_warns_json, attempts, elapsed_s, check_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                         (r["id"], *own, args.tag, args.model, PROMPT_VERSION, r["m"],
                          json.dumps({"quotes": q, "terms": t}, ensure_ascii=False), json.dumps(swaps, ensure_ascii=False),
                          new, json.dumps(js.get("kept") or [], ensure_ascii=False), str(js.get("concern") or ""),
                          json.dumps(fails, ensure_ascii=False), json.dumps(warns, ensure_ascii=False), n, round(el, 1), None if notes_ is None else json.dumps(notes_, ensure_ascii=False)))
            conn.commit()
            print(f"[{i}/{len(todo)}] {own[0]}:{own[1]} {el:.0f}s attempts={n} swaps={len(swaps)} pass={not fails} objections={len(notes_ or [])}", flush=True)


def packet(args):
    """Hand notes to Claude agents, from the end of the Qur'an backwards: work files that fit one screen of output each."""
    conn = sqlite3.connect(args.db, timeout=60)
    conn.row_factory = sqlite3.Row
    st, notes = load(conn, args.tag)
    mine, files, cur, size, ids = claims(), [], [], 0, []
    os.makedirs(args.out, exist_ok=True)
    num = 1 + max([int(m.group(1)) for f in os.listdir(args.out) if (m := re.match(r"p(\d+)\.txt$", f))] or [0])

    def close():
        nonlocal num, cur, size
        if cur:
            path = os.path.join(args.out, f"p{num:03d}.txt")
            open(path, "w", encoding="utf-8").write("\n\n".join(cur))
            files.append((path, len(cur)))
            num, cur, size = num + 1, [], 0

    for r in reversed(notes):
        own = (r["chapter"], r["verse"])
        if r["id"] in mine or settled(conn, args.tag, r["id"], r["m"]):
            continue
        q, t = flags(r["m"], own, st)
        if not q and not t:
            continue
        text = (f"######## id {r['id']} — NOTE ON {own[0]}:{own[1]}\n{r['m'].strip()}\n\n-- CURRENT ENGLISH\n" + "\n".join(verse_lines(conn, r["m"], own, st))
                + "\n-- FLAGGED QUOTES\n" + ("\n".join(f"- {x}" for x in q) or "- none")
                + "\n-- FLAGGED WORDS\n" + ("\n".join(f"- {x}" for x in t) or "- none"))
        if size + len(text) > args.chars:
            close()
            if len(files) >= args.files:
                break
        cur.append(text)
        size += len(text)
        ids.append(r["id"])
    if len(files) < args.files:
        close()
    json.dump(sorted(mine | set(ids)), open(CLAIMS, "w"))
    for path, n in files:
        print(path, n)


def sentence(new: str, i: int, j: int) -> str:
    """The sentence that holds new[i:j]."""
    a = max([0] + [m.end() for m in re.finditer(r"[.?!][”\"*)]*\s+|\n+", new[:i])])
    m = re.search(r"[.?!][”\"*)]*(?=\s|$)|\n", new[j:])
    return new[a:j + m.end() if m else len(new)].strip().replace("\n", " ")


def take(args):
    """[{"id": exeg_id, "swaps": [{"old","new"}], "kept": [], "concern": ""}] written by an agent: check, show, save as pending."""
    conn = sqlite3.connect(args.db, timeout=60)
    conn.row_factory = sqlite3.Row
    st, notes = load(conn, args.tag)
    byid, saved, bad = {r["id"]: r for r in notes}, 0, 0
    for it in json.load(open(args.file, encoding="utf-8")):
        r = byid.get(it["id"])
        if not r or it["id"] not in claims():
            print(f"!! {it['id']}: not one of the notes handed out")
            bad += 1
            continue
        own = (r["chapter"], r["verse"])
        swaps = [tidy(r["m"], s) for s in it.get("swaps") or [] if s.get("old") != s.get("new")]
        new, fails = apply_swaps(r["m"], swaps)
        warns = []
        if not fails:
            fails, warns = gate(r["m"], new, own, st)
        print(f"### {own[0]}:{own[1]} (id {r['id']}) {'FAIL ' + str(fails) if fails else 'ok'}")
        for w in warns:
            print("  warning:", w)
        if args.check and not (fails and new == r["m"]):
            seen = []
            for s in swaps:
                at = new.find(s["new"])
                x = sentence(new, at, at + len(s["new"])) if at >= 0 else s["new"]
                if x not in seen:
                    seen.append(x)
            for x in seen:
                print("  >", x)
        if fails and not it.get("leave_for_review"):
            bad += 1
            continue
        if args.check:
            continue
        have = conn.execute("SELECT status FROM exegesis_revisions WHERE exeg_id=? AND run_tag=?", (r["id"], args.tag)).fetchone()
        if have and have[0] != "pending":
            print("  already reviewed; not saved")
            continue
        q, t = flags(r["m"], own, st)
        conn.execute("INSERT OR REPLACE INTO exegesis_revisions (exeg_id, chapter, verse, run_tag, model, prompt_version, old_markdown, "
                     "flags_json, swaps_json, new_markdown, kept_json, concern, gate_fails_json, gate_warns_json, attempts, check_json) "
                     "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,'[]')",
                     (r["id"], *own, args.tag, args.by, PROMPT_VERSION, r["m"], json.dumps({"quotes": q, "terms": t}, ensure_ascii=False),
                      json.dumps(swaps, ensure_ascii=False), new, json.dumps(it.get("kept") or [], ensure_ascii=False),
                      str(it.get("concern") or ""), json.dumps(fails, ensure_ascii=False), json.dumps(warns, ensure_ascii=False)))
        conn.commit()
        saved += 1
    print(f"{'checked, nothing saved' if args.check else f'saved {saved}'}; to fix {bad}")


def show(args):
    """The pending drafts of some answer files, for the agent that reviews them: each change, and the sentence it stands in now."""
    conn = sqlite3.connect(args.db, timeout=60)
    conn.row_factory = sqlite3.Row
    st, _ = load(conn, args.tag)
    for path in args.files:
        for it in json.load(open(path, encoding="utf-8")):
            r = conn.execute("SELECT * FROM exegesis_revisions WHERE run_tag=? AND exeg_id=? AND status='pending'", (args.tag, it["id"])).fetchone()
            if not r:
                continue
            swaps, new = json.loads(r["swaps_json"] or "[]"), r["new_markdown"]
            print(f"### {r['chapter']}:{r['verse']} (id {r['exeg_id']})" + ("" if swaps else "  no changes"))
            last = None
            for s in sorted(swaps, key=lambda s: r["old_markdown"].find(s["old"])):
                i = new.find(s["new"])
                x = sentence(new, i, i + len(s["new"]))
                print(f"  - {s['old']}\n  + {s['new']}" + (f"\n    > {x}" if x != last else ""))
                last = x
            for x in json.loads(r["gate_fails_json"] or "[]") + json.loads(r["gate_warns_json"] or "[]"):
                print("  !", x[:400])
            if r["concern"]:
                print("  concern:", r["concern"])


def lookup(args):
    """Staged English of verses (6:12), or a note's full new text (id)."""
    conn = sqlite3.connect(args.db, timeout=60)
    conn.row_factory = sqlite3.Row
    st, _ = load(conn, args.tag)
    for x in args.refs:
        if ":" in x:
            k = tuple(map(int, x.split(":")))
            print(x, st[k][1] if k in st else tr.to_god(tr.current_text(conn, *k)))
        else:
            r = conn.execute("SELECT new_markdown FROM exegesis_revisions WHERE run_tag=? AND exeg_id=?", (args.tag, x)).fetchone()
            print(f"id {x}: {r[0] if r else 'no draft'}")


CHECK = """Reasoning strength: 4.

You proofread a teaching note on the Qur'an after some of its phrases were swapped. You get the current English of the verses it cites, the note as it reads now with every swapped-in phrase between ⟦ and ⟧ and numbered, and the phrase each one replaced.

Report a swap ONLY if a reader would stumble or be misled. The faults to look for:
- "grammar": the sentence around the swap is no longer good English, or a word is doubled or missing. Read the whole sentence aloud with the swap in it.
- "quote": the swap is presented as a verse's words, but it does not agree with the current English of that verse. Leaving words out, and a changed first letter, are fine.
- "argument": the note goes on to make a point about the old word (its sound, its shape, its everyday sense), and the point no longer fits the new one.
- "wrong_word": the new word stands for another Arabic word than the one the note is talking about (for example ṣalāh where the note means a plea to God, or satans where it means Satan).
- "leftover": the same term is still called by its old name nearby, so the note now uses two names for one thing.

These are NOT faults: "those who trust", "cover over the truth", "the later life", "turn back", "sound deeds", "the Day of Standing", "banishment" and other settled words of this translation; a word in italics or Arabic; a freer wording that still agrees.

Most swaps are sound. Return JSON only: {"flags": [{"n": 2, "kind": "grammar", "why": "<one short sentence>", "fix": "<what should stand between the marks instead, or empty>"}]}. Return {"flags": []} when nothing is at fault."""


def marked(note: str, swaps: list[dict]) -> str:
    """The note after the swaps, each new phrase numbered between ⟦ ⟧."""
    spans = sorted((note.index(s["old"]), s) for s in swaps if note.count(s["old"]) == 1)
    out, at = [], 0
    for n, (i, s) in enumerate(spans, 1):
        out += [note[at:i], f"⟦{n}: {s['new']}⟧"]
        at = i + len(s["old"])
    return "".join(out + [note[at:]])


def proofread(model: str, conn, note: str, own: tuple[int, int], swaps: list[dict], st: dict) -> list[dict] | None:
    swaps = sorted((s for s in swaps if note.count(s["old"]) == 1), key=lambda s: note.index(s["old"]))
    if not swaps:
        return []
    verses = [f"{k[0]}:{k[1]} {st[k][1] if k in st else tr.to_god(tr.current_text(conn, *k))}" for k in cited(note, own)[:14]
              if conn.execute("SELECT 1 FROM verses WHERE chapter=? AND verse=?", k).fetchone()]
    user = (f"CURRENT ENGLISH OF THE VERSES:\n" + "\n".join(verses) + f"\n\nNOTE ON {own[0]}:{own[1]} AS IT READS NOW:\n"
            + marked(note, swaps) + "\n\nWHAT EACH SWAP REPLACED:\n" + "\n".join(f"{n}: {s['old']}" for n, s in enumerate(swaps, 1)))
    for wait in (30, 60, 120, 240, 0):
        try:
            content, _ = tr.call_model(model, [{"role": "system", "content": CHECK}, {"role": "user", "content": user}])
        except Exception as ex:
            print(f"  model error on {own[0]}:{own[1]}, retry in {wait}s: {ex}", flush=True)
            time.sleep(wait)
            continue
        js = tr.parse_json(content)
        if js is not None:
            return [{**f, "old": swaps[int(f["n"]) - 1]["old"]} for f in js.get("flags") or []
                    if str(f.get("n", "")).isdigit() and 0 < int(f["n"]) <= len(swaps)]
    return None


def find(args):
    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    st, notes = load(conn, args.tag)
    q = t = both = 0
    for r in notes:
        a, b = flags(r["m"], (r["chapter"], r["verse"]), st)
        q += bool(a)
        t += bool(b)
        both += bool(a or b)
    print(f"{len(notes)} notes; {q} quote old wording, {t} use a replaced term, {both} in all")


def queue(args):
    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    for r in conn.execute("SELECT * FROM exegesis_revisions WHERE run_tag=? AND status='pending' "
                          "ORDER BY chapter, verse, exeg_id LIMIT ?", (args.tag, args.limit)):
        print(f"### {r['chapter']}:{r['verse']} (id {r['exeg_id']})")
        old = r["old_markdown"]
        for s in json.loads(r["swaps_json"] or "[]"):
            i = old.find(s["old"])
            pre, post = old[max(0, i - 60):i].replace("\n", " "), old[i + len(s["old"]):i + len(s["old"]) + 50].replace("\n", " ")
            print(f"  …{pre}[-{s['old']}-]{{+{s['new']}+}}{post}…")
        for lab, val in (("KEPT", json.loads(r["kept_json"] or "[]")), ("CONCERN", r["concern"]),
                         ("FAIL", json.loads(r["gate_fails_json"] or "[]")), ("LEFT", json.loads(r["gate_warns_json"] or "[]"))):
            if val:
                print(f"  {lab}: {val}")
    print("pending:", conn.execute("SELECT count(*) FROM exegesis_revisions WHERE run_tag=? AND status='pending'",
                                   (args.tag,)).fetchone()[0])


SHOWN = os.path.join(tr.HERE, "eval", "translation_runs", "exegesis-shown.json")
RISKY = {"salah", "zakah", "din", "turn_back", "endure", "banish", "torment", "raising", "wary", "break_away", "submit", "devils", "people", "partners"}


def whole(q: str, old: str, texts: list[str]) -> bool:
    """q is current wording of a cited verse, and starts and ends where a clause does (or with the word it started with before)."""
    a, was = tn.norm(q), tn.norm(old).split()
    for x in texts:
        if tn.quoted_in(q, x):
            clauses = [tn.norm(c) for c in re.split(r"[.,;:!?“”‘]\s*|\s—\s", x)]
            starts = any(c.startswith(" ".join(a.split()[:2])) for c in clauses) or (was and a.split()[0] == was[0])
            return bool(starts) and 0.5 < len(a.split()) / max(1, len(was)) < 2
    return False


def reasons(r, st: dict) -> list[str]:
    """Why this draft has to be read by the reviewer. Empty: every swap is a verse's own current wording or a plain
    term, all checks passed, and the proofreader had no objection."""
    out, own = [], (r["chapter"], r["verse"])
    for lab, col in (("fail", "gate_fails_json"), ("warn", "gate_warns_json")):
        out += [f"{lab}: {x}" for x in json.loads(r[col] or "[]")]
    if r["check_json"] is None:
        out.append("not proofread")
    out += [f"objection ({f.get('kind')}) to '{f['old'][:60]}': {f.get('why')} FIX: {f.get('fix')}" for f in json.loads(r["check_json"] or "[]")]
    if len((r["concern"] or "").split()) > 2 and not re.match(r"(none|empty|no concern)", r["concern"].strip(), re.I):
        out.append(f"concern: {r['concern']}")
    texts = [st[k][1] for k in cited(r["old_markdown"], own) if k in st]
    for s in json.loads(r["swaps_json"] or "[]"):
        quotes = tn.quotes_in(s["new"]) or ([s["new"]] if len(tn.norm(s["new"]).split()) > 2 else [])
        if quotes and all(whole(q, s["old"], texts) for q in quotes):
            continue
        keys = {k for k, rx, _ in TERMS if rx.search(s["old"])}
        if keys and not keys & RISKY and len(s["old"].split()) <= 6 and not re.search(r"faithful|the faith\b|believers?['’]|\bbeliever\b|opposed", s["old"], re.I):
            continue
        out.append("read")
    return out


def show_note(r, why: list[str]) -> None:
    print(f"### {r['chapter']}:{r['verse']} (id {r['exeg_id']})")
    old = r["old_markdown"]
    for s in json.loads(r["swaps_json"] or "[]"):
        i = old.find(s["old"])
        print(f"  …{old[max(0, i - 60):i]}[-{s['old']}-]{{+{s['new']}+}}{old[i + len(s['old']):i + len(s['old']) + 45]}…".replace("\n", " "))
    if json.loads(r["kept_json"] or "[]"):
        print("  KEPT", "; ".join(str(x)[:110] for x in json.loads(r["kept_json"])))
    for w in why:
        if w != "read":
            print("  !", w[:420])


def review(args):
    """Show the drafts that need reading, and one in ten of the others. `verdict --rest` then settles what was shown;
    `verdict --auto` settles the plain ones."""
    conn = sqlite3.connect(args.db, timeout=60)
    conn.row_factory = sqlite3.Row
    st, _ = load(conn, args.tag)
    rows = conn.execute("SELECT * FROM exegesis_revisions WHERE run_tag=? AND status='pending' AND prompt_version=? AND model LIKE ? "
                        "ORDER BY chapter, verse, exeg_id", (args.tag, PROMPT_VERSION, f"%{args.only}%")).fetchall()
    todo, plain = [], []
    for r in rows:
        why = reasons(r, st)
        (todo if why else plain).append((r, why))
    pick = todo[:args.limit] + (plain if args.plain else [x for x in plain if x[0]["exeg_id"] % 4 == 0][:max(5, args.limit // 4)])
    for r, why in pick:
        show_note(r, why or ["(sample of the plain ones)"])
    json.dump([r["exeg_id"] for r, _ in pick], open(SHOWN, "w"))
    print(f"shown {len(pick)}; still to read {max(0, len(todo) - args.limit)}; plain {len(plain)}")


def verdict(args):
    """[{"id": exeg_id, "status": "approved|edited|rejected", "swaps": [...replaces all swaps...], "note": "why"}]"""
    conn = sqlite3.connect(args.db, timeout=60)
    conn.row_factory = sqlite3.Row
    st, _ = load(conn, args.tag)
    done = bad = 0
    items = json.load(open(args.file, encoding="utf-8")) if args.file else []
    named = {it["id"] for it in items}
    if args.rest:   # the drafts shown by the last `review` that the file does not name
        open_ = {r[0] for r in conn.execute("SELECT exeg_id FROM exegesis_revisions WHERE run_tag=? AND status='pending'", (args.tag,))}
        items += [{"id": i, "status": "approved"} for i in json.load(open(SHOWN)) if i in open_ - named]   # never one already settled
    for path in args.approve:   # the drafts of an answer file that the verdict file does not name
        items += [{"id": x["id"], "status": "approved", "note": "read by the reviewing agent"} for x in json.load(open(path, encoding="utf-8"))
                  if x["id"] not in named and conn.execute("SELECT 1 FROM exegesis_revisions WHERE run_tag=? AND exeg_id=? AND status='pending'",
                                                           (args.tag, x["id"])).fetchone()]
    if args.auto:
        shown = set(json.load(open(SHOWN))) if os.path.exists(SHOWN) else set()
        items += [{"id": r["exeg_id"], "status": "approved", "note": "plain swaps, proofread"} for r in conn.execute(
            "SELECT * FROM exegesis_revisions WHERE run_tag=? AND status='pending' AND prompt_version=? AND model LIKE ?", (args.tag, PROMPT_VERSION, f"%{args.only}%"))
            if r["exeg_id"] not in named | shown and not reasons(r, st)]
    for it in items:
        r = conn.execute("SELECT * FROM exegesis_revisions WHERE run_tag=? AND exeg_id=?", (args.tag, it["id"])).fetchone()
        if not r:
            print(f"!! {it['id']}: no draft")
            bad += 1
            continue
        fails, swaps, new = [], json.loads(r["swaps_json"] or "[]"), None
        if it["status"] != "rejected":
            swaps = it.get("swaps", swaps)
            for old, new in (it.get("change") or {}).items():   # {"start of the old text": "new text"}, None drops the swap
                hit = [s for s in swaps if s["old"].startswith(old)]
                if len(hit) != 1:
                    fails.append(f"'{old[:50]}' names {len(hit)} swaps")
                elif new is None:
                    swaps = [s for s in swaps if s is not hit[0]]
                else:
                    hit[0]["new"] = new
            swaps = swaps + [{"old": o, "new": n} for o, n in (it.get("add") or {}).items()]
            swaps = [italics(r["old_markdown"], s) for s in swaps]
            live = conn.execute("SELECT exegesis_markdown FROM verse_exegesis WHERE id=?", (it["id"],)).fetchone()[0]
            if live != r["old_markdown"]:
                fails = ["the note itself has changed since this draft"]
            else:
                new, bad_swaps = apply_swaps(live, swaps)
                fails += bad_swaps
                fails = fails or gate(live, new, (r["chapter"], r["verse"]), st)[0]
        if fails:
            print(f"!! {r['chapter']}:{r['verse']} ({it['id']}): {fails}; not saved")
            bad += 1
            continue
        conn.execute("UPDATE exegesis_revisions SET status=?, swaps_json=?, new_markdown=COALESCE(?, new_markdown), "
                     "review_note=?, reviewed_at=CURRENT_TIMESTAMP WHERE id=?",
                     (it["status"], json.dumps(swaps, ensure_ascii=False), new, it.get("note", ""), r["id"]))
        done += 1
    conn.commit()
    print(f"saved {done}, problems {bad}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=os.environ.get("QURAN_DB", os.path.join(tr.HERE, "data", "quran.db")))
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("find", find), ("draft", draft), ("queue", queue), ("review", review), ("verdict", verdict),
                     ("packet", packet), ("take", take), ("show", show), ("lookup", lookup)):
        p = sub.add_parser(name)
        p.add_argument("--tag", required=True)
        p.set_defaults(func=fn)
        if name == "draft":
            p.add_argument("refs", nargs="*")
            p.add_argument("--model", required=True)
            p.add_argument("--scope", choices=("quotes", "all"), default="quotes",
                           help="quotes: only notes that quote changed wording; all: also notes that only use a replaced term")
            p.add_argument("--reasoning", type=int, default=6)
            p.add_argument("--limit", type=int, default=0)
            p.add_argument("--workers", type=int, default=1)
            p.add_argument("--force", action="store_true")
        if name == "packet":
            p.add_argument("--files", type=int, default=4)
            p.add_argument("--chars", type=int, default=27000)
            p.add_argument("--out", required=True)
        if name == "take":
            p.add_argument("--file", required=True)
            p.add_argument("--by", default="claude-agent")
            p.add_argument("--check", action="store_true", help="show the checks and the new sentences, save nothing")
        if name in ("review", "verdict"):
            p.add_argument("--only", default="", help="only drafts by a model whose name contains this")
        if name in ("queue", "review"):
            p.add_argument("--limit", type=int, default=25)
            p.add_argument("--plain", action="store_true", help="show every plain draft too, not a sample")
        if name == "show":
            p.add_argument("files", nargs="+")
        if name == "lookup":
            p.add_argument("refs", nargs="+")
        if name == "verdict":
            p.add_argument("--approve", nargs="*", default=[], help="answer files whose other drafts are approved")
            p.add_argument("--file")
            p.add_argument("--rest", action="store_true")
            p.add_argument("--auto", action="store_true")
    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
