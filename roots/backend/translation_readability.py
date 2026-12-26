#!/usr/bin/env python3
"""Find English in the translation that a reader would stumble on.

translation_revise.py only looks at verses that break a glossary rule, so stiff wording that breaks
none ("every possessor of a burdened carrying will drop her burden", 22:2) is never seen. Here the
local model reads every verse as it now stands (staged wording first, else the live one) and points
at phrases; it changes nothing. Its findings go to a JSON file for a reviewer, who reads the
translation note before touching a verse.

  python3 translation_readability.py scan --tag batch1 --model muse-glimmer-1.5-30b-mlx --out scan.json --workers 4
  python3 translation_readability.py show --file scan.json --min 2 --offset 0 --limit 40

  python3 translation_readability.py meaning --tag batch1 --model muse-glimmer-1.5-30b-mlx --out meaning.json --workers 4

`meaning` is the other half: it lays the Arabic and the live wording beside the staged wording and asks
what was lost, added or changed when the verse was put into plainer English.

A scan can be stopped and started again: verses already in the file, with the same text, are skipped.
"""
import argparse
import concurrent.futures
import json
import os
import sqlite3
import time

import translation_revise as tr

SYSTEM = """Reasoning strength: 16.
You check the English of a Qur'an translation. The translation follows the root sense of the Arabic, and it must also read as natural, dignified modern English. You are given verses, one per line. Point out only the phrases an educated reader would stumble on.

FLAG
- stiff word-for-word calques ("possessor of kinship" for a relative, "every possessor of a burdened carrying", "a removal far away for ʿĀd")
- coinages and odd compounds, wrong idiom, wrong preposition, broken grammar, muddled word order, a sentence that does not parse
- stacked glosses in parentheses that repeat the word before them, or two alternatives given for one word
- a phrase whose meaning cannot be made out from the English

DO NOT FLAG
- the fixed vocabulary of this translation: trust, those who trust, cover over [the truth], set up partners [with God], be wary, wariness [of God], break away [from God's command], sound deeds, offense, fault, requital, Day of Standing, all realms, trustee, turn back, sent down, oppressive testing, the later life, the Hereafter, inviolable place of prostration
- transliterated words between asterisks (*ṣalāh*, *zakāh*, *dīn*, *ḥanīf*), names, "the All-Merciful, the Ever-Merciful"
- short words in square brackets that English grammar needs
- solemn or old-fashioned word order that still reads well, repetition, long sentences, sentences that begin or end mid-thought because the verse does
- the meaning. You are judging the English only.

Most verses need no flag. Give each flag a severity: 3 = unintelligible or plainly wrong English; 2 = stiff, a reader stops; 1 = slightly awkward.

Return JSON only: {"flags": [{"ref": "22:2", "phrase": "<exact words from the verse>", "severity": 3, "why": "<up to 8 words>", "plain": "<natural wording that keeps the meaning>"}]}
If nothing needs a flag, return {"flags": []}."""


MEANING = """Reasoning strength: 16.
A Qur'an translation has been put into plainer English. For each verse you get AR (the Arabic), OLD (the earlier, stiffer, literal wording) and NEW (the plain wording). Check that NEW says what AR says. Use OLD as a guide to the literal sense. Report only real errors of meaning in NEW.

REPORT
- lost: a word or phrase of AR that carries meaning and is missing from NEW (a person, a thing, a condition, "only", "all", a second name of God, a whole clause)
- link: wa-, fa-, thumma, bal, lakin, hatta idha, idh of AR lost where NEW starts a new sentence or clause
- emphasis: inna (with or without la-), la-qad, la- ... -nna, innama, a doubled or fronted pronoun, lan with nothing in NEW that carries it ("surely", "truly", "do", ", for" when it gives the reason, "never", "only", "it is He who")
- added: NEW states something AR does not say, outside square brackets
- wrong: a different person or number that changes who acts or is spoken to, the wrong tense, a negation lost or added, a wrong referent, a wrong sense of a word, clauses joined so that the logic changes

DO NOT REPORT
- plainer wording with the same sense, a changed word order, one sentence split into two
- one "surely" that serves two inna in the same short sentence; a wa- that English joins with a comma
- "human beings / they" or "those who" for a generic singular ("the human being", "whoever")
- "God is X" for "God has always been X"; a past form of general truth given as a present
- words in [square brackets]; the fixed vocabulary: trust, cover over [the truth], be wary, set up partners, sound deeds, break away, sent down, *transliterated words*
- a verse that begins or ends mid-sentence, speech marks, punctuation
- a rendering you would merely have worded differently, or a traditional reading NEW does not follow

Most verses have no error. Return JSON only: {"flags": [{"ref": "22:2", "kind": "lost|link|emphasis|added|wrong", "phrase": "<exact words from NEW, or for lost the words from AR>", "severity": 3, "why": "<up to 15 words>", "plain": "<corrected wording of that part>"}]}
severity 3 = the verse now says something else or misses a clause; 2 = a detail is lost or changed; 1 = a nuance.
If there is nothing to report, return {"flags": []}."""


