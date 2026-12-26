#!/usr/bin/env python3
"""Readability + consistency revision of the main translation (config 10).

Phase 3 of docs/translation-readability-consistency-plan.md. A local model
(LM Studio, OpenAI-compatible API) edits one verse at a time, fixing ONLY the
issues code flagged for that verse, under the house rules
(docs/translation-style.md) and the per-word glossary
(translation_glossary.json). Code then gates every draft. Drafts land in the
staging table `translation_revisions`; nothing here touches the live text.

Usage:
  python3 translation_revise.py --db PATH flags 6:79 10:105
  python3 translation_revise.py --db PATH revise --tag calib1 \
      --model muse-glimmer-1.5-30b-mlx --refs-file eval/translation_calibration/calib40.json
  python3 translation_revise.py --db PATH report --tag calib1 [--json out.json]
  python3 translation_revise.py --db PATH plan --out refs.json --category batch1   # verses needing the model
  python3 translation_revise.py --db PATH swap --tag batch1     # stage Allah->God-only verses (no model)
  python3 translation_revise.py --db PATH queue --tag batch1 --limit 30            # review loop: next drafts
  python3 translation_revise.py --db PATH verdict --tag batch1 --file verdicts.json
  python3 translation_revise.py --db PATH stats --tag batch1

--db defaults to $QURAN_DB, else data/quran.db next to this file.
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
import time

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
GLOSSARY_PATH = os.path.join(HERE, "translation_glossary.json")
STYLE_PATH = os.path.join(HERE, "..", "..", "docs", "translation-style.md")
LMSTUDIO_URL = os.environ.get("LMSTUDIO_URL", "http://localhost:1234/v1/chat/completions")
CONFIG_ID = 10
PROMPT_VERSION = "v3"

COMPOUND_RE = re.compile(r"\b[A-Za-z]+(?:[\u2011\-][A-Za-z]+)+\b")


# ----------------------------------------------------------------------------
# Glossary + verse data
# ----------------------------------------------------------------------------

def rx(pattern: str):
    """Compile a glossary regex: case-insensitive unless it opts out."""
    if not pattern:
        return None
    if pattern.startswith("(?-i)"):
        return re.compile(pattern[5:])
    return re.compile(pattern, re.I)


def load_glossary(path: str = GLOSSARY_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        g = json.load(f)
    for e in g["entries"]:
        e["_required"] = rx(e.get("required", ""))
        e["_forbidden"] = rx(e.get("forbidden", ""))
        e["_lemmas"] = set(e["lemmas"])
    g["_global_hard"] = rx(g["global_forbidden"]["hard"])
    g["_std"] = re.compile(g["standard_compounds"], re.I)
    return g


def verse_lemmas(conn, ch: int, v: int) -> dict[str, int]:
    out: dict[str, int] = {}
    for (lem,) in conn.execute(
            "SELECT lemma_buckwalter FROM morphology WHERE chapter=? AND verse=? "
            "AND lemma_buckwalter != ''", (ch, v)):
        out[lem] = out.get(lem, 0) + 1
    return out


def current_text(conn, ch: int, v: int) -> str:
    r = conn.execute(
        "SELECT COALESCE(revised_text, translation_text) FROM ai_translations "
        "WHERE chapter=? AND verse=? AND config_id=?", (ch, v, CONFIG_ID)).fetchone()
    return r[0] if r else ""


def translation_note(conn, ch: int, v: int) -> str:
    r = conn.execute(
        "SELECT departure_notes FROM ai_translations WHERE chapter=? AND verse=? AND config_id=?",
        (ch, v, CONFIG_ID)).fetchone()
    return (r[0] or "") if r else ""


def word_list(conn, ch: int, v: int, g: dict) -> list[str]:
    """Arabic word-by-word, with the glossary key for glossary words and the
    conventional gloss (labelled as such) for the rest."""
    lemma_to_key = {lem: e["key"] for e in g["entries"] for lem in e["lemmas"]}
    rows = conn.execute(
        "SELECT m.word_pos, GROUP_CONCAT(m.form_arabic, ''), "
        "       GROUP_CONCAT(CASE WHEN m.lemma_buckwalter != '' THEN m.lemma_buckwalter END, ' '), "
        "       (SELECT translation_en FROM word_glosses g WHERE g.chapter=m.chapter "
        "          AND g.verse=m.verse AND g.word_pos=m.word_pos) "
        "FROM morphology m WHERE m.chapter=? AND m.verse=? "
        "GROUP BY m.word_pos ORDER BY m.word_pos", (ch, v)).fetchall()
    out = []
    for _pos, ar, lems, gloss in rows:
        ar = re.sub(r"[\^@#\[]", "", ar or "")
        keys = [lemma_to_key[l] for l in (lems or "").split() if l in lemma_to_key]
        if keys:
            out.append(f"{ar} = GLOSSARY:{keys[0]}")
        else:
            out.append(f"{ar} = {gloss or '?'}")
    return out


def to_god(text: str) -> str:
    """Owner ruling: 'God', never 'Allah'. Deterministic, before the model."""
    return re.sub(r"\bAllah(?=\b)", "God", text)


def quotes_balanced(text: str) -> bool:
    """Every curly double quote that opens also closes, in order, and none are straight."""
    depth = 0
    for ch in text:
        if ch == "\u201c":
            depth += 1
        elif ch == "\u201d":
            depth -= 1
        if depth not in (0, 1):
            return False
    return depth == 0 and '"' not in text


def nonstandard_compounds(text: str, g: dict) -> list[str]:
    out = []
    for c in COMPOUND_RE.findall(text):
        norm = c.replace("\u2011", "-")
        if not g["_std"].match(norm):
            out.append(norm)
    return out


def applicable_entries(g: dict, lemmas: dict[str, int], ref: str) -> list[dict]:
    out = []
    for e in g["entries"]:
        # "only": the entry is for an expression that stands in these verses, not for every use of the lemma.
        if e["_lemmas"] & set(lemmas) and (not e.get("only") or ref in e["only"]):
            out.append(e)
    return out


# ----------------------------------------------------------------------------
# Flags (what to fix) and gates (what a draft must satisfy)
# ----------------------------------------------------------------------------

def flag_verse(conn, g: dict, ch: int, v: int, text: str | None = None) -> dict:
    ref = f"{ch}:{v}"
    original = current_text(conn, ch, v)
    pre = to_god(original) if text is None else text
    lemmas = verse_lemmas(conn, ch, v)
    entries = applicable_entries(g, lemmas, ref)
    issues: list[str] = []
    for e in entries:
        exc = (e.get("exceptions") or {}).get(ref)
        if exc:
            issues.append(f"[{e['key']}] exception for this verse: {exc}")
            continue
        missing = e["_required"] is not None and not e["_required"].search(pre)
        bad = e["_forbidden"] is not None and e["_forbidden"].search(pre)
        if missing or bad:
            what = []
            if missing:
                what.append(f"the glossary rendering ({e['rendering']}) is missing")
            if bad:
                what.append(f"it uses '{bad.group(0)}', which the glossary forbids")
            issues.append(f"[{e['key']}] {'; '.join(what)}.")
    for c in nonstandard_compounds(pre, g):
        issues.append(f"[coinage] '{c}' is a hyphenated coinage; say it in plain English.")
    m = g["_global_hard"].findall(pre)
    if m:
        issues.append(f"[forbidden] uses {sorted(set(x.lower() for x in m))}; not allowed in this translation.")
    return {"ref": ref, "original": original, "pre": pre, "entries": entries,
            "issues": issues, "lemmas": lemmas}


def gate(g: dict, ref: str, entries: list[dict], pre: str, new: str) -> tuple[list[str], list[str]]:
    fails: list[str] = []
    warns: list[str] = []
    if not new or not new.strip():
        return ["empty draft"], warns
    for e in entries:
        if (e.get("exceptions") or {}).get(ref):
            continue
        sink = fails if e.get("strict") else warns
        if e["_required"] is not None and not e["_required"].search(new):
            sink.append(f"[{e['key']}] required rendering missing: {e['rendering']}")
        if e["_forbidden"] is not None:
            b = e["_forbidden"].search(new)
            if b:
                sink.append(f"[{e['key']}] forbidden wording: '{b.group(0)}'")
    m = g["_global_hard"].findall(new)
    if m:
        fails.append(f"[forbidden] {sorted(set(x.lower() for x in m))}")
    comp = nonstandard_compounds(new, g)
    if comp:
        fails.append(f"[coinage] {comp}")
    a, b = len(pre.split()), len(new.split())
    ratio = b / max(a, 1)
    if (ratio < 0.7 or ratio > 1.35) and abs(b - a) > 3:
        fails.append(f"[length] {a} -> {b} words ({ratio:.2f}x)")
    elif ratio < 0.7 or ratio > 1.35:
        # Very short verses: a few words either way is not drift.
        warns.append(f"[length] {a} -> {b} words ({ratio:.2f}x; short verse)")
    elif ratio < 0.8 or ratio > 1.25:
        warns.append(f"[length] {a} -> {b} words ({ratio:.2f}x)")
    if new.count("*") % 2:
        fails.append("[italics] unbalanced *")
    for q in ("\u201c", "\u201d", '"'):
        if pre.count(q) != new.count(q):
            fails.append(f"[quotes] quotation marks changed ({q!r}: {pre.count(q)} -> {new.count(q)}); keep them as in the current text")
    for open_, close in (("[", "]"), ("(", ")")):
        if new.count(open_) != new.count(close):
            fails.append(f"[brackets] unbalanced {open_}{close}")
    added = new_vocabulary(pre, new, entries)
    if added:
        warns.append(f"[vocab] new words not in the current text or glossary: {added}")
    kept = set(re.findall(r"\*([^*]+)\*", pre))
    lost = [k for k in kept if f"*{k}*" not in new]
    if lost:
        warns.append(f"[italics] transliterations dropped: {lost}")
    return fails, warns


_STOP = set("""a an the of to in on for with and or but nor is are was were be been being it its he his him
they them their theirs who whom whose which that this those these you your yours we our us i my me
as by from at not no so then will shall would should has have had do does did what whoever whatever
there than any all if into upon over unto o""".split())


def _words(t: str) -> set[str]:
    return {w.lower().removesuffix("'s").removesuffix("’s") for w in re.findall(r"[A-Za-zĀ-ɏḀ-ỿʾʿ']+", t)}


def new_vocabulary(pre: str, new: str, entries: list[dict]) -> list[str]:
    """Content words the draft introduces that are neither in the current text nor in a
    glossary entry for this verse: the reviewer's cue for synonym drift or added meaning."""
    allowed = _words(pre) | _STOP
    for e in entries:
        allowed |= _words(e.get("rendering", "")) | _words(e.get("guidance", ""))
    stems = {w[:5] for w in allowed if len(w) >= 5}
    return sorted(w for w in _words(new) - allowed
                  if len(w) < 5 or w[:5] not in stems)


