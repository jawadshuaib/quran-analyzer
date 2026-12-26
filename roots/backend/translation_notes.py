#!/usr/bin/env python3
"""Bring the translation notes (departure_notes) in line with the staged verse text.

A note argues for the wording of its verse. When translation_revise.py stages a new
wording, the paragraphs that quote the old one are rewritten here; every other
paragraph stays word for word (apart from Allah -> God). Drafts go to the staging
table translation_note_revisions and are reviewed there. Nothing here writes to
ai_translations.

  python3 translation_notes.py find   --tag batch1                 # what is stale
  python3 translation_notes.py draft  --tag batch1 --model muse-glimmer-1.5-30b-mlx [refs...]
  python3 translation_notes.py carry  --tag batch1                 # reviewed paragraphs that still fit a verse changed since
  python3 translation_notes.py whole  --tag batch1 --model muse-glimmer-1.5-30b-mlx [refs...]   # one call per note
  python3 translation_notes.py check  --tag batch1 --model qwen3.8-27b-mlx --out FILE   # a second model reads the drafts
  python3 translation_notes.py queue  --tag batch1 --limit 25
  python3 translation_notes.py verdict --tag batch1 --file verdicts.json
  python3 translation_notes.py show   --tag batch1 14:20           # the assembled note
  python3 translation_notes.py stats  --tag batch1
  python3 translation_notes.py cross  --tag batch1                 # other verses quoted in their old wording
"""
import argparse
import concurrent.futures
import difflib
import json
import os
import re
import sqlite3
import threading
import time

import translation_revise as tr

PROMPT_VERSION = "n6"
ARABIC = re.compile(r"[\u0600-\u06FF]+")
REF = re.compile(r"\b\d{1,3}:\d{1,3}\b")
# Each opening mark has its own closing one; the ’ in “God’s might” does not end a quotation.
_QUOTE = re.compile(r"“([^”“]{3,160})”|\"([^\"]{3,160})\"|‘((?:[^’‘]|’(?=\w)){3,160})’(?!\w)")
BULLET = re.compile(r"^(\s*(?:[-•*–—]\s+|\d+[.)]\s+)?)(.*)$", re.S)
HISTORY = re.compile(r"\b(previous(ly)?|formerly|revised|(old|earlier|current|new) (translation|rendering|wording|version)"
                     r"|now (rendered|reads|translated)|glossary|owner|house rule)\b", re.I)
FILLER = re.compile(r"\b(in(to)? plain English|plain English|puts? (it|that|this|the [\w ]{3,30}) plainly)\b", re.I)
PAREN_REF = re.compile(r"\s*\((?:[^()]*?\b\d{1,3}:\d{1,3}\b[^()]*)\)")
POST_QURANIC = re.compile(r"\b(allah|hadith\w*|sunnah|tafs[iī]r\w*|halal|haram)\b", re.I)


def norm(s: str) -> str:
    s = re.sub(r"[-\u2010\u2011/–—]", " ", tr.to_god(s or "").lower())
    return " ".join(re.sub(r"[^\w\s…]", "", s).split())


def quotes_in(text: str) -> list[str]:
    return [next(g for g in m.groups() if g) for m in _QUOTE.finditer(text)]


def quoted_in(quote: str, text: str) -> bool:
    """Is this quotation (with … for gaps) wording of this verse text?"""
    parts = [p.strip() for p in re.split(r"…|\.\.\.", quote) if norm(p)]
    if not parts:
        return False
    return re.search(r"\b" + r"\b.*?\b".join(re.escape(norm(p)) for p in parts) + r"\b", norm(text)) is not None


def stale_quotes(para: str, old: str, new: str) -> list[str]:
    return [q for q in quotes_in(para)
            if len(norm(q)) > 3 and quoted_in(q, old) and not quoted_in(q, new)]


def staged(conn, tag: str, refs: list[str] | None = None):
    sql = ("SELECT r.chapter, r.verse, r.pre_text, COALESCE(r.final_text, r.draft_text) AS new_text, "
           "a.departure_notes AS note, v.text_uthmani AS ar FROM translation_revisions r "
           "JOIN ai_translations a ON a.config_id=? AND a.chapter=r.chapter AND a.verse=r.verse "
           "JOIN verses v ON v.chapter=r.chapter AND v.verse=r.verse "
           "WHERE r.run_tag=? AND r.status IN ('approved','edited') AND COALESCE(a.departure_notes,'')<>'' "
           "ORDER BY r.chapter, r.verse")
    want = set(refs or [])
    if want:
        # verses whose wording did not change have no revision row; when named, their notes can still be edited
        sql = ("SELECT a.chapter, a.verse, COALESCE(r.pre_text, a.revised_text, a.translation_text) AS pre_text, "
               "COALESCE(r.final_text, r.draft_text, a.revised_text, a.translation_text) AS new_text, "
               "COALESCE(a.departure_notes,'') AS note, v.text_uthmani AS ar FROM ai_translations a "
               "JOIN verses v ON v.chapter=a.chapter AND v.verse=a.verse "
               "LEFT JOIN translation_revisions r ON r.chapter=a.chapter AND r.verse=a.verse AND r.run_tag=:tag "
               "AND r.status IN ('approved','edited') "
               "WHERE a.config_id=:cfg ORDER BY a.chapter, a.verse")
    for row in conn.execute(sql, {"tag": tag, "cfg": tr.CONFIG_ID} if want else (tr.CONFIG_ID, tag)):
        if not want or f"{row['chapter']}:{row['verse']}" in want:
            yield row


def paragraphs(note: str) -> list[str]:
    return note.split("\n")


def stale_paragraphs(row) -> list[tuple[int, str, list[str]]]:
    out = []
    for i, p in enumerate(paragraphs(row["note"])):
        q = stale_quotes(p, row["pre_text"], row["new_text"])
        if q:
            out.append((i, p, q))
    return out


def ensure_table(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS translation_note_revisions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chapter INTEGER NOT NULL,
            verse INTEGER NOT NULL,
            run_tag TEXT NOT NULL,
            para_idx INTEGER NOT NULL,
            model TEXT,
            prompt_version TEXT,
            verse_text TEXT,        -- the staged verse the draft was written for
            old_para TEXT,
            stale_json TEXT,
            draft_para TEXT,
            supports INTEGER,       -- 0 = the evidence does not support the new wording
            concern TEXT,
            gate_fails_json TEXT,
            gate_warns_json TEXT,
            attempts INTEGER,
            elapsed_s REAL,
            status TEXT DEFAULT 'pending',
            final_para TEXT,
            review_note TEXT,
            reviewed_at TEXT,
            created_at TEXT DEFAULT (datetime('now')),
            UNIQUE (chapter, verse, run_tag, para_idx)
        )""")


SYSTEM = """Reasoning strength: {reasoning}.
You update ONE paragraph of a translator's note on a Qur'anic verse. The verse's English wording has changed. The paragraph still quotes and defends the old wording. Rewrite it so that it explains the NEW wording.

