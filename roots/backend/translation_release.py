"""Write every staged change into the live tables of a database: verse texts, translation notes, exegesis (rewrites and new
notes), expressions, the notes under "See translation by X", and verse quotes elsewhere.

    python3 translation_release.py --db PATH          # refuses if the database was already released

Backups of every table it changes are kept in the same database as <table>_before_release_20261226. The released wording is also
kept in translation_release; the Vocabulary Studio's "revert" goes back to it. Run align_note_anchors.py afterwards.
"""
import argparse, os, sqlite3, time

import alt_notes_refresh as alt
import translation_preview as tp
import translation_release_quotes as rq

TAG = "before_release_20261226"
TABLES = ["ai_translations", "verse_exegesis", "expressions", "verse_alt_translations", "note_word_anchors",
          "root_core_meanings", "verse_poetry_notes", "root_poetry_comparisons", "root_poetic_lexicon"]
NOTES = os.path.join(tp.HERE, "eval", "release_20261226", "alt_notes.jsonl")
# The site had added a remark to 50:16 by itself (from a reader's question, 2026-06-05); kept, in the present style.
N5016 = ("\n  - The clause وَنَحْنُ أَقْرَبُ has no verb in Arabic. A clause of this kind describes how things are, and not something "
         "that happens at one moment. So God’s nearness is stated as a lasting fact.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", required=True)
    a = ap.parse_args()
    t0 = time.time()
    c = sqlite3.connect(a.db, timeout=120)
    if c.execute("SELECT 1 FROM sqlite_master WHERE name='translation_release'").fetchone():
        raise SystemExit("already released; nothing done")
    for t in TABLES:
        c.execute(f"CREATE TABLE {t}_{TAG} AS SELECT * FROM {t}")
    c.commit()
    old = {(x, y): z for x, y, z in c.execute(
        "SELECT chapter, verse, COALESCE(revised_text, translation_text) FROM ai_translations WHERE config_id=10")}
    print(tp.apply(c))
    c.row_factory = None
    note = c.execute("SELECT departure_notes FROM ai_translations WHERE config_id=10 AND chapter=50 AND verse=16").fetchone()[0]
    c.execute("UPDATE ai_translations SET departure_notes=? WHERE config_id=10 AND chapter=50 AND verse=16", (note + N5016,))
    c.execute("UPDATE ai_translations SET departure_notes_original=NULLIF(departure_notes,'') WHERE config_id=10")
    c.execute("CREATE TABLE translation_release (chapter INTEGER NOT NULL, verse INTEGER NOT NULL, revised_text TEXT, "
              "departure_notes TEXT, released_at TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY (chapter, verse))")
    c.execute("INSERT INTO translation_release (chapter, verse, revised_text, departure_notes) SELECT chapter, verse, revised_text, "
              "departure_notes FROM ai_translations WHERE config_id=10")
    print("quotes", rq.apply(c))
    print("alt notes", alt.apply_notes(c, old, NOTES))
    c.commit()
    print(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
