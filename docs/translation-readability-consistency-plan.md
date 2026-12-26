# Translation readability and consistency — study and plan

Status (2026-12-20): **Phase 0 ruled by the owner**. Rulings: Qur'an-only with no hadith; ʾāmana = trust; kafara = cover over [the truth]; God, not Allah; hard cases stay transliterated with a tooltip. They are in `docs/translation-style.md`. The first glossary batch is in `roots/backend/translation_glossary.json`, and the owner approved all 17 entries. The 40-verse calibration is done (2026-12-21): Muse passed 40/40 at 27 s a verse; results and fixes are in `docs/translation-calibration-1.md`. Next: the owner answers three glossary questions, then the full 1,464-verse run with the 30-minute review loop. Nothing in the live translation has changed.

## 1. What is wrong, and why

The main translation (`ai_translations`, config 10) was written in one batch in March 2026 by gpt-5.1,
**one verse at a time**. The prompt told the model to follow each root's Qur'anic usage and cognates,
but gave it **no shared glossary and no style guide**. So every verse made up its own English for
the root sense. That one cause produced both problems:

- **Dry coinages.** The model packed the root image into the English word itself: "split‑originated"
  for *faṭara*, "a deviant‑from‑error" for *ḥanīf*, "judgment‑way" for *dīn*, "covering‑forgiveness"
  for *maghfirah*.
- **Inconsistency.** The same word comes out differently in different verses, because no verse knew
  what the others had said.

Later passes (term surveys, the ṣalāh/zakāh work, the 21 ours-fixes) fixed about 14 ritual roots,
one root at a time. Nothing has ever made the rest of the vocabulary consistent.

Two related findings:

- The **word tooltips** (`ai_word_meanings`) were generated separately, and they often disagree with
  the verse text. For example, at 2:54 the verse says "O my people" but the tooltip says "O my
  standing ones".
- The **Translation Notes** under each verse (`departure_notes`) are written in the first person to
  justify each coinage ("I rendered this as 'split‑originated' because…"). They will need updating
  wherever the text changes.

## 2. How big it is (measured on the local DB)

Counts come from matching words in the English, so treat them as approximate.

| Word | Verses | Current renderings |
|---|---|---|
| *ḥanīf* | 12 | 10 different: "pure devotee", "devotedly‑upright one", "pure incliner", "deviant‑from‑error", "one who turns away (from deviation)", "hanīf", "inclining away", "devoting yourselves exclusively", "deviant‑from‑bending one", "hanīfs" |
| *dīn* | 82 | judgment 36 (mostly "Day of Judgment", which is fine), judgment‑way 14, way of life 7, judgment‑system 6, judgment‑order 5, *dīn* 5, religion 4, system 2 |
| *ʾāmana* | 478 | believe 206, trust 199, "attain faith" 66 |
| *ittaqā* | 158 | wary 53, mindful 38, conscious 33, protect 11, ever‑conscious 7, shield 5, other 11 |
| *kafara* | 269 | cover (over) 182, deny 65, reject 11, ungrateful 6 |
| *ghafūr* | 91 | All‑Covering 37, Forgiving 18, Ever‑Covering 15, All‑Forgiving 8, Covering‑Forgiver 6, Ever‑Forgiving 5 |
| *yawm al‑qiyāmah* | 70 | Day of Standing 55, Day of Resurrection 13, Day of Rising 2 |
| Allah / God | — | "Allah" in 1,701 verses, "God" in 198, both in 11 |

- About **1,550 verses (25%)** contain at least one of 20 key words that have split renderings.
- **444 verses** contain a non-standard hyphen coinage (289 different coinages). Standard compounds
  like "All‑Knowing" and "date‑palms" are excluded from that count.
- **Dryness goes beyond hyphens.** I read 40 random verses. About 8 of them read awkwardly, for
  example "the One who has extended you with what you know" (26:132), "the cattle‑beasts of the
  livestock" (22:34) and "for the precedent of Allah, any shifting" (35:43). That suggests roughly
  1,000–1,300 dry verses in total.
- **Most verses are fine.** About 30 of the 40 sampled verses need no change.

## 3. Local model pilot (Muse Glimmer 1.5 30B, LM Studio, 2026-12-20)

I tested 4 verses (6:79, 30:30, 4:125, and 112:2 as a control). The model got the current text, the
Arabic, a word-by-word gloss and a small glossary marked mandatory.