RULES
- Quote the new wording exactly as it stands in the NEW VERSE, in the same span the paragraph quotes now: where it quotes a phrase of the old verse, quote the whole matching phrase of the new verse (“purifying the *dīn* for Him alone”, not just “*dīn*”; “those who are wary”, not just “wary”), beginning and ending at a natural break. Never quote the old wording as our rendering.
- If the paragraph is only a heading (a quotation, perhaps the Arabic, and a colon), return only the heading with the new quotation. Add no explanation to it.
- Begin every sentence with a capital, also when it opens with a quotation (“Wary” keeps …).
- Keep everything in the paragraph that is still true: the Arabic words, the root, the verse references, the cognates, the point about context. Keep its order, format and tone.
- Where the paragraph argued for the old word, make the case for the new one, using ONLY evidence that is already in the note or given to you under EVIDENCE. Never invent a reference, a cognate, a meaning or a context.
- A root image that is no longer in the verse (a coinage such as "judgment-way" or "covering-forgiveness") belongs here: say what the root's image is, and why the verse's word follows from it. Never remark on "plain English".
- The meaning comes from the Qur'an's own usage and the root. No hadith, tafsir or later doctrine. Write "God", never "Allah". Speak of people who "trust", not "believers"; of those who "cover over the truth", not "disbelievers". You may name a usual English gloss only to say how our rendering differs from it.
- Do not mention that the translation was changed, and do not mention rulings, glossaries or an earlier version. Write as if the new wording had always stood.
- Change as little as you can. If only the quoted wording changed and the argument still holds, change the quotation and leave the rest word for word. Keep what the paragraph says of the usual English gloss ("disbeliever", "righteous") as it is.
- Short sentences. No hype. About the same length as the original paragraph, or shorter.
- The Qur'an's own usage decides the meaning. Ibn Fāris (on where a root's sense comes from) and pre-Islamic poetry (on how the word was used before the Qur'an) can support it. Use AT MOST ONE sentence from them, and only where the paragraph argues from the root for the word at issue. Most paragraphs need none. A line marked SOURCE has been checked: use it as it stands or shorter, and add nothing to it. If Ibn Fāris gives a root more than one sense, never present one of them as the only one.
- Where the choice between senses rests on context, say what in the SURROUNDING VERSES decides it, in a few words. You may cite those verses by number.
- Do not add any other verse reference that is not already in the note, and do not say more about a verse than the note does.
- Be honest about conflicts. If the paragraph, Ibn Fāris, the poetry or the root sense clearly speaks AGAINST the new wording, set "supports" to false and say exactly what conflicts in "concern". Still give your best honest rewrite.

Return JSON only: {{"paragraph": "<the rewritten paragraph>", "supports": true, "concern": ""}}"""


def plain(ar: str) -> str:
    """Arabic without vowel signs, with the alif and yāʾ forms made alike."""
    ar = re.sub(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]", "", ar)
    return re.sub(r"[ٱأإآ]", "ا", ar).replace("ى", "ي")


def paragraph_roots(conn, ch: int, v: int, para: str) -> list[tuple[str, str]]:
    """(root, lemma) of the verse's words that this paragraph discusses: by a spelled-out
    root (ك ف ر) or by the Arabic word itself."""
    words: dict[int, dict] = {}
    for pos, form, rb, ra, la in conn.execute(
            "SELECT word_pos, form_arabic, root_buckwalter, root_arabic, lemma_arabic FROM morphology "
            "WHERE chapter=? AND verse=? ORDER BY word_pos, segment", (ch, v)):
        w = words.setdefault(pos, {"form": "", "root": None})
        w["form"] += form or ""
        if rb:
            w.update(root=rb, ra=ra or "", lemma=la or "")
    text = plain(para)
    spelled = {m.replace(" ", "") for m in re.findall(r"(?<![\u0621-\u064A])[\u0621-\u064A](?: [\u0621-\u064A]){2,3}(?![\u0621-\u064A])", text)}
    tokens = {t for t in re.findall(r"[\u0621-\u064A]+", text) if len(t) > 2}
    out: dict[str, str] = {}
    for w in words.values():
        if w["root"] and w["root"] != "Alh" and (plain(w["ra"]).replace(" ", "") in spelled or plain(w["form"]) in tokens):
            out.setdefault(w["root"], w["lemma"])
    return list(out.items())


def root_evidence(conn, root: str, lemma: str) -> list[str]:
    """What the site already holds on a root: the reviewed Root Sense, Ibn Fāris on where the
    root's sense comes from, and the senses attested in pre-Islamic poetry."""
    out = []
    r = conn.execute(
        "SELECT m.passage FROM root_core_meanings m LEFT JOIN root_core_lemma_map l "
        "ON l.root_buckwalter=m.root_buckwalter AND l.sense_key=m.sense_key AND l.lemma_arabic=? "
        "WHERE m.root_buckwalter=? AND m.review_status='approved' AND m.verdict='ok' "
        "ORDER BY l.lemma_arabic IS NULL, m.sense_key LIMIT 1", (lemma, root)).fetchone()
    if r and r[0]:
        out.append(f"  Root sense: {r[0]}")
    r = conn.execute(
        "SELECT COALESCE(harmonized_en, translation_en) FROM dictionary_entries WHERE root_buckwalter=? "
        "AND dictionary_slug='ibn-faris-maqayis-al-lugha' AND review_status='approved' AND COALESCE(hidden,0)=0",
        (root,)).fetchone()
    if r and r[0]:
        # The opening states his claim; later lines may name a second or third base sense.
        text = " ".join(r[0].split())
        more = [" ".join(x.split())[:200] for x in r[0].split("\n")
                if re.search(r"\b(second|third|two|root (two|three|ii|iii)|base (sense|meaning))\b", x, re.I)
                and " ".join(x.split())[:60] not in text[:700]]
        out.append("  Ibn Fāris (Maqāyīs al-Lugha) on the root: " + text[:700]
                   + (" … Also: " + " / ".join(more[:3]) if more else ""))
    r = conn.execute("SELECT attested_senses_json FROM root_poetic_lexicon WHERE root_buckwalter=? "
                     "AND review_status='approved' AND COALESCE(hidden,0)=0", (root,)).fetchone()
    if r and r[0]:
        senses = [f"{x.get('sense')}: {x.get('gloss_en')}" for x in json.loads(r[0])[:3] if isinstance(x, dict)]
        if senses:
            out.append("  Senses attested in pre-Islamic poetry: " + "; ".join(senses)[:600])
    return out


def evidence(conn, g: dict, ch: int, v: int, para: str, brief: bool = False) -> tuple[list[str], set[str]]:
    """Reasons and sources for the words this paragraph is about. brief: only the checked lines of the
    glossary (given whole Root Sense passages, the model retells them in every paragraph)."""
    roots = paragraph_roots(conn, ch, v, para)
    named = {r for r, _ in roots}
    lines, checked = [], set()
    for e in tr.applicable_entries(g, tr.verse_lemmas(conn, ch, v), f"{ch}:{v}"):
        if named and e["root"] not in named and e["root"] != "-":
            continue
        exc = (e.get("exceptions") or {}).get(f"{ch}:{v}")
        if exc:
            lines.append(f"- {e['arabic']}: {exc}"
                         + (f"\n  SOURCE: {e['note_source']}" if e.get("note_source") and named else ""))
            checked.add(e["root"])
        elif e.get("note_reason"):
            lines.append(f"- {e['arabic']} is rendered “{e['rendering']}”. {e['note_reason']}"
                         + (f"\n  SOURCE: {e['note_source']}" if e.get("note_source") and named else ""))
            checked.add(e["root"])
    # Raw dictionary text only for words without a checked line, and without its verse
    # references: the passages sometimes say more about a verse than the verse does.
    for root, lemma in ([] if checked or brief else roots[:1]):
        found = [PAREN_REF.sub("", x) for x in root_evidence(conn, root, lemma)]
        if found:
            lines += [f"- On {lemma} (root {root}):"] + found
    near = {f"{ch}:{k}" for k in range(max(1, v - 2), v + 3)}
    return lines, near | {m for line in lines for m in REF.findall(line)}