def note_conflicts(pre: str, new: str, note: str) -> list[tuple[str, str, str]]:
    """Wording that was changed although the translation note discusses it:
    (old phrase, new phrase, the note's paragraph). A cue for the reviewer to read the
    note's argument, not a verdict: a glossary ruling may still override it."""
    if not note:
        return []

    def toks(t: str) -> list[str]:
        t = re.sub(r"(?<=\w)[-\u2010\u2011](?=\w)", " ", t or "")
        return re.findall(r"[\wʿʾ]+", t.replace("Allah", "God").lower())

    a, b = toks(pre), toks(new)
    kept = set(b)
    paras = [(p.strip(), set(toks(p))) for p in note.split("\n") if p.strip()]
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        gone = {w for w in a[i1:i2] if w not in _STOP and w not in kept}
        best = max(paras, key=lambda p: len(gone & p[1]), default=None)
        if gone and best and gone & best[1]:
            out.append((" ".join(a[max(0, i1 - 2):i2 + 2]), " ".join(b[max(0, j1 - 2):j2 + 2]), best[0]))
    return out


def change_ratio(a: str, b: str) -> float:
    sm = difflib.SequenceMatcher(a=a.split(), b=b.split())
    return round(1 - sm.ratio(), 3)


# ----------------------------------------------------------------------------
# Model call
# ----------------------------------------------------------------------------