**Example result for 6:79:**
> Indeed, I have turned my face toward the Originator of the heavens and the earth, as a ḥanīf,
> inclining to God alone, and I am not of those who set up partners [with God].

**Speed.** At the default reasoning level (xhigh), each verse took 84–149 s. With "Reasoning
strength: 32" (medium), each took **35–60 s**. Quality was the same, and the control verse was left
untouched. At xhigh it made a needless change to the control. At ~45 s per verse that is about 80
verses an hour, or about 1,900 a day if left running.

**What it did well:**
- It removed every coinage.
- It applied every mandatory glossary entry.

**What went wrong:**
- **It drifted on words the glossary didn't fix.** "Allah" in one verse became "God" in the next.
  "The people" became "mankind". *Fiṭrah* became "innate nature", which is the traditional gloss
  slipping in.
- **It reworded clauses that were already fine**, e.g. "There is no altering…" became "There is no
  change in…".

So the model can do the work, but only if:
- the glossary gives exact wording;
- it is told exactly which spans to fix;
- code checks its output;
- someone reviews each change.

## 4. The key design point

A verse-by-verse pass on its own would recreate the inconsistency, because that is how it arose.
Each verse would again pick its own English. The two problems need different units of work:

- **Consistency is decided per word.** A glossary says what each Arabic word becomes in English and
  when.
- **Readability is fixed per verse**, enforcing that glossary.
- **Code checks every result.** A verse that uses the lemma without the glossary rendering fails.

So the order is: house rules → glossary → worklist → local revision → Claude review → knock-on
updates → release.

## 5. Plan

### Phase 0 — House rules (owner decisions, one sitting)
These are the owner's calls. They go into `docs/translation-style.md`, and every prompt quotes them.
1. **Allah or God.** Use one throughout. Today "Allah" is used in 89% of verses that name God.
2. **Kept-in-Arabic words.** Should *ḥanīf* (and *dīn*?) stay transliterated with a tooltip, as
   ṣalāh does, or be translated?
3. **The big four:** *ʾāmana* (trust or believe), *kafara* (cover over or deny, split by context?),
   *ittaqā* (wary, mindful or conscious), and *yawm al‑qiyāmah* (Day of Standing or of
   Resurrection).
4. **Readability principle (proposed).** The verse says it in plain English. The root image lives in
   the word tooltip and the Translation Note, not in a hyphenated coinage. For example, *fāṭir*
   becomes "Originator" in the verse, and the "split open into being" image moves to the note.
   Readability must never mean switching to the traditional rendering. The glossary sets meaning;
   the verse pass only changes the English form.
5. **Style.**
   - No hyphen coinages.
   - Brackets only where English grammar needs them.
   - Modern, dignified register.
   - Consistent names (Abraham, Moses…).

### Phase 1 — Glossary (per word)
- **Scope:** every content word with ≥3 occurrences whose current renderings split, plus all divine
  names, plus every root that has a term survey. That is a few hundred words; the first step of the
  phase produces the exact list.
- **Evidence per word:**
  - every occurrence, with its current English;
  - the approved Root Sense passage (1,891 reviewed passages);
  - the term survey, where one exists;
  - the existing Translation Notes.
- **Who does what:** Muse drafts the senses, the canonical English per sense with its allowed
  inflections, and the rule for which sense applies where. Claude reviews every entry against the
  Qur'an-only principle. The owner signs off the top ~40 by frequency.
- **Storage:** a new table `translation_glossary` with columns (lemma, sense, rendering,
  allowed_forms, applies_when, keep_in_arabic, tooltip, status).

### Phase 2 — Worklist (code only, no model)
Each verse is flagged with specific issues:
- (a) it uses a glossary word, but the approved rendering is missing;
- (b) it contains a non-standard coinage;
- (c) it contains a phrase from a known-dry list;
- (d) it breaks the Allah/God rule.

An optional fast Muse readability score (low reasoning, ~10 s per verse) on the remaining verses
would catch dryness that has no hyphens.

Expected worklist: **~2,500–3,500 verses**. Every other verse is left alone.

### Phase 3 — Local revision (Muse, medium reasoning; resumable background job)
- **Per verse, the model gets:**
  - the Arabic and the word-by-word gloss;
  - the current text;
  - **the flagged issues only**;
  - the mandatory glossary entries for words in this verse;
  - the current Translation Note.