def word_changes(old: str, new: str) -> str:
    a, b = old.split(), new.split()
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        if op != "equal":
            out.append(f"- “{' '.join(a[max(0, i1 - 1):i2 + 1])}” -> “{' '.join(b[max(0, j1 - 1):j2 + 1])}”")
    return "\n".join(out)


def clean(text: str, row, old_para: str) -> str:
    """Repairs that need no judgement: Arabic whose vowel signs came out wrong is put back as the
    note or the verse has it, circumflexes become macrons, and English is not set in italics."""
    known: dict[str, set[str]] = {}
    for w in ARABIC.findall(row["note"]) + ARABIC.findall(row["ar"]):
        known.setdefault(plain(w), set()).add(w)

    here: dict[str, set[str]] = {}
    for w in ARABIC.findall(old_para):
        here.setdefault(plain(w), set()).add(w)

    def arabic(m):
        w = m.group(0)
        # The paragraph's own spelling first: the same word can stand elsewhere in the
        # note or the verse with another case ending (5:11 has both Allāhi and Allāha).
        if here.get(plain(w)):
            forms = here[plain(w)]
            return w if w in forms else sorted(forms, key=len)[-1]
        forms = known.get(plain(w), set())
        return w if w in forms or not forms else sorted(forms, key=len)[-1]
    text = ARABIC.sub(arabic, text)
    text = re.sub(r"[âîûÂÎÛ]", lambda m: "āīūĀĪŪ"["âîûÂÎÛ".index(m.group(0))], text)
    if text.count('"') % 2 == 0:     # one style of quotation mark
        text = re.sub(r'"([^"]*)"', r"“\1”", text)
    text = re.sub(r"(?<=\w)'(?=\w)", "’", text)
    return re.sub(r"\*([^*]+)\*", lambda m: m.group(1) if quoted_in(m.group(1), row["new_text"])
                  and m.group(0) not in row["new_text"] else m.group(0), text)


def gate(old_para: str, new_para: str, row, extra_refs: set[str], by_hand: bool = False) -> tuple[list[str], list[str]]:
    fails, warns = [], []
    if not new_para.strip():
        return ["empty paragraph"], warns
    left = stale_quotes(new_para, row["pre_text"], row["new_text"])
    if left:
        fails.append(f"still quotes wording that is not in the new verse: {left}")
    if "\n" in new_para.strip():
        fails.append("must be one paragraph, without line breaks")
    a_old = set(ARABIC.findall(row["note"])) | set(ARABIC.findall(row["ar"]))
    added = [w for w in ARABIC.findall(new_para) if w not in a_old and len(w) > 1]
    if by_hand:   # the reviewer may write a word with fewer or other vowel marks than the note does
        known = {plain(w) for w in a_old}
        added = [w for w in added if plain(w) not in known]
    if added:
        fails.append(f"Arabic that is not in the note or the verse: {added}")
    refs_new, refs_old = set(REF.findall(new_para)), set(REF.findall(old_para))
    invented = refs_new - set(REF.findall(row["note"])) - extra_refs - {f"{row['chapter']}:{row['verse']}"}
    if invented:
        fails.append(f"verse references that are not in the note or the evidence: {sorted(invented)}")
    if refs_old - refs_new:
        warns.append(f"references dropped: {sorted(refs_old - refs_new)}")
    skel_new = {plain(w) for w in ARABIC.findall(new_para)}
    ar_old = [plain(w) for w in ARABIC.findall(old_para)]
    if ar_old and ar_old[0] not in skel_new:
        fails.append("the Arabic word the paragraph is about is missing")
    lost = sorted({w for w in ar_old if len(w) > 2} - skel_new)
    if lost:
        warns.append(f"Arabic words dropped, with whatever was said about them: {lost}")
    m = FILLER.search(new_para)
    if m and not FILLER.search(old_para):
        fails.append(f"remark about style: '{m.group(0)}'")
    m = POST_QURANIC.search(new_para)
    if m:
        fails.append(f"forbidden word: {m.group(0)}")
    m = re.search(r"\broot [A-Za-z$*<>&]{3}\b(?! (?:is|has|sense))", new_para)
    if m and re.search(r"[A-Z$*<>&]|root .?x", m.group(0)):
        fails.append(f"a root in keyboard letters: '{m.group(0)}'; write it in Arabic letters, as the note does")
    m = HISTORY.search(new_para)
    if m and not HISTORY.search(old_para):
        fails.append(f"talks about the revision: '{m.group(0)}'")
    if not any(quoted_in(q, row["new_text"]) for q in quotes_in(new_para) if len(norm(q)) > 2) \
            and not re.search(r"\*[^*]+\*", new_para):
        warns.append("does not quote the new verse")
    ratio = len(new_para) / max(len(old_para), 1)
    if len(new_para) > 1.35 * len(old_para) + 80 or (len(old_para) > 120 and ratio < 0.4):
        fails.append(f"length {ratio:.1f}x the original; keep it close")
    return fails, warns


