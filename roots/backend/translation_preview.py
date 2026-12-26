"""Build a preview copy of the database with every staged change applied, for the LOCAL site only.

    python3 translation_preview.py            # (re)build data/quran-preview.db and point data/quran.db at it
    python3 translation_preview.py --off      # point data/quran.db back at the real database

The real database (QURAN_DB) is only read. The live tables there stay as they are, so a prod sync
cannot pick up staged text. Restart the local backend after either command.
"""
import argparse
import json
import os
import sqlite3
import time

import expression_revise as xr
from exegesis_rewrite import spelling
import translation_notes as tn
import translation_revise as tr

HERE = os.path.dirname(os.path.abspath(__file__))
REAL = os.environ.get("QURAN_DB") or os.path.realpath(os.path.join(HERE, "data", "quran.db"))
LINK = os.path.join(HERE, "data", "quran.db")
PREVIEW = os.path.join(HERE, "data", "quran-preview.db")
TAG = "batch1"


def point_link(target: str) -> None:
    if os.path.lexists(LINK) and not os.path.islink(LINK):
        raise SystemExit(f"{LINK} is a real file, not a link; left alone")
    tmp = LINK + ".new"
    if os.path.lexists(tmp):
        os.remove(tmp)
    os.symlink(target, tmp)
    os.replace(tmp, LINK)


def apply(conn: sqlite3.Connection) -> dict:
    conn.row_factory = sqlite3.Row
    n = dict(verses=0, notes=0, notes_new=0, notes_dropped=0, exegesis=0, exegesis_new=0, expressions=0)
    verses = conn.execute(
        "SELECT a.id, a.chapter, a.verse, a.translation_text AS base, a.revised_text AS rev, "
        "COALESCE(a.departure_notes,'') AS note, a.departure_notes_original AS orig, r.final_text AS new "
        "FROM ai_translations a LEFT JOIN translation_revisions r ON r.chapter=a.chapter AND r.verse=a.verse "
        "AND r.run_tag=? AND r.status IN ('approved','edited') WHERE a.config_id=?", (TAG, tr.CONFIG_ID)).fetchall()
    for v in verses:
        live = v["rev"] or v["base"]
        new = spelling(v["new"] or tr.to_god(live))
        note = spelling(tn.assemble(conn, TAG, v).strip("\n")) if v["note"] or conn.execute(
            "SELECT 1 FROM translation_note_revisions WHERE run_tag=? AND chapter=? AND verse=?",
            (TAG, v["chapter"], v["verse"])).fetchone() else ""
        n["verses"] += new != live
        n["notes"] += note != v["note"].strip("\n")
        n["notes_new"] += bool(note) and not v["note"]
        n["notes_dropped"] += bool(v["note"]) and not note
        conn.execute("UPDATE ai_translations SET revised_text=?, departure_notes=?, departure_notes_original=? WHERE id=?",
                     (new if new != v["base"] else None, note or None,
                      v["orig"] if v["orig"] is not None or note == v["note"] else v["note"] or None, v["id"]))
    for r in conn.execute("SELECT exeg_id, new_markdown FROM exegesis_revisions WHERE run_tag=? "
                          "AND status IN ('approved','edited') AND COALESCE(new_markdown,'')<>''", (TAG,)).fetchall():
        n["exegesis"] += conn.execute("UPDATE verse_exegesis SET exegesis_markdown=? WHERE id=?",
                                      (r["new_markdown"], r["exeg_id"])).rowcount
    # The plain-style rewrites replace the revisions above. A negative exeg_id is a new note for a verse that had none
    # (an empty new_markdown there means: looked at and skipped).
    for r in conn.execute("SELECT exeg_id, chapter, verse, new_markdown, model FROM exegesis_rewrites "
                          "WHERE COALESCE(new_markdown,'')<>''").fetchall():
        text = spelling(r["new_markdown"])
        if r["exeg_id"] > 0:
            n["exegesis"] += conn.execute("UPDATE verse_exegesis SET exegesis_markdown=?, model_used=?, "
                                          "template_version='plain-1' WHERE id=?",
                                          (text, r["model"], r["exeg_id"])).rowcount
        else:
            conn.execute("INSERT INTO verse_exegesis (chapter, verse, page_key, exegesis_markdown, model_used, review_status, "
                         "hidden, template_version) VALUES (?,?,?,?,?,'approved',0,'plain-1')",
                         (r["chapter"], r["verse"], f"{r['chapter']}:{r['verse']}", text, r["model"]))
            n["exegesis_new"] += 1
    for r in conn.execute("SELECT slug, new_doc FROM expression_revisions WHERE run_tag=? "
                          "AND status IN ('approved','edited') AND COALESCE(new_doc,'')<>''", (TAG,)).fetchall():
        d = xr.from_doc(spelling(r["new_doc"]))
        n["expressions"] += conn.execute(
            "UPDATE expressions SET title=?, gloss=?, summary=?, explanation=?, variation=?, occurrences_json=?, "
            "for_researchers_json=? WHERE slug=?",
            (d["title"], d.get("gloss", ""), d.get("summary", ""), d.get("explanation", ""), d.get("variation", ""),
             json.dumps(d["occurrences"], ensure_ascii=False), json.dumps(d["for_researchers"], ensure_ascii=False),
             r["slug"])).rowcount
    conn.commit()
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--off", action="store_true")
    args = ap.parse_args()
    if args.off:
        point_link(REAL)
        print("local site reads the real database again; restart the backend")
        return
    assert os.path.realpath(REAL) != os.path.realpath(PREVIEW)
    t, tmp = time.time(), PREVIEW + ".tmp"
    for f in (tmp, tmp + "-wal", tmp + "-shm"):
        if os.path.exists(f):
            os.remove(f)
    src, dst = sqlite3.connect(f"file:{REAL}?mode=ro", uri=True, timeout=60), sqlite3.connect(tmp)
    src.backup(dst)
    src.close()
    n = apply(dst)
    dst.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    dst.close()
    for f in (PREVIEW + "-wal", PREVIEW + "-shm"):
        if os.path.exists(f):
            os.remove(f)
    os.replace(tmp, PREVIEW)
    point_link(PREVIEW)
    print(n, f"{time.time() - t:.0f}s; restart the backend")


if __name__ == "__main__":
    main()
