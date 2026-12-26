"""Verse quotes in the Root Sense passages, poetry notes, comparisons and lexicon that still had the wording from before
the December 2026 translation. Used by translation_release.py locally and, with the same guards, on the live database.

    python3 translation_release_quotes.py DB [--go]
"""
import sqlite3, sys

F = {
 ("root_core_meanings", "passage"): [
  (933, "'whoever enters it is secure' (3:97)", "'whoever enters it is safe' (3:97)"),
  (1008, '"whoever follows My guidance" (2:38)', '"those who follow My guidance" (2:38)'),
  (1091, "'Shall I inform you of better than that?' (3:15)", "'Shall I tell you of something better than that?' (3:15)"),
  (1097, '"Obey Allah and the Messenger" (3:32), and "whoever obeys the Messenger has obeyed God"', '"Obey God and the Messenger" (3:32), and "Whoever obeys the Messenger has truly obeyed God"'),
  (1124, '"Upon Allah let the believers rely" (9:51), and He is "the best Disposer of affairs" (3:173)', '"And it is on God that those who trust should rely" (9:51), and "how excellent a trustee He is!" (3:173)'),
  (1165, "'My path, straight' (6:153)", "'this is My path, a straight one' (6:153)"),
  (1215, "'if you return, We return' (17:8)", "'if you go back [to it], We will go back too' (17:8)"),
  (1465, '"Excellent is the reward of the workers" (39:74)', '"And how excellent a reward for those who work!" (39:74)'),
  (1547, '"It is my staff; I lean upon it" (20:18)', '"It is my staff. I lean on it" (20:18)'),
  (1586, "'I fled from you when I feared you' (26:21)", "'I fled from you because I was afraid of you' (26:21)"),
  (1586, "'Where is the escape?' (75:10)", "'Where can we escape?' (75:10)"),
  (1676, "'If you do not go forth, He will punish you' (9:39)", "'If you do not go out, He will punish you painfully' (9:39)"),
  (1816, "Solomon is promised the throne 'before your glance returns to you' (27:40)", "Solomon is promised the throne 'before you can blink' (27:40), literally before his glance returns to him"),
  (1845, "'after they had despaired' (42:28)", "'after they have lost hope' (42:28)"),
  (1845, "'do not despair of the mercy of Allah' (39:53)", "'do not lose hope of God’s mercy' (39:53)"),
  (1889, "'two complete years' (2:233)", "'for two full years' (2:233)"),
  (2063, "'while I am an old woman' (11:72)", "'when I am an old woman' (11:72)"),
  (2064, "'your son has stolen' (12:81)", "'your son has surely stolen' (12:81)"),
  (2212, "'Burn him, and support your gods' (21:68)", "'Burn him, and help your gods' (21:68)"),
  (2546, '"hearts reached the throats" (33:10)', '"your hearts rose to your throats" (33:10)'),
  (2638, "'banished from the land' (5:33)", "'driven out of the land' (5:33)"),
  (2883, '"They used to sleep but little of the night" (51:17)', '"They used to sleep only a little of the night" (51:17)'),
 ],
 ("verse_poetry_notes", "note_markdown"): [
  (9, '"they took their oaths as a **shield**"', '"They have used their oaths as a **cover**"'),
  (72, "“if you are believers”", "“if you trust”"),
  (187, "“Allah is poor, while we are rich.”", "“Surely God is poor, and we are rich.”"),
  (282, "“Our Lord is Allah”", "“Our Lord is God”"),
  (387, "“to Him belongs [all] praise”", "“to Him belongs praise”"),
  (402, "“from the heavens and the earth at all”", "“from the heavens or the earth”"),
 ],
 ("root_poetry_comparisons", "comparison_markdown"): [
  (24, '"**the King of mankind**" (114:2)', '"**The King of humankind**" (114:2)'),
  (29, '*"we have no knowledge except what You have taught us"* (2:32)', '*"We know only what You have taught us"* (2:32)'),
  (54, '"He is the best of providers"', '"God is truly the best of providers"'),
  (55, '"*call upon Me, I will respond to you*" (40:60)', '"*Call upon Me, and I will answer you*" (40:60)'),
  (57, '"intensely hot" (101:11; 88:4)', '"scorching" (101:11; 88:4)'),
 ],
 ("root_poetic_lexicon", "lexicon_markdown"): [
  (4, '"I will not speak today to any human"', '"today I will not speak to any human being"'),
  (12, 'spend "out of what We have provided" (2:3)', 'spend "from what We have provided" (2:3)'),
  (70, '"*When is this promise?*"', '"*When will this promise come true?*"'),
 ],
}


def apply(conn):
    done, skipped = 0, []
    for (t, c), rows in F.items():
        for i, old, new in rows:
            r = conn.execute(f"SELECT {c} FROM {t} WHERE id=?", (i,)).fetchone()
            if r and r[0].count(old) == 1:
                conn.execute(f"UPDATE {t} SET {c}=? WHERE id=?", (r[0].replace(old, new), i))
                done += 1
            elif not (r and new in r[0]):
                skipped.append((t, i, old))
    return done, skipped


if __name__ == "__main__":
    conn = sqlite3.connect(sys.argv[1], timeout=60)
    print(apply(conn))
    conn.commit() if "--go" in sys.argv else conn.rollback()