def verses(conn, tag: str) -> list[tuple[str, str]]:
    staged = {(r[0], r[1]): r[2] for r in conn.execute(
        "SELECT chapter, verse, COALESCE(final_text, draft_text) FROM translation_revisions "
        "WHERE run_tag=? AND status IN ('approved','edited')", (tag,))}
    return [(f"{ch}:{v}", staged.get((ch, v)) or tr.to_god(text)) for ch, v, text in conn.execute(
        "SELECT chapter, verse, COALESCE(revised_text, translation_text) FROM ai_translations "
        "WHERE config_id=? ORDER BY 1, 2", (tr.CONFIG_ID,))]


def chunks(items: list[tuple[str, str]], max_chars: int, max_n: int) -> list[list[tuple[str, str]]]:
    out, cur, size = [], [], 0
    for ref, text in items:
        if cur and (size + len(text) > max_chars or len(cur) >= max_n):
            out.append(cur)
            cur, size = [], 0
        cur.append((ref, text))
        size += len(text)
    return out + ([cur] if cur else [])


def scan(args):
    conn = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    seen = json.load(open(args.out, encoding="utf-8")) if os.path.exists(args.out) else {}
    todo = [(r, t) for r, t in verses(conn, args.tag) if seen.get(r, {}).get("text") != t
            and (not args.surah or r.startswith(f"{args.surah}:"))]
    jobs = chunks(todo, args.chars, args.per_call)
    print(f"{len(todo)} verses to read in {len(jobs)} calls", flush=True)

    def work(job):
        user = "\n".join(f"{r} | {t}" for r, t in job)
        for wait in (30, 60, 120, 240, 0):  # the server reloads after a crash
            t0 = time.time()
            try:
                content, _ = tr.call_model(args.model, [{"role": "system", "content": SYSTEM},
                                                        {"role": "user", "content": user}], max_tokens=8000)
            except Exception as ex:
                print(f"  model error at {job[0][0]}, retry in {wait}s: {ex}", flush=True)
                time.sleep(wait)
                continue
            js = tr.parse_json(content)
            if js is not None:
                return job, js.get("flags") or [], time.time() - t0
        return job, None, 0

    with concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
        for n, fut in enumerate(concurrent.futures.as_completed([pool.submit(work, j) for j in jobs]), 1):
            job, flags, el = fut.result()
            if flags is None:
                print(f"[{n}/{len(jobs)}] {job[0][0]} not read", flush=True)
                continue
            text = dict(job)
            for r, t in job:
                seen[r] = {"text": t, "flags": []}
            for f in flags:
                r = str(f.get("ref"))
                # A phrase the verse does not contain is a misreading, not a finding.
                if r in text and f.get("phrase") and str(f["phrase"]).strip(" .…") in text[r]:
                    seen[r]["flags"].append({k: f.get(k) for k in ("phrase", "severity", "why", "plain")})
            with open(args.out + ".tmp", "w", encoding="utf-8") as fh:
                json.dump(seen, fh, ensure_ascii=False)
            os.replace(args.out + ".tmp", args.out)
            print(f"[{n}/{len(jobs)}] {job[0][0]}–{job[-1][0]} {el:.0f}s flags={sum(len(seen[r]['flags']) for r, _ in job)}",
                  flush=True)