def draft(args):
    conn = sqlite3.connect(args.db, timeout=60)
    conn.row_factory = sqlite3.Row
    ensure_table(conn)
    g = tr.load_glossary()
    skip = set((args.skip or "").split(",")) - {""}
    jobs = [(row, i, p, q) for row in staged(conn, args.tag, args.refs)
            if f"{row['chapter']}:{row['verse']}" not in skip
            for i, p, q in stale_paragraphs(row)]
    todo = []
    for row, i, para, quotes in jobs:
        ch, v = row["chapter"], row["verse"]
        have = conn.execute("SELECT verse_text, prompt_version, status FROM translation_note_revisions WHERE chapter=? AND verse=? "
                            "AND run_tag=? AND para_idx=?", (ch, v, args.tag, i)).fetchone()
        if have and have[0] == row["new_text"] and (have[1] == PROMPT_VERSION or have[2] != "pending") and not args.force:
            continue
        lead, body = BULLET.match(tr.to_god(para)).groups()
        ev, ev_refs = evidence(conn, g, ch, v, para)
        user = (f"VERSE {ch}:{v}\nARABIC: {row['ar']}\nOLD VERSE: {row['pre_text']}\nNEW VERSE: {row['new_text']}\n"
                f"SURROUNDING VERSES:\n{tr.surrounding(conn, ch, v)}\n"
                f"WHAT CHANGED:\n{word_changes(row['pre_text'], row['new_text'])}\n"
                f"EVIDENCE YOU MAY USE:\n" + ("\n".join(ev) or "- (only what the note itself says)") + "\n"
                f"THE WHOLE NOTE, for context only:\n{tr.to_god(row['note'])}\n\n"
                f"THE PARAGRAPH TO REWRITE (it still quotes {quotes}):\n{body}")
        todo.append((row, i, para, quotes, lead, body, ev_refs, user))

    todo = todo[:args.limit] if args.limit else todo

    def work(job):
        row, i, para, quotes, lead, body, ev_refs, user = job
        messages = [{"role": "system", "content": SYSTEM.format(reasoning=args.reasoning)},
                    {"role": "user", "content": user}]
        t0, attempts, best = time.time(), 0, None
        while attempts < 3:
            attempts += 1
            content = ""
            for wait in (30, 60, 120, 240, 0):  # the server reloads after a crash; that is not a failed attempt
                try:
                    content, _ = tr.call_model(args.model, messages)
                    break
                except Exception as ex:
                    print(f"  model error on {row['chapter']}:{row['verse']}#{i}, retry in {wait}s: {ex}", flush=True)
                    time.sleep(wait)
            else:
                return job, None, attempts, time.time() - t0  # nothing saved, so the next run picks it up
            js = tr.parse_json(content) or {}
            text = str(js.get("paragraph") or "").strip()
            text = clean(BULLET.match(text).group(2) if lead.strip() else text, row, para)
            fails, warns = gate(body, text, row, ev_refs)
            if best is None or (len(fails), len(warns)) < (len(best[2]), len(best[3])):
                best = (js, text, fails, warns)
            # Evidence that went missing is worth one more try, but never a reason to fail.
            ask = fails or ([w for w in warns if "dropped" in w] if attempts == 1 else [])
            if not ask:
                break
            messages = messages[:2] + [
                {"role": "assistant", "content": content[:6000] or "(no answer)"},
                {"role": "user", "content": "Your paragraph failed these checks:\n- " + "\n- ".join(ask)
                 + "\nFix exactly these and return the JSON again."}]
        return job, best, attempts, time.time() - t0

    with concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
        for n, fut in enumerate(concurrent.futures.as_completed([pool.submit(work, j) for j in todo]), 1):
            (row, i, para, quotes, lead, *_), best, attempts, el = fut.result()
            ch, v = row["chapter"], row["verse"]
            if best is None:
                print(f"[{n}/{len(todo)}] {ch}:{v}#{i} not drafted: the model server did not answer", flush=True)
                continue
            js, text, fails, warns = best
            conn.execute(
                "INSERT OR REPLACE INTO translation_note_revisions (chapter, verse, run_tag, para_idx, model, prompt_version, "
                "verse_text, old_para, stale_json, draft_para, supports, concern, gate_fails_json, gate_warns_json, attempts, "
                "elapsed_s) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (ch, v, args.tag, i, args.model, PROMPT_VERSION, row["new_text"], para,
                 json.dumps(quotes, ensure_ascii=False), lead + text if text else "",
                 0 if js.get("supports") is False else 1, str(js.get("concern") or ""),
                 json.dumps(fails, ensure_ascii=False), json.dumps(warns, ensure_ascii=False), attempts, round(el, 1)))
            conn.commit()
            print(f"[{n}/{len(todo)}] {ch}:{v}#{i} {el:.0f}s attempts={attempts} pass={not fails} "
                  f"supports={js.get('supports')}", flush=True)


# ----------------------------------------------------------------------------
# One call per note, for a verse that was reworded throughout
# ----------------------------------------------------------------------------

EMPTY_END = re.compile(r"[.;:”)] [“\"][^“”\"]{2,80}[”\"],? (?:gives|renders|reflects|conveys|shows|expresses|states|names|keeps) (?:that|this|the)\b"
                       r"[^.“”]{0,90}\.\s*$|\b(?:in|for) this verse\.\s*$")
WHOLE_VERSION = "w3"

WHOLE = """Reasoning strength: {reasoning}.
You revise a translator's note on a Qur'anic verse. The verse's English wording has changed throughout. The note's paragraphs still quote and defend the old wording. Rewrite the marked paragraphs so that they explain the NEW wording. Each paragraph usually takes one phrase, gives the Arabic behind it, and says why it is translated so.

RULES
- Change as little as you can. If only the quoted words changed and the reasoning still holds, change the quotation and leave the rest word for word.
- Find what the NEW VERSE now has for the paragraph's Arabic word, and quote exactly that phrase, whole, from one natural break to the next. Never quote the old wording as our rendering.
- Where the paragraph argued for a word that is gone, replace that argument: say in one or two short sentences what the root or the Arabic means, and why the verse's word follows from it. If the new wording is freer than the Arabic, say so plainly: give the literal sense, then what it amounts to in this verse. Several English words for one Arabic word are normal.
- Keep what is still true: the Arabic words, the root, the verse references, the cognates, the point about context. Keep the order, the format and the opening (a quotation, an Arabic word, a bullet).
- EVIDENCE lists reasons for some of the words. Use at most ONE short sentence of it in a paragraph, and only for that paragraph's own word, where the old reasoning no longer fits. Do not add it to a paragraph that already gives a reason.
- Use ONLY evidence that is in the note or given under EVIDENCE. Never invent a reference, a cognate, a meaning or a context. Do not say more about another verse than the note does.
- Never write that a rendering "preserves" or "captures" something the new wording does not have.
- Every sentence must tell the reader something new. Do not end on a sentence that only repeats the rendering ("“Warn” renders that form in this verse", "“Lit a fire” gives that action here"). Stop when the reason is given. A short paragraph is good.
- Do not write "in this verse", "that sense" or "gives that" as filler.
- The meaning comes from the Qur'an's own usage and the root. No hadith, tafsir or later doctrine. Write "God", never "Allah"; people who "trust", not "believers"; those who "cover over the truth", not "disbelievers". You may name a usual English gloss only to say how our rendering differs from it.
- Write as if the new wording had always stood. Never mention a change, an earlier version, a ruling or a glossary. Never remark on "plain English" or readability.
- Plain, short sentences, each beginning with a capital. No hype. The same length as the paragraph, or shorter.
- If a paragraph only explained a word that the new verse does not express at all ("Indeed", "then", an added bracket that is gone, a word order), and nothing in it is worth keeping, return "" for it. Do this rarely, never for a noun, a verb or a name.
- If the evidence clearly speaks AGAINST the new wording, still write your best honest paragraph and say in "concerns" exactly what conflicts.

Return JSON only, with every marked paragraph and no other: {{"paragraphs": {{"0": "<text>", "3": "<text>"}}, "concerns": {{"3": "<what conflicts>"}}}}"""


def current_paragraphs(conn, tag: str, row) -> list[tuple[int, str, list[str]]]:
    """The paragraphs that do not fit the staged verse, each as it stands now: the reviewed text if
    there is one (it may have been written for an earlier staged wording), else the live text."""
    done = {r["para_idx"]: r for r in conn.execute(
        "SELECT * FROM translation_note_revisions WHERE run_tag=? AND chapter=? AND verse=?",
        (tag, row["chapter"], row["verse"]))}
    out = []
    for i, p in enumerate(paragraphs(row["note"])):
        r = done.get(i)
        if r and r["verse_text"] == row["new_text"]:
            continue  # drafted or reviewed for this very wording
        if r and r["status"] in ("approved", "edited"):
            q = stale_quotes(r["final_para"], r["verse_text"], row["new_text"])
            if q:
                out.append((i, r["final_para"], q))
        else:
            q = stale_quotes(p, row["pre_text"], row["new_text"])
            if q:
                out.append((i, p, q))
    return out


