# Word-by-word glosses: bring them in line with the verse (owner, 2026-12-26)

Owner: 57:7 showed "believe" under a verse that says "Trust". "Process the verses in a scheduled loop and fix these discrepancies. In some cases it might be okay for the word to be off a little … so be careful." The word definition pages (/word/57:7/1) may need the same.

Tools (roots/backend, QURAN_DB = the main checkout's DB): `word_gloss_align.py` finds the verse's own word for each Arabic word; `word_gloss_rules.py list|words|auto|stage`; rules in `word_gloss_rules.txt`; `word_gloss_revise.py apply --go` writes the LOCAL site (restores the old glosses first, so it can be rerun; backups `word_gloss_before`, `word_glosses_before`). Muse is no use for the glosses (thinks aloud, copies the example). NOT on the live site: ask the owner first.

## Steps
1. DONE 2026-12-26 12:00: rules for the ~420 most frequent forms; about 7,600 glosses changed (2,700 of them only Allah -> God), 2,400 kept on purpose. About 450 changes read in samples; early samples had ~8% broken grammar, fixed since; not every change has been read.
2. DONE 2026-12-26 12:45: all ~2,300 distinct changes read, about 90 repaired (CLEAN list in word_gloss_rules.py + single words at the end of the rules file). After adding rules, read only the new ones. A single-word line (`ch:v:pos | gloss`) must be checked against the Arabic word at that position: two of the first twenty sat on the wrong word. Old text of the step: Fix through the rules file. Look for: broken grammar, lost "and/so/the/his", wrong number or tense, singular nouns given "those who".
3. TAIL: `list 0 300`, about 4,400 open words in 2,500 lemmas. A synonym or a more literal form is FINE (`keep all`); change only another idea, an odd coinage, a neighbour's meaning, a traditional word we dropped.
4. NEIGHBOUR ERRORS: glosses that belong to the next word (57:7:8 fihi "of what", 10:23:16 mata' "your own selves", 17:111:9 yakun "taken"). They come from preferred_source align_fix*. For words without a root compare with `word_glosses` and with the usual gloss of the same form (about 2,500 rare ones); for rooted words about 1,000 (see susp.py logic: gloss shares nothing with word_glosses nor with the usual glosses of the lemma).
5. DEFINITIONS (`ai_word_meanings.meaning_detailed` and the note fields): they argue for the old word ("the intended meaning is 'believe'"), say Allah, and are long. When the alt-notes run is over, let Muse rewrite 10-12 in the plain style from the verse, the new gloss and the root sense; check by hand; SHOW THE OWNER before/after before running it over the rest.
6. Report, and ask before syncing to the live site.

## Search index (2026-12-26): NOT published
English vectors rebuilt from the new wording were tested against the old ones on the 65 gold queries: 2 better, 5 worse, 58 same (MRR 0.363 against 0.370). The losses are traditional words ("gratitude increases blessing" 4 -> not found). The old vectors stay, locally and live; the new ones are in data/quran-embeddings-new-wording.db. If this is taken up again: embed our wording TOGETHER with the traditional one, and publish only if it scores better.

## Side job, finished
Pickthall / Yusuf Ali comparison notes: applied and LIVE 2026-12-26 13:21 (46 sentences by hand in alt_notes_hand.py). Nothing left to do; the scheduled prompt's line about alt_notes.log can be ignored.