def meaning(args):
    conn = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    seen = json.load(open(args.out, encoding="utf-8")) if os.path.exists(args.out) else {}
    if args.pairs:   # a test file: [{"ref", "old", "new"}]
        rows = [(p["ref"], p["old"], p["new"]) for p in json.load(open(args.pairs, encoding="utf-8"))]
    else:
        rows = [(f"{r[0]}:{r[1]}", r[2], r[3]) for r in conn.execute(
            "SELECT chapter, verse, original_text, COALESCE(final_text, draft_text) FROM translation_revisions "
            "WHERE run_tag=? AND status IN ('approved','edited') ORDER BY 1, 2", (args.tag,))]
    arabic = {f"{r[0]}:{r[1]}": r[2] for r in conn.execute("SELECT chapter, verse, text_uthmani FROM verses")}
    text = {r: n for r, _, n in rows}
    todo = [(r, f"{r}\nAR  {arabic[r]}\nOLD {tr.to_god(o)}\nNEW {n}") for r, o, n in rows
            if seen.get(r, {}).get("text") != n and (not args.surah or r.startswith(f"{args.surah}:"))]
    jobs = chunks(todo, args.chars, args.per_call)
    print(f"{len(todo)} verses to compare in {len(jobs)} calls", flush=True)

    def work(job):
        user = "\n\n".join(b for _, b in job)
        for wait in (30, 60, 120, 240, 0):
            t0 = time.time()
            try:
                content, _ = tr.call_model(args.model, [{"role": "system", "content": MEANING},
                                                        {"role": "user", "content": user}], max_tokens=8000)
            except Exception as ex:
                print(f"  model error at {job[0][0]}, retry in {wait}s: {ex}", flush=True)
                time.sleep(wait)
                continue
            js = tr.parse_json(content)
            if js is not None:
                return job, js.get("flags") or [], time.time() - t0
        return job, None, 0

    with concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
        for n, fut in enumerate(concurrent.futures.as_completed([pool.submit(work, j) for j in jobs]), 1):
            job, flags, el = fut.result()
            if flags is None:
                print(f"[{n}/{len(jobs)}] {job[0][0]} not read", flush=True)
                continue
            for r, _ in job:
                seen[r] = {"text": text[r], "flags": []}
            for f in flags:
                if str(f.get("ref")) in dict(job):
                    seen[str(f["ref"])]["flags"].append({k: f.get(k) for k in ("kind", "phrase", "severity", "why", "plain")})
            with open(args.out + ".tmp", "w", encoding="utf-8") as fh:
                json.dump(seen, fh, ensure_ascii=False)
            os.replace(args.out + ".tmp", args.out)
            print(f"[{n}/{len(jobs)}] {job[0][0]}–{job[-1][0]} {el:.0f}s flags={sum(len(seen[r]['flags']) for r, _ in job)}",
                  flush=True)


def findings(path: str, least: int) -> list[tuple[str, dict]]:
    data = json.load(open(path, encoding="utf-8"))
    out = [(r, d) for r, d in data.items() if any(int(f.get("severity") or 0) >= least for f in d["flags"])]
    return sorted(out, key=lambda x: tuple(map(int, x[0].split(":"))))


def show(args):
    rows = findings(args.file, args.min)
    print(f"{len(rows)} verses with severity {args.min} or more")
    for r, d in rows[args.offset:args.offset + args.limit]:
        print(f"\n{r} {d['text']}")
        for f in d["flags"]:
            if int(f.get("severity") or 0) >= args.min:
                print(f"   {f['severity']} “{f['phrase']}” {f['why']} → {f['plain']}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=os.environ.get("QURAN_DB", os.path.join(tr.HERE, "data", "quran.db")))
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("scan")
    p.add_argument("--tag", required=True)
    p.add_argument("--model", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--chars", type=int, default=3500, help="most English characters per call")
    p.add_argument("--per-call", type=int, default=20)
    p.add_argument("--surah", type=int, help="only this one")
    p.set_defaults(func=scan)
    p = sub.add_parser("meaning")
    p.add_argument("--tag", required=True)
    p.add_argument("--model", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--pairs", help="compare the pairs in this file instead (to test the checker)")
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--chars", type=int, default=5000)
    p.add_argument("--per-call", type=int, default=8)
    p.add_argument("--surah", type=int, help="only this one")
    p.set_defaults(func=meaning)
    p = sub.add_parser("show")
    p.add_argument("--file", required=True)
    p.add_argument("--min", type=int, default=2)
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--limit", type=int, default=40)
    p.set_defaults(func=show)
    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