def carry(args):
    """A reviewed paragraph whose quotations all stand in the new wording too stays reviewed."""
    conn = sqlite3.connect(args.db, timeout=60)
    conn.row_factory = sqlite3.Row
    n = left = 0
    for row in staged(conn, args.tag, args.refs):
        for r in conn.execute("SELECT * FROM translation_note_revisions WHERE run_tag=? AND chapter=? AND verse=? "
                              "AND status IN ('approved','edited') AND verse_text<>?",
                              (args.tag, row["chapter"], row["verse"], row["new_text"])).fetchall():
            if stale_quotes(r["final_para"], r["verse_text"], row["new_text"]):
                left += 1
            else:
                conn.execute("UPDATE translation_note_revisions SET verse_text=? WHERE id=?", (row["new_text"], r["id"]))
                n += 1
    conn.commit()
    print(f"{n} reviewed paragraphs still fit; {left} need a new draft")


def whole(args):
    conn = sqlite3.connect(args.db, timeout=60)
    conn.row_factory = sqlite3.Row
    ensure_table(conn)
    g = tr.load_glossary()
    todo = []
    for row in staged(conn, args.tag, args.refs):
        stale = current_paragraphs(conn, args.tag, row)
        if stale:
            todo += [(row, stale[k:k + args.per_call]) for k in range(0, len(stale), args.per_call)]
    if args.sample:
        todo = todo[::max(1, len(todo) // args.sample)][:args.sample]
    todo = todo[:args.limit] if args.limit else todo
    print(f"{len(todo)} calls, {sum(len(s) for _, s in todo)} paragraphs", flush=True)

    def prompt(row, stale):
        ch, v = row["chapter"], row["verse"]
        ev, refs = [], set()
        for _, p, _ in stale:
            lines, rr = evidence(conn_ro(args.db), g, ch, v, p, brief=True)
            ev += [x for x in lines if x not in ev]
            refs |= rr
        idx = {i: p for i, p, _ in stale}
        note = "\n".join((f"[{i}] REWRITE: " if i in idx else f"[{i}] keep: ")
                         + BULLET.match(tr.to_god(idx.get(i, p))).group(2)
                         for i, p in enumerate(paragraphs(row["note"])) if p.strip())
        return (f"VERSE {ch}:{v}\nARABIC: {row['ar']}\nOLD VERSE: {row['pre_text']}\nNEW VERSE: {row['new_text']}\n"
                f"SURROUNDING VERSES:\n{tr.surrounding(conn_ro(args.db), ch, v)}\n"
                f"EVIDENCE YOU MAY USE:\n" + ("\n".join(ev) or "- (only what the note itself says)")
                + f"\n\nTHE NOTE:\n{note}\n\nRewrite paragraphs {', '.join(str(i) for i in idx)}."), refs

    def work(job):
        row, stale = job
        t0 = time.time()
        user, refs = prompt(row, stale)
        messages = [{"role": "system", "content": WHOLE.format(reasoning=args.reasoning)}, {"role": "user", "content": user}]
        best: dict[int, tuple] = {}
        for attempt in range(1, 4):
            content = ""
            for wait in (30, 60, 120, 240, 0):
                try:
                    content, _ = tr.call_model(args.model, messages, max_tokens=10000)
                    break
                except Exception as ex:
                    print(f"  model error on {row['chapter']}:{row['verse']}, retry in {wait}s: {ex}", flush=True)
                    time.sleep(wait)
            else:
                return job, None, attempt, time.time() - t0
            js = tr.parse_json(content) or {}
            got, worry = js.get("paragraphs") or {}, js.get("concerns") or {}
            ask = []
            for i, para, _ in stale:
                if str(i) not in got:
                    if i not in best:
                        ask.append(f"[{i}] is missing")
                    continue
                lead, body = BULLET.match(tr.to_god(para)).groups()
                text = str(got[str(i)] or "").strip()
                text = clean(BULLET.match(text).group(2) if lead.strip() else text, row, para)
                fails, warns = ([], ["dropped"]) if not text else gate(body, text, row, refs)
                if text and EMPTY_END.search(text) and not EMPTY_END.search(body) and attempt == 1:
                    ask.append(f"[{i}] ends on a sentence that only repeats the rendering; leave that sentence out")
                if text and re.search(r"\b(preserv|captur)\w+", text, re.I) and len(fails) == 0:
                    warns.append("says 'preserves' or 'captures'")
                if i not in best or len(fails) <= len(best[i][1]):
                    best[i] = (lead + text if text else "", fails, warns, str(worry.get(str(i)) or ""))
                ask += [f"[{i}] {f}" for f in best[i][1]]
            if not ask:
                break
            messages = messages[:2] + [
                {"role": "assistant", "content": content[:9000] or "(no answer)"},
                {"role": "user", "content": "These paragraphs failed a check:\n- " + "\n- ".join(ask)
                 + "\nFix exactly these and return the JSON again, with only these paragraphs."}]
        return job, best, attempt, time.time() - t0

    with concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
        for n, fut in enumerate(concurrent.futures.as_completed([pool.submit(work, j) for j in todo]), 1):
            (row, stale), best, attempts, el = fut.result()
            ch, v = row["chapter"], row["verse"]
            if best is None:
                print(f"[{n}/{len(todo)}] {ch}:{v} not drafted: the model server did not answer", flush=True)
                continue
            live = paragraphs(row["note"])
            for i, para, quotes in stale:
                if i not in best:
                    continue
                text, fails, warns, concern = best[i]
                conn.execute(
                    "INSERT OR REPLACE INTO translation_note_revisions (chapter, verse, run_tag, para_idx, model, prompt_version, "
                    "verse_text, old_para, stale_json, draft_para, supports, concern, gate_fails_json, gate_warns_json, attempts, "
                    "elapsed_s) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (ch, v, args.tag, i, args.model, WHOLE_VERSION, row["new_text"], live[i],
                     json.dumps(quotes, ensure_ascii=False), text, 0 if concern else 1, concern,
                     json.dumps(fails, ensure_ascii=False), json.dumps(warns, ensure_ascii=False), attempts,
                     round(el / len(stale), 1)))
            conn.commit()
            bad = sum(bool(best[i][1]) for i in best)
            print(f"[{n}/{len(todo)}] {ch}:{v} {el:.0f}s paragraphs={len(best)}/{len(stale)} attempts={attempts} failing={bad} "
                  f"dropped={sum(not b[0] for b in best.values())} concerns={sum(bool(b[3]) for b in best.values())}", flush=True)


# ----------------------------------------------------------------------------
# A second reading of the drafts by another model
# ----------------------------------------------------------------------------

CHECK = """Reasoning strength: 16.
You check a translator's note on a Qur'anic verse. The verse's English wording changed, and paragraphs of its note were rewritten to explain the new wording. You get the Arabic verse, the verse as it reads now, the evidence the writer was given, and each rewritten paragraph with the paragraph it replaced.

Report a paragraph ONLY if a reader would be misled or confused. The faults to look for:
- "mismatch": it gives an English phrase as our rendering of an Arabic word, but in the verse as it reads now that phrase renders a different word, or the verse has something else for that Arabic word.
- "contradiction": the reason it gives argues against the wording of the verse, or two sentences of it disagree.
- "invented": it states a meaning, a verse content, a cognate or a source that is neither in the old paragraph nor in the evidence.
- "wrong": it says something false about the Arabic word, its root or its form.
- "doctrine": the reason rests on hadith, tafsir or later doctrine.
- "broken": it is cut off, garbled, or does not read as a sentence. A heading that ends in a colon is fine.

These are NOT faults: a shorter paragraph, a dropped remark about the old wording, a freer English wording that the paragraph explains, plain style, "God" for "Allah", people who "trust", those who "cover over the truth", words the project has settled on.

Most paragraphs are sound. Return JSON only: {"flags": [{"para": 3, "kind": "mismatch", "severity": 2, "phrase": "<the words at fault>", "why": "<one short sentence>"}]}. Severity 3: false or misleading; 2: a careful reader would object; 1: small. Return {"flags": []} when nothing is at fault."""


def check(args):
    conn = sqlite3.connect(args.db, timeout=60)
    conn.row_factory = sqlite3.Row
    g = tr.load_glossary()
    seen = json.load(open(args.out, encoding="utf-8")) if os.path.exists(args.out) else {}
    planted = json.load(open(args.pairs, encoding="utf-8")) if args.pairs else None   # {"14:20#0": "text with a fault"}
    todo = []
    for row in staged(conn, args.tag, args.refs):
        ref = f"{row['chapter']}:{row['verse']}"
        rows = conn.execute("SELECT para_idx, old_para, COALESCE(final_para, draft_para) AS text, status FROM translation_note_revisions "
                            "WHERE run_tag=? AND chapter=? AND verse=? AND verse_text=? ORDER BY para_idx",
                            (args.tag, row["chapter"], row["verse"], row["new_text"])).fetchall()
        items = []
        for r in rows:
            key, text = f"{ref}#{r['para_idx']}", r["text"] or ""
            if planted is not None:
                if key not in planted:
                    continue
                text = planted[key]
            elif r["status"] != "pending":
                continue
            if text.strip() and seen.get(key, {}).get("text") != text:
                items.append((key, r["old_para"], text))
        todo += [(row, items[k:k + 8]) for k in range(0, len(items), 8)]
    todo = todo[:args.limit] if args.limit else todo
    print(f"{len(todo)} calls, {sum(len(x) for _, x in todo)} paragraphs", flush=True)

    def work(job):
        row, items = job
        ch, v, ev = row["chapter"], row["verse"], []
        for _, old, _ in items:
            ev += [x for x in evidence(conn_ro(args.db), g, ch, v, old, brief=True)[0] if x not in ev]
        user = (f"VERSE {ch}:{v}\nARABIC: {row['ar']}\nTHE VERSE AS IT READS NOW: {row['new_text']}\n"
                f"THE VERSE BEFORE: {row['pre_text']}\nEVIDENCE THE WRITER HAD:\n" + ("\n".join(ev) or "- (only the old note)") + "\n\n"
                + "\n\n".join(f"[{k.split('#')[1]}] OLD: {tr.to_god(o).strip()}\n[{k.split('#')[1]}] NOW: {t.strip()}" for k, o, t in items))
        for wait in (30, 60, 120, 240, 0):
            t0 = time.time()
            try:
                content, _ = tr.call_model(args.model, [{"role": "system", "content": CHECK}, {"role": "user", "content": user}],
                                           max_tokens=8000)
            except Exception as ex:
                print(f"  model error at {ch}:{v}, retry in {wait}s: {ex}", flush=True)
                time.sleep(wait)
                continue
            js = tr.parse_json(content)
            if js is not None:
                return job, js.get("flags") or [], time.time() - t0
        return job, None, 0

    with concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
        for n, fut in enumerate(concurrent.futures.as_completed([pool.submit(work, j) for j in todo]), 1):
            (row, items), flags, el = fut.result()
            ref = f"{row['chapter']}:{row['verse']}"
            if flags is None:
                print(f"[{n}/{len(todo)}] {ref} not read", flush=True)
                continue
            for k, _, t in items:
                seen[k] = {"text": t, "flags": []}
            for f in flags:
                k = f"{ref}#{f.get('para')}"
                if k in dict((x[0], 1) for x in items):
                    seen[k]["flags"].append({x: f.get(x) for x in ("kind", "severity", "phrase", "why")})
            with open(args.out + ".tmp", "w", encoding="utf-8") as fh:
                json.dump(seen, fh, ensure_ascii=False)
            os.replace(args.out + ".tmp", args.out)
            print(f"[{n}/{len(todo)}] {ref} {el:.0f}s paragraphs={len(items)} flags={sum(len(seen[k]['flags']) for k, _, _ in items)}",
                  flush=True)


_local = threading.local()


def conn_ro(path: str):
    """A read-only connection per worker thread."""
    if not hasattr(_local, "conn"):
        _local.conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=60)
        _local.conn.row_factory = sqlite3.Row
    return _local.conn