SYSTEM_TEMPLATE = """Reasoning strength: {reasoning}.
You revise an existing English translation of ONE Qur'anic verse. You are an editor, not a new translator.

HOUSE RULES (binding):
{style}

YOUR TASK
- Fix the ISSUES listed for this verse.
- Also fix any phrase that is not natural English (awkward word order, a literal calque), using the smallest change that reads well.
- Everything else stays EXACTLY as it is: same meaning choices, same words, same punctuation. A verse that already reads well needs no change beyond the listed issues.
- Glossary renderings are mandatory wherever the glossary word occurs. Adjust grammar around them (tense, number) so the sentence reads naturally.
- Never add words or meaning to make a glossary rendering fit. If an entry does not seem to match the sense of the word in this verse, keep the current wording for that word and say why in "changes".
- "Natural English" means grammar and word order, not vocabulary. Do not swap a content word for a synonym or a more traditional word (e.g. keep "does what is sound"; do not make it "does righteous deeds"). Only words named in ISSUES or in the glossary may be replaced.
- Never import a traditional or tafsir reading. The conventional glosses shown for orientation are NOT a source of meaning; where they differ from the current translation, keep the current translation.
- Italic transliterations (*like this*) stay exactly as written, asterisks included.
- No hyphenated coinages.
- The translator's note is the reasoned case for the current wording. When it argues against a rendering ("rather than X", "not simply X"), never use X, even if X is the usual gloss. Replace a coinage the note defends with plain English that keeps the sense it argues for.
- If a glossary rendering goes against the note's argument for this verse, use the glossary rendering and say so in "changes".

Return JSON only, no prose before or after:
{{"translation": "<the revised verse>", "changes": [{{"from": "<old words>", "to": "<new words>", "why": "<short reason>"}}]}}
If nothing needs changing, return the current translation unchanged with "changes": []."""


