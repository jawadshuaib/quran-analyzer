# Review checklist for `translation_revisions` (Claude review loop)

These are the house rules in short. The full text is in `docs/translation-style.md` and `roots/backend/translation_glossary.json`.

Each draft is compared against **PRE** (the current text with Allah → God) and the **Arabic**.

## Approve the draft only if all of these hold

1. **Nothing is added and nothing is dropped.** Every change maps to a listed issue, a glossary word, a coinage, or plainly unnatural English. The draft adds no meaning to make a glossary word fit. (Example: 42:5 "once originated" was added meaning.)
2. **Glossary words fit their sense in context.** If the corpus lemma misleads (as with 42:5 *yatafaṭṭarna*), keep PRE's wording for that word and note "glossary exception candidate".
3. **No synonym drift.** Every `[vocab]` WARN word must be justified. Swaps toward the traditional wording get reverted to PRE's word (for example "righteous deeds", "sins", "mankind", "innate", "Paradise" for *jannah*).
4. **Brackets.** Words that are not in the Arabic go in [square brackets], and "[with God]" keeps its brackets. Parentheses used in PRE may stay.
5. **Qur'an-only wording.**
   - Never use: Allah, Islam, Muslim, believe, faith, religion, prayer, disbelief, unbeliever, infidel, halal, haram.
   - ʾāmana is rendered "trust".
   - kafara is rendered "cover over [the truth]", or "[it]" / "[My favor]" when the verse sets it against gratitude.
6. **The English is natural** and contains no hyphenated coinages.
7. **Transliterations stay italic** (*ṣalāh*, *zakāh*, *dīn*, *ḥanīf*, and so on), and "the *dīn*" keeps its article where the Arabic has one.

8. **The translation note has been read, and its argument is respected.**
   - `queue` prints a `NOTE [old] -> [new]` line with the note's paragraph whenever a changed word is discussed there. Read it before judging.
   - If the note argues against a rendering ("rather than difficult"), that rendering is not allowed, even when it is the usual gloss. Find plain English for the sense the note defends.
   - Only an owner ruling or an approved glossary word overrides a note. Say so in the verdict's note, because the translation note must then be rewritten at release.
   - Never call something a meaning error without checking the note first. (14:20 was wrongly "corrected" to "not difficult for God".)

## Verdicts

Write a JSON list, then apply it with `verdict --tag batch1 --file <file>`:

- `{"ref": "2:6", "status": "approved"}`
- `{"ref": "6:14", "status": "edited", "final_text": "...", "note": "restored [with God] brackets"}`. Edited text is gated again and refused if it fails.
- `{"ref": "x:y", "status": "rejected", "note": "..."}` is only for cases that need an owner decision. The verse keeps its current text until then.

Prefer **edited** over rejected whenever the fix is clear. Keep each edit as close as possible to the draft.

## Recurring patterns

Add them to `eval/translation_runs/patterns.md`. They become candidates for the next glossary batch. Don't change glossary meanings mid-run without the owner. A scoping fix (a per-verse exception) is fine, but log it.
9. **The surrounding verses have been read.** The root and the dictionaries give the range of a word; the verses around it decide which sense to pick (owner, 2026-12-22). Check at least two verses on either side before you change or approve a word that has more than one sense.