def find(args):
    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    verses = paras = allah = 0
    for row in staged(conn, args.tag, args.refs):
        s = stale_paragraphs(row)
        verses += bool(s)
        paras += len(s)
        allah += not s and "Allah" in row["note"]
    print(f"{verses} notes with stale wording ({paras} paragraphs); {allah} more only need Allah -> God")


def queue(args):
    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    for r in conn.execute("SELECT * FROM translation_note_revisions WHERE run_tag=? AND status='pending' "
                          "ORDER BY chapter, verse, para_idx LIMIT ?", (args.tag, args.limit)):
        print(f"### {r['chapter']}:{r['verse']}#{r['para_idx']}" + ("" if r["supports"] else "  !! NOT SUPPORTED"))
        print(f"VERSE: {r['verse_text']}\nOLD  : {r['old_para'].strip()}\nNEW  : {r['draft_para'].strip()}")
        for lab, val in (("CONCERN", r["concern"]), ("FAIL", json.loads(r["gate_fails_json"] or "[]")),
                         ("WARN", json.loads(r["gate_warns_json"] or "[]"))):
            if val:
                print(f"  {lab}: {val}")
        print()
    print("pending:", conn.execute("SELECT count(*) FROM translation_note_revisions WHERE run_tag=? AND status='pending'",
                                   (args.tag,)).fetchone()[0])


SHOWN = os.path.join(tr.HERE, "eval", "translation_runs", "notes-review-shown.json")
SKIPPED = os.path.join(tr.HERE, "eval", "translation_runs", "notes-review-skip.json")   # waiting for a change to the verse
LEFTOVER = re.compile(r"\b(?:the )?Hereafter\b|\b(?:dis|un)?believ\w+|\bdisbelief\b|\bResurrection\b|\bmankind\b|\bMuhammad\b|"
                      r"\bLord of the worlds\b|\bdevils?\b|\bIslam\w*|provided data|not (?:listed|quoted|cited|given|detailed) (?:here|in)\b|"
                      r"morphology (?:table|line|data)|cognate list", re.I)
SENTENCE = re.compile(r"(?<=[.!?])\s+|(?<=[.!?][”)])\s+")