def surrounding(conn, ch: int, v: int, span: int = 2) -> str:
    """The verses on either side, in their staged wording where there is one: the root gives the
    range of a word, the context decides which sense to pick (owner, 2026-12-22)."""
    out = []
    for k in range(max(1, v - span), v + span + 1):
        if k == v:
            continue
        r = conn.execute("SELECT COALESCE(final_text, draft_text) FROM translation_revisions WHERE chapter=? AND verse=? "
                         "AND status IN ('approved','edited') ORDER BY id DESC LIMIT 1", (ch, k)).fetchone()
        text = r[0] if r else to_god(current_text(conn, ch, k) or "")
        if text:
            out.append(f"  {ch}:{k} {text}")
    return "\n".join(out)


def build_messages(conn, g: dict, ch: int, v: int, fl: dict, reasoning: int, style: str) -> list[dict]:
    ar = conn.execute("SELECT text_uthmani FROM verses WHERE chapter=? AND verse=?", (ch, v)).fetchone()[0]
    note = translation_note(conn, ch, v)  # whole note: the longest is under 5,000 characters
    gl = []
    for e in fl["entries"]:
        exc = (e.get("exceptions") or {}).get(fl["ref"])
        line = f"- {e['key']} ({e['arabic']}): {e['guidance']}"
        if exc:
            line += f" EXCEPTION IN THIS VERSE: {exc}"
        gl.append(line)
    issues = "\n".join(f"- {i}" for i in fl["issues"]) or "- (none flagged by code; fix only unnatural English, if any)"
    user = (
        f"VERSE {fl['ref']}\n"
        f"ARABIC: {ar}\n"
        f"WORDS (Arabic = glossary key, or a conventional gloss for orientation only):\n  "
        + "; ".join(word_list(conn, ch, v, g)) + "\n"
        f"CURRENT TRANSLATION: {fl['pre']}\n"
        f"SURROUNDING VERSES (they decide which sense of a word fits):\n{surrounding(conn, ch, v) or '(none)'}\n"
        f"WHY THE CURRENT TRANSLATION CHOSE ITS WORDS (translator's note; keep these meanings, "
        f"but not its coinages):\n{note or '(none)'}\n"
        f"ISSUES TO FIX:\n{issues}\n"
        f"GLOSSARY ENTRIES FOR WORDS IN THIS VERSE:\n" + ("\n".join(gl) or "- (none)")
    )
    sys_msg = SYSTEM_TEMPLATE.format(reasoning=reasoning, style=style)
    return [{"role": "system", "content": sys_msg}, {"role": "user", "content": user}]