- **It returns:** the new text and a list of changes.
- **Code gates check that:**
  - every required glossary rendering is present;
  - there are no new coinages;
  - length is within 0.8–1.25× of the original;
  - italics and transliterations are kept;
  - there are no forbidden terms (Islamic, Muslim, halal, ritual prayer…);
  - edits stay inside the flagged spans, within a small budget;
  - the Allah/God rule holds.
- **On a failed gate:** one retry with the gate's message; if it fails again, the verse goes to
  Claude.
- **Output goes to a staging table** `translation_revisions` with status pending. The live site
  does not change.
- **Calibrate first.** Run 40 pilot verses: 25 real cases, 10 controls that need no change, and 5
  traps where a traditional gloss is tempting. Measure over-editing, glossary compliance and meaning
  drift, then choose the model by measurement: Muse 1.5 versus Qwen 3.8 27B, both installed. This
  follows the earlier lesson: calibrate any model on known cases before trusting it.

### Phase 4 — Claude review loop (every 30 min, `/loop` in its own session)
- **Each tick:** read the drafts finished since the last tick (~40), shown as compact diffs with the
  Arabic and the glossary entries involved.
- **Per draft:** approve, edit, or reject.
- **Patterns** (for example a recurring slip toward a traditional gloss) feed back into the
  glossary and the prompt, which are versioned. Affected earlier drafts are re-queued.
- **Mechanics:**
  - A small CLI (`translation_revise.py review-next / review-apply`) handles the state.
  - An operator doc `.claude/loop_translation_review.md` describes the loop.
  - Each tick's context stays small.

### Phase 5 — Knock-on updates (for approved verses)
- **Translation Notes:** notes that justify an old coinage are rewritten to match the new wording.
  The evidence stays. Muse drafts these, and the same loop checks them.
- **Word tooltips:** affected words are aligned to the glossary. They already disagree with the
  verse text today.
- **Alternative translations:**
  - Reader notes quote our text word for word, so a code check finds the stale ones.
  - Where our new wording now matches Pickthall (e.g. if *ʾāmana* becomes "believe"), the
    "traditional wording" difference disappears and that link should be hidden again.
- **Hover anchors:** `align_note_anchors.py`.
- **Search:** re-embed changed verses (only if the Voyage key is set by then).
- **Storage and revert safety:**
  - Approved text is written to `revised_text`, and the previous value is archived in a backup
    table. `translation_text` (the original) is never touched.
  - **Before writing anything:** guard the admin Vocabulary Studio "revert verse translations"
    button. It sets `revised_text` to NULL for every verse containing a root, so today it would
    silently wipe the new text.

### Phase 6 — Release in batches
- **Pilot batch first:** the 12 *ḥanīf* verses plus surah 6. The owner reads it before anything
  scales.
- **Then surah by surah:**
  - an admin diff page (old vs new);
  - sync `ai_translations`, `ai_word_meanings`, `verse_alt_translations` and the anchors to prod
    with `sync_tables_to_prod.sh`, which takes a prod backup first.

## 6. Time and cost
| Phase | Local GPU | Claude |
|---|---|---|
| Glossary (few hundred words) | ~8–10 h | ~20 words per tick, ~18 ticks |
| Revision (~3,000 verses) | ~38 h | ~40 diffs per tick, ~75 ticks |
| Notes and tooltips | ~25 h | checked in the same ticks |

That is about 4–6 days of mostly unattended running, plus owner checkpoints after Phase 0, after
the glossary's top 40, and after the pilot batch.

**Constraints:**
- No Ollama Cloud credits are needed.
- Muse uses ~16 GB. Don't run it alongside the other local loops: the poetry loop lesson was that
  swapping models thrashes 64 GB.

## 7. Risks
- **Drift toward traditional renderings.** Guarded by the glossary, plus an explicit check in
  Claude's review.
- **Over-editing.** Guarded by issue-scoped edits, the diff budget and the controls.
- **Stale dependent content** (notes, alternative-translation notes, tooltips). Handled by Phase 5,
  plus a code check that every quoted string still occurs.
- **The Vocabulary Studio revert wiping new text.** Guarded before Phase 3 writes anything.
- **User highlights are safe.** Verse highlights anchor to Arabic word positions. Note highlights
  are anchored by quoting the passage, so a rewritten passage drops its highlight cleanly.