def review(args):
    """A few whole notes at a time, for reading: sentences the old paragraph did not have stand in ⟦ ⟧.
    Flagged paragraphs (a concern, a failed check, or left out) also show the old text. What was shown is
    saved, so `verdict --rest` can approve the paragraphs that were read and need no change."""
    conn = sqlite3.connect(args.db, timeout=60)
    conn.row_factory = sqlite3.Row
    flag = "(COALESCE(concern,'')<>'' OR COALESCE(gate_fails_json,'[]')<>'[]' OR TRIM(COALESCE(draft_para,''))='')"
    pend = "run_tag=? AND status='pending'"
    skipped = set(json.load(open(SKIPPED))) if os.path.exists(SKIPPED) else set()
    conn.create_function("skipped", 3, lambda c, v, i: int(f"{c}:{v}#{i}" in skipped))
    pend += " AND NOT skipped(chapter, verse, para_idx)"
    refs = [tuple(r) for r in conn.execute(
        f"SELECT chapter, verse FROM translation_note_revisions WHERE {pend}" + (f" AND {flag}" if args.flagged else "")
        + " GROUP BY 1,2 ORDER BY 1,2 LIMIT ?", (args.tag, args.notes))]
    shown, size, done, out = [], 0, 0, []
    say = out.append
    for ch, v in refs:
        if size > args.chars:
            break
        done += 1
        out.clear()
        row = next(staged(conn, args.tag, [f"{ch}:{v}"]))
        rows = conn.execute(f"SELECT *, {flag} AS flagged FROM translation_note_revisions WHERE {pend} AND chapter=? AND verse=? "
                            "ORDER BY para_idx", (args.tag, ch, v)).fetchall()
        say(f"\n### {ch}:{v} {row['new_text']}")
        if any(r["flagged"] for r in rows):
            say(f"    {row['ar']}\n    was: {row['pre_text']}")
        for r in rows:
            if r["verse_text"] != row["new_text"]:
                say(f"[{r['para_idx']}] (drafted for an earlier wording, skipped)")
                continue
            old = norm(tr.to_god(r["old_para"]))
            words = set(old.split())
            text = " ".join(x if sum(w in words for w in norm(x).split()) >= 0.7 * len(norm(x).split()) else f"⟦{x}⟧"
                            for x in SENTENCE.split((r["draft_para"] or "").strip()) if x)
            say(f"[{r['para_idx']}] {text or '(LEFT OUT)'}")
            shown.append(f"{ch}:{v}#{r['para_idx']}")
            if r["flagged"]:
                say(f"    OLD: {r['old_para'].strip()}")
                for lab, val in (("CONCERN", r["concern"]), ("FAIL", json.loads(r["gate_fails_json"] or "[]"))):
                    if val:
                        say(f"    {lab}: {val}")
            left = sorted({m.group(0) for m in LEFTOVER.finditer(r["draft_para"] or "")})
            if left:
                say(f"    ~ vocabulary: {left}")
            for w in json.loads(r["gate_warns_json"] or "[]"):
                if "dropped" in w and w != "dropped":
                    say(f"    ~ {w}")
        size += len("\n".join(out).encode())
        print("\n".join(out))
    json.dump(shown, open(SHOWN, "w"))
    n = conn.execute(f"SELECT count(*), sum({flag}), count(DISTINCT chapter*1000+verse) FROM translation_note_revisions "
                     f"WHERE {pend}", (args.tag,)).fetchone()
    print(f"\nshown {len(shown)} paragraphs of {done} notes; still pending: {n[0]} paragraphs ({n[1]} flagged) of {n[2]} notes; {len(skipped)} on hold")