def parse_json(text: str) -> dict | None:
    if not text:
        return None
    t = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    i, j = t.find("{"), t.rfind("}")
    if i < 0 or j < i:
        return None
    try:
        return json.loads(t[i:j + 1])
    except json.JSONDecodeError:
        return None


# The slowest good answer took 324 s. LM Studio's engine sometimes hits a Metal memory limit and dies
# while the server still accepts requests, so a call that runs past this is taken as a hang.
CALL_TIMEOUT = 480
LMS = os.path.expanduser("~/.lmstudio/bin/lms")
_reload_lock = threading.Lock()
_last_reload = 0.0


def reload_model(model: str, started: float) -> None:
    """Unload and load the local model after a hang. Workers time out together, so only the first one
    reloads; a call that began before the last reload does not trigger another."""
    global _last_reload
    with _reload_lock:
        if started < _last_reload or not LMSTUDIO_URL.startswith("http://localhost:") or not os.path.exists(LMS):
            return
        print(f"  {time.strftime('%H:%M:%S')} no answer in {CALL_TIMEOUT}s, reloading {model}", flush=True)
        try:
            subprocess.run([LMS, "unload", model], capture_output=True, timeout=90)
            r = subprocess.run([LMS, "load", model, "-c", "8192", "--parallel", "4", "--ttl", "3600", "-y"],
                               capture_output=True, text=True, timeout=300)
            print(f"  reload {'done' if r.returncode == 0 else 'failed: ' + (r.stderr or r.stdout)[-200:]}", flush=True)
        except subprocess.TimeoutExpired:
            print("  reload timed out", flush=True)
        _last_reload = time.time()


def call_model(model: str, messages: list[dict], max_tokens: int = 6000) -> tuple[str, dict]:
    started = time.time()
    try:
        r = requests.post(LMSTUDIO_URL, json={
            "model": model, "messages": messages, "temperature": 0.2, "max_tokens": max_tokens,
        }, timeout=CALL_TIMEOUT)
    except requests.exceptions.ReadTimeout:
        reload_model(model, started)
        raise
    r.raise_for_status()
    j = r.json()
    return j["choices"][0]["message"].get("content") or "", j.get("usage", {})


# ----------------------------------------------------------------------------
# Staging table
# ----------------------------------------------------------------------------

def ensure_table(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS translation_revisions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chapter INTEGER NOT NULL,
            verse INTEGER NOT NULL,
            run_tag TEXT NOT NULL,
            category TEXT,
            model TEXT,
            prompt_version TEXT,
            original_text TEXT,
            pre_text TEXT,
            issues_json TEXT,
            draft_text TEXT,
            changes_json TEXT,
            gate_fails_json TEXT,
            gate_warns_json TEXT,
            gate_pass INTEGER,
            change_ratio REAL,
            attempts INTEGER,
            elapsed_s REAL,
            usage_json TEXT,
            status TEXT DEFAULT 'pending',
            final_text TEXT,
            review_note TEXT,
            reviewer TEXT,
            created_at TEXT DEFAULT (datetime('now')),
            reviewed_at TEXT,
            UNIQUE (chapter, verse, run_tag)
        )""")
    conn.commit()


def load_refs(path: str | None, refs: list[str]) -> list[dict]:
    out = []
    if path:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        for item in data["verses"]:
            out.append(item)
    for r in refs:
        out.append({"ref": r, "category": "adhoc"})
    return out


def revise(args):
    conn = sqlite3.connect(args.db)
    ensure_table(conn)
    g = load_glossary()
    with open(STYLE_PATH, encoding="utf-8") as f:
        style = f.read().split("\n", 1)[1].strip()
    items = load_refs(args.refs_file, args.refs)
    for n, item in enumerate(items, 1):
        ch, v = map(int, item["ref"].split(":"))
        if not args.force and conn.execute(
                "SELECT 1 FROM translation_revisions WHERE chapter=? AND verse=? AND run_tag=?",
                (ch, v, args.tag)).fetchone():
            continue
        fl = flag_verse(conn, g, ch, v)
        messages = build_messages(conn, g, ch, v, fl, args.reasoning, style)
        t0 = time.time()
        attempts, draft, changes, fails, warns, usage = 0, "", [], ["no attempt"], [], {}
        while attempts < 2:
            attempts += 1
            try:
                content, usage = call_model(args.model, messages)
            except Exception as ex:  # keep going; record the failure
                content, usage = "", {"error": str(ex)}
            js = parse_json(content)
            if not js or "translation" not in js:
                draft, changes, fails, warns = "", [], ["unparsable model output"], []
            else:
                draft = (js.get("translation") or "").strip()
                changes = js.get("changes") or []
                fails, warns = gate(g, fl["ref"], fl["entries"], fl["pre"], draft)
            if not fails:
                break
            messages = messages + [
                {"role": "assistant", "content": content[:6000]},
                {"role": "user", "content": "Your draft failed these checks:\n- " + "\n- ".join(fails)
                 + "\nFix exactly these and return the JSON again."},
            ]
        elapsed = time.time() - t0
        conn.execute(
            "INSERT OR REPLACE INTO translation_revisions (chapter, verse, run_tag, category, model, "
            " prompt_version, original_text, pre_text, issues_json, draft_text, changes_json, "
            " gate_fails_json, gate_warns_json, gate_pass, change_ratio, attempts, elapsed_s, usage_json) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (ch, v, args.tag, item.get("category"), args.model, PROMPT_VERSION, fl["original"], fl["pre"],
             json.dumps(fl["issues"], ensure_ascii=False), draft, json.dumps(changes, ensure_ascii=False),
             json.dumps(fails, ensure_ascii=False), json.dumps(warns, ensure_ascii=False),
             0 if fails else 1, change_ratio(fl["pre"], draft) if draft else None, attempts,
             round(elapsed, 1), json.dumps(usage)))
        conn.commit()
        print(f"[{n}/{len(items)}] {fl['ref']} {item.get('category')} {elapsed:.0f}s "
              f"attempts={attempts} pass={not fails} change={change_ratio(fl['pre'], draft) if draft else '-'}",
              flush=True)


def flags_cmd(args):
    conn = sqlite3.connect(args.db)
    g = load_glossary()
    for ref in args.refs:
        ch, v = map(int, ref.split(":"))
        fl = flag_verse(conn, g, ch, v)
        print(f"== {ref}\n{fl['pre']}\n  entries: {[e['key'] for e in fl['entries']]}")
        for i in fl["issues"]:
            print("  -", i)


def report(args):
    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT * FROM translation_revisions WHERE run_tag=? ORDER BY id", (args.tag,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        out.append(d)
        if not args.json:
            print(f"=== {r['chapter']}:{r['verse']} [{r['category']}] pass={r['gate_pass']} "
                  f"change={r['change_ratio']} attempts={r['attempts']} {r['elapsed_s']}s")
            print(f"OLD: {r['original_text']}")
            print(f"NEW: {r['draft_text']}")
            for k in ("gate_fails_json", "gate_warns_json"):
                vals = json.loads(r[k] or "[]")
                if vals:
                    print(f"  {k[5:9]}: {vals}")
            print()
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
        print(f"wrote {len(out)} rows to {args.json}")


def plan_cmd(args):
    """Write the refs file for a full run: every verse whose current text has a real issue."""
    conn = sqlite3.connect(args.db)
    g = load_glossary()
    need, swap = [], 0
    for ch, v in conn.execute("SELECT chapter, verse FROM verses ORDER BY chapter, verse").fetchall():
        fl = flag_verse(conn, g, ch, v)
        real = [i for i in fl["issues"] if "exception for this verse" not in i]
        if real:
            need.append({"ref": fl["ref"], "category": args.category})
        elif fl["pre"] != fl["original"]:
            swap += 1
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump({"note": f"generated {time.strftime('%Y-%m-%d %H:%M')} from glossary v{g.get('version')}",
                   "verses": need}, f, ensure_ascii=False, indent=0)
    print(f"{len(need)} verses need the model -> {args.out}; {swap} need only the Allah->God swap")


def swap_cmd(args):
    """Stage the verses whose only change is Allah -> God (no model; approved by code)."""
    conn = sqlite3.connect(args.db)
    ensure_table(conn)
    g = load_glossary()
    n = 0
    for ch, v in conn.execute("SELECT chapter, verse FROM verses ORDER BY chapter, verse").fetchall():
        fl = flag_verse(conn, g, ch, v)
        real = [i for i in fl["issues"] if "exception for this verse" not in i]
        if real or fl["pre"] == fl["original"]:
            continue
        cur = conn.execute(
            "INSERT OR IGNORE INTO translation_revisions (chapter, verse, run_tag, category, model, prompt_version, "
            " original_text, pre_text, issues_json, draft_text, changes_json, gate_fails_json, gate_warns_json, "
            " gate_pass, change_ratio, attempts, elapsed_s, status, final_text, reviewer, reviewed_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,0,0,'approved',?,'code',datetime('now'))",
            (ch, v, args.tag, "swap", "code", PROMPT_VERSION, fl["original"], fl["pre"], "[]", fl["pre"],
             json.dumps([{"from": "Allah", "to": "God", "why": "owner ruling"}]), "[]", "[]",
             change_ratio(fl["original"], fl["pre"]), fl["pre"]))
        n += cur.rowcount
    conn.commit()
    print(f"staged {n} swap-only verses under tag {args.tag}")


def queue_cmd(args):
    """Print the next drafts awaiting review, compactly, for the Claude review loop."""
    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT * FROM translation_revisions WHERE run_tag=? AND status='pending' ORDER BY id LIMIT ?",
        (args.tag, args.limit)).fetchall()
    for r in rows:
        ar = conn.execute("SELECT text_uthmani FROM verses WHERE chapter=? AND verse=?",
                          (r["chapter"], r["verse"])).fetchone()[0]
        print(f"### {r['chapter']}:{r['verse']}  pass={r['gate_pass']} change={r['change_ratio']}")
        print(f"AR : {ar}")
        print(f"PRE: {r['pre_text']}")
        if args.diff and r["draft_text"]:
            a, b = (r["pre_text"] or "").split(), r["draft_text"].split()
            for op, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
                if op != "equal":
                    ctx_l = " ".join(a[max(0, i1 - 3):i1])
                    ctx_r = " ".join(a[i2:i2 + 2])
                    print(f"  ~ …{ctx_l} [{' '.join(a[i1:i2])}] -> [{' '.join(b[j1:j2])}] {ctx_r}…")
        else:
            print(f"NEW: {r['draft_text']}")
            for c in json.loads(r["changes_json"] or "[]"):
                if isinstance(c, dict):
                    print(f"  ~ {c.get('from')!r} -> {c.get('to')!r}")
        for k, lab in (("gate_fails_json", "FAIL"), ("gate_warns_json", "WARN")):
            vals = json.loads(r[k] or "[]")
            if vals:
                print(f"  {lab}: {vals}")
        for was, now, para in note_conflicts(r["pre_text"], r["draft_text"],
                                             translation_note(conn, r["chapter"], r["verse"])):
            print(f"  NOTE [{was}] -> [{now}] :: {para[:600]}")
        print()
    left = conn.execute("SELECT count(*) FROM translation_revisions WHERE run_tag=? AND status='pending'",
                        (args.tag,)).fetchone()[0]
    print(f"-- shown {len(rows)}; pending in {args.tag}: {left}")


def verdict_cmd(args):
    """Apply review verdicts from a JSON list:
    [{"ref": "6:79", "status": "approved"}, {"ref": "6:14", "status": "edited", "final_text": "...", "note": "..."},
     {"ref": "9:22", "status": "rejected", "note": "why; keep current text"}]"""
    conn = sqlite3.connect(args.db)
    g = load_glossary()
    with open(args.file, encoding="utf-8") as f:
        items = json.load(f)
    ok = bad = 0
    for it in items:
        ch, v = map(int, it["ref"].split(":"))
        row = conn.execute("SELECT id, draft_text, pre_text FROM translation_revisions "
                           "WHERE chapter=? AND verse=? AND run_tag=?", (ch, v, args.tag)).fetchone()
        if not row:
            print(f"!! {it['ref']}: no row under {args.tag}")
            bad += 1
            continue
        st = it["status"]
        if st not in ("approved", "edited", "rejected"):
            print(f"!! {it['ref']}: bad status {st}")
            bad += 1
            continue
        final = None
        if st == "approved":
            final = row[1]
        elif st == "edited":
            final = (it.get("final_text") or "").strip()
            fl = flag_verse(conn, g, ch, v)
            fails, _ = gate(g, fl["ref"], fl["entries"], fl["pre"], final)
            if it.get("length_ok"):
                # The reviewer's reason why a large change in length is right here
                # (a gloss removed, say). Waives only the length check.
                fails = [x for x in fails if not x.startswith("[length]")]
            if it.get("quotes_ok") and quotes_balanced(final):
                # The reviewer rewrote the speech marks on purpose (nested "Say, 'Say…'"
                # untangled, say). Waived only when every mark opened is closed.
                fails = [x for x in fails if not x.startswith("[quotes]")]
            if fails:
                print(f"!! {it['ref']}: edited text fails gates {fails}; not saved")
                bad += 1
                continue
        conn.execute("UPDATE translation_revisions SET status=?, final_text=?, review_note=?, reviewer=?, "
                     "reviewed_at=datetime('now') WHERE id=?",
                     (st, final, it.get("note"), args.reviewer, row[0]))
        ok += 1
    conn.commit()
    print(f"saved {ok} verdicts, {bad} problems")


def stats_cmd(args):
    conn = sqlite3.connect(args.db)
    for row in conn.execute("SELECT category, status, gate_pass, count(*) FROM translation_revisions "
                            "WHERE run_tag=? GROUP BY 1,2,3 ORDER BY 1,2,3", (args.tag,)):
        print(row)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=os.environ.get("QURAN_DB", os.path.join(HERE, "data", "quran.db")))
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("flags")
    p.add_argument("refs", nargs="+")
    p.set_defaults(func=flags_cmd)
    p = sub.add_parser("plan")
    p.add_argument("--out", required=True)
    p.add_argument("--category", default="batch")
    p.set_defaults(func=plan_cmd)
    p = sub.add_parser("swap")
    p.add_argument("--tag", required=True)
    p.set_defaults(func=swap_cmd)
    p = sub.add_parser("queue")
    p.add_argument("--tag", required=True)
    p.add_argument("--limit", type=int, default=30)
    p.add_argument("--diff", action="store_true", help="show exact word-level changes instead of the full draft")
    p.set_defaults(func=queue_cmd)
    p = sub.add_parser("verdict")
    p.add_argument("--tag", required=True)
    p.add_argument("--file", required=True)
    p.add_argument("--reviewer", default="claude")
    p.set_defaults(func=verdict_cmd)
    p = sub.add_parser("stats")
    p.add_argument("--tag", required=True)
    p.set_defaults(func=stats_cmd)
    p = sub.add_parser("revise")
    p.add_argument("--tag", required=True)
    p.add_argument("--model", required=True)
    p.add_argument("--refs-file")
    p.add_argument("--reasoning", type=int, default=32, help="Muse 'Reasoning strength' (8/32/256/512)")
    p.add_argument("--force", action="store_true")
    p.add_argument("refs", nargs="*")
    p.set_defaults(func=revise)
    p = sub.add_parser("report")
    p.add_argument("--tag", required=True)
    p.add_argument("--json")
    p.set_defaults(func=report)
    args = ap.parse_args()
    if not os.path.exists(args.db):
        sys.exit(f"DB not found: {args.db}")
    args.func(args)


if __name__ == "__main__":
    main()