def verdict(args):
    """[{"ref": "14:20#0", "status": "approved"}, {"ref": "4:125#1", "status": "edited", "final": "...", "note": "why",
      "length_ok": "optional reason", "refs_ok": ["7:69"]}]
    "now": true says that "final" was written for the verse as it is staged today (needed when the verse changed after the draft).
    "add": true edits a paragraph that was never drafted (its old text had no stale quote). "sub": [["old", "new"], ...] in place of "final" edits the draft. With --rest, every paragraph shown by the
    last `review` that the file does not name is approved ("skip" in the file leaves one pending)."""
    conn = sqlite3.connect(args.db, timeout=60)
    conn.row_factory = sqlite3.Row
    g = tr.load_glossary()
    ok = 0
    items = json.load(open(args.file, encoding="utf-8"))
    if args.rest:
        named = {it["ref"] for it in items}
        items += [{"ref": x, "status": "approved"} for x in json.load(open(SHOWN)) if x not in named]
    skips = [it["ref"] for it in items if it.get("status") == "skip"]
    if skips:
        held = json.load(open(SKIPPED)) if os.path.exists(SKIPPED) else []
        json.dump(held + [x for x in skips if x not in held], open(SKIPPED, "w"))
        items = [it for it in items if it.get("status") != "skip"]
    if args.rest:
        json.dump(items, open(args.file, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        json.dump([], open(SHOWN, "w"))
    for it in items:
        ref, i = it["ref"].split("#")
        ch, v = map(int, ref.split(":"))
        r = conn.execute("SELECT * FROM translation_note_revisions WHERE run_tag=? AND chapter=? AND verse=? AND para_idx=?",
                         (args.tag, ch, v, int(i))).fetchone()
        if not r and it.get("add") and it["status"] == "edited":
            # a paragraph the drafter was told to keep, but whose reason argues against the new wording
            row = next(staged(conn, args.tag, [ref]))
            conn.execute("INSERT INTO translation_note_revisions (chapter, verse, run_tag, para_idx, model, prompt_version, "
                         "verse_text, old_para, stale_json, gate_fails_json, gate_warns_json) VALUES (?,?,?,?,'claude','hand',?,?,'[]','[]','[]')",
                         (ch, v, args.tag, int(i), row["new_text"], paragraphs(row["note"])[int(i)]))
            r = conn.execute("SELECT * FROM translation_note_revisions WHERE run_tag=? AND chapter=? AND verse=? AND para_idx=?",
                             (args.tag, ch, v, int(i))).fetchone()
        if not r or it["status"] not in ("approved", "edited", "rejected"):
            print(f"!! {it['ref']}: no such draft, or bad status")
            continue
        if it.get("sub"):
            it["final"] = r["draft_para"]
            missing = [a for a, _ in it["sub"] if it["final"].count(a) != 1]
            if missing:
                print(f"!! {it['ref']}: not found once in the draft: {missing}; not saved")
                continue
            for a, b in it["sub"]:
                it["final"] = it["final"].replace(a, b)
        final = {"approved": r["draft_para"], "edited": it.get("final"), "rejected": None}[it["status"]]
        if it.get("drop"):       # {"ref": ..., "status": "edited", "drop": true}: the paragraph goes
            final = ""
        if final:
            row = next(staged(conn, args.tag, [ref]))
            lead, body = BULLET.match(tr.to_god(r["old_para"])).groups()
            fails, _ = gate(body, BULLET.match(final).group(2) if lead.strip() else final, row,
                            evidence(conn, g, ch, v, r["old_para"])[1] | set(it.get("refs_ok") or []), by_hand=True)
            # "now": the final text was written by hand for the verse as it is staged today, not taken from the draft.
            if row["new_text"] != r["verse_text"] and not (it.get("now") and it.get("final") and not it.get("sub")):
                fails.append("the staged verse has changed since this draft")
            # The reviewer wrote this one by hand: a reason waives the length check, and refs_ok lists
            # verses they opened and checked.
            if it.get("length_ok"):
                fails = [x for x in fails if not x.startswith("length ")]
            # arabic_ok: the reason why the old paragraph's own Arabic had to go (for example, a wrong root).
            if it.get("arabic_ok"):
                fails = [x for x in fails if x != "the Arabic word the paragraph is about is missing"]
            if fails:
                print(f"!! {it['ref']}: {fails}; not saved")
                continue
        conn.execute("UPDATE translation_note_revisions SET status=?, final_para=?, review_note=?, "
                     "reviewed_at=datetime('now') WHERE id=?", (it["status"], final, it.get("note"), r["id"]))
        if it.get("now"):
            conn.execute("UPDATE translation_note_revisions SET verse_text=? WHERE id=?",
                         (next(staged(conn, args.tag, [ref]))["new_text"], r["id"]))
        ok += 1
    conn.commit()
    print(f"saved {ok}")


def assemble(conn, tag: str, row) -> str:
    """The full note: reviewed paragraphs in place of stale ones, the rest untouched (Allah -> God)."""
    done = {r[0]: r[1] for r in conn.execute(
        "SELECT para_idx, final_para FROM translation_note_revisions WHERE run_tag=? AND chapter=? AND verse=? "
        "AND status IN ('approved','edited')", (tag, row["chapter"], row["verse"]))}
    out, number = [], 0
    for i, p in enumerate(paragraphs(row["note"])):
        text = done[i] if done.get(i) is not None else tr.to_god(p)
        if i in done and not text:
            continue  # a paragraph the reviewer dropped
        m = re.match(r"(\s*)(\d+)([.)]\s+)", text)
        if m:         # a numbered list stays in step when an item is dropped
            number = 1 if m[2] == "1" else number + 1
            text = f"{m[1]}{number}{m[3]}{text[m.end():]}"
        out.append(text)
    n = len(paragraphs(row["note"]))
    out += [done[i] for i in sorted(done) if i >= n and done[i]]  # paragraphs added to the note
    return "\n".join(out)


def show(args):
    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    for row in staged(conn, args.tag, args.refs):
        print(f"### {row['chapter']}:{row['verse']}\n{row['new_text']}\n\n{assemble(conn, args.tag, row)}\n")


def stats(args):
    conn = sqlite3.connect(args.db)
    for r in conn.execute("SELECT status, supports, gate_fails_json='[]' AS gate_ok, count(*), round(avg(elapsed_s)) "
                          "FROM translation_note_revisions WHERE run_tag=? GROUP BY 1,2,3", (args.tag,)):
        print(dict(zip(("status", "supports", "gate_ok", "n", "avg_s"), r)))


REF_SPAN = re.compile(r"(?<!\d)(\d{1,3}):(\d{1,3})(?:[-–](\d{1,3}))?")


def cross_quotes(conn, tag: str) -> list[dict]:
    """Quotations of ANOTHER verse in its old wording, in every live note (the assembled text, so
    reviewed paragraphs count). Run it when the note batches are done: a rewrite can remove them."""
    rev = {f"{r[0]}:{r[1]}": (r[2], r[3]) for r in conn.execute(
        "SELECT chapter, verse, pre_text, COALESCE(final_text, draft_text) FROM translation_revisions "
        "WHERE run_tag=? AND status IN ('approved','edited')", (tag,))}
    done: dict[str, dict[int, str]] = {}
    for r in conn.execute("SELECT chapter, verse, para_idx, final_para FROM translation_note_revisions "
                          "WHERE run_tag=? AND status IN ('approved','edited')", (tag,)):
        done.setdefault(f"{r[0]}:{r[1]}", {})[r[2]] = r[3]
    out = []
    for ch, v, note, live in conn.execute(
            "SELECT chapter, verse, departure_notes, COALESCE(revised_text, translation_text) FROM ai_translations "
            "WHERE config_id=? AND COALESCE(departure_notes,'')<>'' ORDER BY 1, 2", (tr.CONFIG_ID,)):
        here = f"{ch}:{v}"
        own = rev[here][1] if here in rev else live
        for i, old in enumerate(paragraphs(note)):
            kept = done.get(here, {}).get(i)        # '' is a paragraph the reviewer dropped
            para = tr.to_god(old if kept is None else kept)
            refs = [(m.start(), f"{m[1]}:{x}") for m in REF_SPAN.finditer(para)
                    for x in range(int(m[2]), min(int(m[3] or m[2]), int(m[2]) + 12) + 1)]
            refs = [(at, r) for at, r in refs if r in rev and r != here]
            for m in _QUOTE.finditer(para) if refs else ():
                q = next(g for g in m.groups() if g)
                near = sorted((abs(at - m.start()), r) for at, r in refs if abs(at - m.start()) <= 160 + len(q))
                hit = next((r for _, r in near if quoted_in(q, rev[r][0]) and not quoted_in(q, rev[r][1])), None)
                if hit and len(norm(q)) > 3 and not quoted_in(q, own):
                    out.append({"ref": f"{here}#{i}", "quotes": hit, "text": q, "reviewed": i in done.get(here, {}),
                                "now": rev[hit][1], "para": para})
    return out


def cross(args):
    conn = sqlite3.connect(args.db)
    found = cross_quotes(conn, args.tag)
    for x in found:
        print(f"{x['ref']} quotes {x['quotes']} as “{x['text']}”\n   now: {x['now']}")
    print(f"{len(found)} quotations in {len({x['ref'] for x in found})} paragraphs")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=os.environ.get("QURAN_DB", os.path.join(tr.HERE, "data", "quran.db")))
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("find", find), ("draft", draft), ("queue", queue), ("verdict", verdict), ("show", show),
                     ("stats", stats), ("cross", cross), ("carry", carry), ("whole", whole), ("check", check),
                     ("review", review)):
        p = sub.add_parser(name)
        p.add_argument("--tag", required=True)
        p.set_defaults(func=fn)
        if name in ("find", "draft", "show", "carry", "whole", "check"):
            p.add_argument("refs", nargs="*")
        if name == "draft":
            p.add_argument("--model", required=True)
            p.add_argument("--reasoning", type=int, default=32)
            p.add_argument("--limit", type=int, default=0, help="draft at most this many paragraphs, then stop")
            p.add_argument("--workers", type=int, default=1, help="requests sent to the model at once")
            p.add_argument("--force", action="store_true")
            p.add_argument("--skip", help="comma-separated refs to leave for later")
        if name == "whole":
            p.add_argument("--model", required=True)
            p.add_argument("--reasoning", type=int, default=16)
            p.add_argument("--workers", type=int, default=4)
            p.add_argument("--per-call", type=int, default=8, help="paragraphs rewritten in one call")
            p.add_argument("--limit", type=int, default=0)
            p.add_argument("--sample", type=int, default=0, help="only this many notes, spread over the Qur'an")
        if name == "check":
            p.add_argument("--model", required=True)
            p.add_argument("--out", required=True)
            p.add_argument("--workers", type=int, default=4)
            p.add_argument("--limit", type=int, default=0)
            p.add_argument("--pairs", help="a test file with planted faults: {ref#para: text}")
        if name == "queue":
            p.add_argument("--limit", type=int, default=25)
        if name == "review":
            p.add_argument("--notes", type=int, default=15, help="how many notes to show")
            p.add_argument("--chars", type=int, default=24000, help="stop after the note that passes this many bytes")
            p.add_argument("--flagged", action="store_true", help="only notes with a flagged paragraph")
        if name == "verdict":
            p.add_argument("--file", required=True)
            p.add_argument("--rest", action="store_true", help="approve what `review` showed and the file does not name")
    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
