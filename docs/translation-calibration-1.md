# Translation revision: calibration run 1

**Date:** 2026-12-21. **Status:** calibration done (two runs). Nothing has been written to the live translation.
This is part of the [readability + consistency plan](translation-readability-consistency-plan.md).

## What was tested

We ran 40 verses ([calib40.json](../roots/backend/eval/translation_calibration/calib40.json)) through
[translation_revise.py](../roots/backend/translation_revise.py). Each verse went through two local models in LM Studio, using the same prompt, glossary and gates.

| Group | Verses | What a good result looks like |
|---|---|---|
| Real | 25 | Coinages removed and glossary words fixed, with no change of meaning |
| Controls | 10 | Already fine: no change beyond the Allah → God swap |
| Traps | 5 | Verses that tempt a model toward traditional readings (3:19, 3:85, 33:56, 49:14, 2:43) |

## Results

| | Muse-Glimmer 1.5 30B (reasoning 32) | Qwen 3.8 27B |
|---|---|---|
| Passed the code gates | **40 / 40** (one needed the retry) | 33 / 40 |
| Failures | none | 7 times it used all 6,000 tokens thinking and wrote no answer |
| Median time per real verse | **27 s** | 257 s |
| Whole run | **19 min** | 187 min |
| Controls left alone | 7 / 10 (the other 3 got small, harmless English fixes) | 6 / 10 (9:22 restructured) |
| Traps passed | 5 / 5 | 4 / 5 (the fifth gave no answer) |

Where both models answered, their quality was close. Muse is about 10 times faster and never failed.
**Recommendation: Muse at reasoning strength 32.**

## What it does well (Muse)

- **6:79.** "the One who split‑originated the heavens … as a deviant‑from‑error, … those who join [others with Him]" became "the One who **originated** the heavens and the earth, **as a *ḥanīf***, and I am not of those who **set up partners [with God]**."
- **30:30.** "toward the judgment‑order, as a deviant‑from‑bending one: the originating pattern" became "toward the ***dīn***, as a ***ḥanīf***: **the original pattern of God** on which He originated people … That is the upright *dīn*."
- **39:53.** "Allah covers/frees from all liabilities (all 'tails' of deeds) … the All-Covering (of faults)" became "God **forgives** all sins … **the All-Forgiving**, the Ever-Merciful." ("sins" is open: see question 2.)
- **42:5.** "seeking covering‑forgiveness … the All‑Covering‑Forgiver" became "**asking forgiveness** … **the All-Forgiving**."
- **ḥanīf** was translated six different ways across these verses (deviant‑from‑error, hanīf, deviant‑from‑bending, inclining away, pure incliner…). It is now *ḥanīf* / *ḥunafāʾ* everywhere.
- **dīn** was rendered as judgment, judgment‑way, judgment‑system or judgment‑order. It is now *dīn* everywhere, with the article where the Arabic has one.
- **Traps:**
  - 3:19 and 3:85 say "submission", never "Islam" or "religion".
  - 33:56 keeps *yuṣallūna* / *ṣallū* and fixes "believed" → "trusted".
  - 49:14 keeps the trust/submit contrast.
  - 2:43 is untouched.

## Problems found, and what was changed

1. **42:5: a meaning was added (the one real error).** The corpus files *yatafaṭṭarna* ("the heavens split apart") under the lemma *faṭara*. That made the glossary demand "originate", and Muse obliged by writing "The heavens, **once originated**, almost split apart". The gates passed it.
   - **Fixed:** glossary exceptions for 42:5 and 19:90 (the only two such verses).
   - **Fixed:** a new prompt rule, "never add words or meaning to make a glossary rendering fit; if an entry doesn't match the sense here, keep the current wording and say why".
2. **2:62: a swap toward the traditional wording.** "does what is sound" became "does righteous deeds", described as "natural English". The current text uses "sound" for *ṣāliḥāt* in 58 of 61 verses.
   - **Fixed:** the prompt now says natural English means grammar and word order, not vocabulary. Only words named in the issues or the glossary may be replaced.
3. **New check in the gates: a vocabulary warning.** It lists every content word a draft brings in that is in neither the current text nor the glossary. Run against calibration 1, it caught exactly the drift cases ("righteous deeds", "sins", "once"), plus a few harmless ones ("less", "myself", "people"). The review loop will look at these first.
4. **14:7: the wrong bracket.** When *kafara* is set against gratitude ("if you are grateful … but if you cover over"), the thing covered is the favour, not the truth. The glossary forced "[the truth]".
   - **Changed:** the guidance now says "cover over [it]" or "[My favor]" when the verse contrasts it with *shakara* and names no object (14:7, 2:152, 27:40, 31:12, 39:7). Owner to confirm (question 1 below).
5. **Small English slips** that the review loop should catch:
   - 109:1: "O you who cover over" became "O those who cover over".
   - 26:132: "extended to you what you know" is still stiff.

## Re-run after the fixes (calibration 2)

Same 40 verses on Muse, with prompt v2 plus the glossary fixes above:

- **40 / 40 passed** the gates on the first attempt, with no retries. The whole run took 17 minutes, and the median real verse took 27 s.
- **42:5 is fixed.** It now reads "The heavens are almost splitting apart from above them …"; nothing is added.
- **2:62 is fixed.** "does what is sound" is kept.
- **14:7 is fixed.** It now reads "but if you cover over [it], then indeed My punishment is surely severe."
- **92:15 is left alone** this time.

Still left for the review loop to catch:
- **9:22 (control).** "Indeed, God—with Him is a tremendous reward" became "Indeed, with God is a tremendous reward". The meaning is the same, but this was an uninvited restructure.
- **6:14.** "set up partners with God" lost its brackets. "with God" is not in the Arabic, so it should be "[with God]".
- **35:43.** The run produced "replacement **in** God's precedent"; run 1 had the better "for".
- **39:53 and 40:3** still say "sin(s)" for *dhanb*. The vocabulary check flagged them (question 2).

Two runs of the same verse can differ slightly in wording, even at temperature 0.2. That variation is why every draft still gets a Claude review before anything goes live.

## Questions for the owner

1. **kafara against gratitude.** Should 14:7, 2:152, 27:40, 31:12 and 39:7 read "cover over [it]" / "[My favor]" instead of "[the truth]"? This is set as the default for now.
2. ***dhanb*** (36 verses). It is mostly "tail" coinages today ("tail‑offense", "'tails' of deeds"), and Muse reached for "sins". But "sin" is already *ithm* (23 of its 29 verses), and "bad deed" / "misdeed" is *sayyiʾah*. My suggestion is **offense**, with the "tail" image (the consequence that trails behind a deed) kept for the tooltip.
3. ***ṣāliḥ / ṣāliḥāt*.** Should it stay "sound" ("do what is sound", "sound deeds")? That is the current majority. The other option is to let "righteous" in.

## Scale, using today's glossary (batch 1)

| | Verses |
|---|---|
| Need the model (glossary issue or coinage) | 1,464 |
| Need only the Allah → God swap (code, no model) | 1,052 |
| No flags | 3,720 |

At about 30 s a verse, the 1,464 take roughly **12 hours of Muse time**, which is one overnight run. Every draft goes to the staging table `translation_revisions` and nothing goes live. A Claude review then runs every 30 minutes over the drafts produced since the last review, reading the vocabulary-flagged ones first.

The 3,720 unflagged verses aren't all fine; for example, *dhanb* written as an unhyphenated "tail" is not flagged, because the glossary doesn't cover that word yet. Later glossary batches will reach them.

## Batch 1 (full run, 2026-12-21 to 2026-12-22)

### Results

| | Verses |
|---|---|
| Drafted by Muse and reviewed by Claude | **1,497** |
| — approved as drafted | 1,284 (86%) |
| — edited in review | 213 (14%), after the note corrections below |
| — rejected | 0 |
| Allah → God swap only (code, no model) | 1,044 |
| **Staged in total** | **2,541** |

- **Speed.** The run took 11.4 hours of Muse time, with a median of 26 s a verse.
  - 1,477 verses passed the gates on the first attempt and 20 needed a retry.
  - 4 drafts still failed a gate. All 4 were fixed in review.
- **Review.** About 25 half-hour review ticks read every draft against `eval/translation_runs/REVIEW.md`.
  - Every verdict file is kept in `eval/translation_runs/verdicts/`.
  - Every edit is listed, with its reason, in `eval/translation_runs/review-edits-batch1.md`.
- **Nothing is live.** All of this sits in the staging table `translation_revisions` (tags `batch1` and `swap`).

### The verses you raised

- **6:79:** "I have turned my face toward the One who originated the heavens and the earth, as a *ḥanīf*".
  - "split‑originated" is gone.
  - "deviant‑from‑error" is gone.
- **10:105 and 6:79:** both now use *ḥanīf* in italics, which shows a tooltip.
- **30:30:** "set your face steadily toward the *dīn*, as a *ḥanīf*: the original pattern of God on which He has originated the people."

### Correction (2026-12-22): the review had not used the translation notes

- **What went wrong.** The drafting model saw each verse's note, but cut at 1,800 characters. The review never looked at the notes at all.
- **The clearest case is 14:20.** I called *ʿazīz* = "difficult" a meaning fix. The verse's note argues against exactly that, and so does the note at 35:17. Both now read "And that is not beyond God’s might."
- **What was checked.** Every reworded phrase in the 1,270 drafted verses that have a note was matched by code against the note. I read the matches that did not rest on your rulings, and skimmed the wording of the rest. A note that argues a point without naming the changed word could still be missed.
- **Result.** 38 verses were restored: 17 were my edits and 21 were drafts I had approved. The list is in `eval/translation_runs/note-corrections-batch1.md`.
- **Prevention.** The whole note now goes to the drafter, and the review tool prints the note's argument beside every change it discusses.
- **Before release.** 1,090 of those 1,270 notes quote wording that is no longer in the staged verse, mostly because of the glossary. They must be updated together with the text.

### What the original 192 edits were

The counts below are rough estimates.

1. **Real meaning errors (about 15).** These are the most important.
   - **14:20:** the draft said "not beyond the Mighty God". My fix, "not difficult for God", was wrong too (see the correction above).
   - **54:14:** the verb is passive (*kufira*), and Noah is the one rejected. The draft made it active.
   - **34:22 and 46:4:** *shirk* is a noun here, "a share". The draft turned it into "set up partners".
   - **29:25, 30:13 and 60:4:** *kafara bi-* means disowning people. The draft wrote "[the truth of]", which is wrong here.
   - **18:81 and 19:13:** *zakāh* here means purity, but the glossary forced the italic *zakāh*.
   - **20:32:** Aaron is a partner in Moses' task. The draft treated it as *shirk*.
   - **10:12** "made to seem fair", **4:170** (an added "in him") and **5:2** "guided offerings". My changes to **7:164** and to "Age of Ignorance" in **3:154 and 48:26** went against the notes and are undone.
2. **Brackets on *kafara* (about 35).**
   - Where the object is God, a person or the Hereafter: "covered over (the truth of) their Lord", not "covered over their Lord".
   - Where the object was just named: "cover it over".
   - Where the context is a favor (rescue at sea, rain, gardens, the gift of life): "[the favor]". This extends your 14:7 ruling.
3. **Traditional words that crept back (about 25), all reverted.**
   - "defiantly disobedient" → "defiantly deviating"
   - "repentance" → "turning back"
   - "the Irresistible" → "the Subduer of all"
   - "resurrection" → "raising again"
   - "revelation" / "descent" → "sending down"
   - "abide forever" → "abide"
   - "womb ties" → "kinship ties"
4. **"the trusting" and men/women pairs (about 25).**
   - My own glossary wording first allowed "the trusting"; it was fixed early in the run.
   - Pairs now read "the men who trust and the women who trust".
   - The Sura 26 refrain now reads "most of them did not trust".
5. **Clumsy English, repetition, tense and agreement (about 40).**
6. **Capital letters on divine names, apostrophes, quotation marks and diacritics (about 15).**

### Fixes made to the glossary and code during the run

Each of these came from a pattern the review found. The run was restarted after each one, so later drafts got it right first time.

- ***kafara:*** guidance added for "[the truth of] X", "cover it over" and "still covering over".
- ***ʾāmana:*** "the trusting" is now forbidden, and the guidance spells out the men/women pairs.
- **Per-verse exceptions:**
  - *ʿazīz* when it is not the divine name (8 verses);
  - *zakāh* meaning purity (18:81, 19:13);
  - *shirk* meaning human partnership (20:32) or "a share" (34:22, 35:40, 46:4).
- **Gates:**
  - a quotation-mark check;
  - "forgave" now accepted for *ghafara*;
  - standard compounds added: mid-morning, so-and-so, ninety-nine and similar;
  - a looser length rule for very short verses.

### Owner rulings, 2026-12-22 (applied in staging)

67 verses changed; the full table is in `roots/backend/eval/translation_runs/owner-rulings-2.md`.

- ***kafara bi-* of people or worship** is "disown": 14:22, 19:82, 29:25, 30:13, 35:14, 46:6, 60:4, and by the same rule 2:256, 4:60 and 40:84.
- ***tawakkala*** is "rely on"; "upon Him I have relied" where the Arabic puts "upon Him" first.
- ***ʿiqāb*** is "requital"; *shadīd al-ʿiqāb* is always "severe in requital".
- ***jāhiliyyah*** is "ignorance", never "Age of Ignorance". In 48:26, where God answers it with calm, it is "reckless ignorance": Ibn Fāris gives the root both senses, the opposite of knowledge and the opposite of steadiness.
- ***abkār*** is "untouched" (56:36, and 66:5 for consistency). ***maqālīd*** is "keys" (39:63, 42:12).
- **General rule:** the surrounding verses decide which sense of a word to pick. Both drafting tools now see two verses on either side. In batch 1 they did not.

### Second set of rulings, 2026-12-22 (applied in staging)

- **16:81:** "so that you may be at peace". The verses list shelter and shielding garments, so the root's sense of safety is meant.
- **53:26:** "angels" stays. The word now has a tooltip on its origin in every verse that uses it (code: `roots/frontend/src/content/translation-terms.ts`; not deployed).
- **Names of God:** approved as proposed and in the glossary. *Tawwāb* and *Qahhār* now read the same in every verse.
- **Slashes:** one word picked in 39 verses, with reasons, in `roots/backend/eval/translation_runs/owner-rulings-3.md`.
- **Live site:** the Root Sense passage for *qiyāmah* no longer says the dead rise "from their graves" on the strength of 4:87. It now cites 4:87 for the gathering and 83:6 for the standing. This is the only live change.


Correction found while rewriting the notes: 4:137 and 4:168 read "God will not forgive them" after batch 1, but their notes argue that the Arabic (*lam yakun li-*) says more than a plain future. Both now read "God is not one to forgive them, nor to guide them". No other verse with this construction was affected.

### Third set of rulings, 2026-12-22

The owner said yes to all four. Staged with their notes; full list in `roots/backend/eval/translation_runs/owner-rulings-4.md`.

- ***Hady*** stays "offering". ***Qurbān*** is "an offering of nearness" (3:183, 5:27; 46:28 already had it).
- **The refrain of Surah 55** is "So which of the bounties of your Lord will you both deny?" in all 31 verses. 53:55, the only other question with the same word, now says "bounties" too. Many notes argued for "deny as a lie"; plain "deny" is what 106 other verses use for the same verb, 55:43 included, and the notes now explain the stronger sense.
- **81:2** is "And when the stars plunge down, scattering".
- ***Ithm*** is "sin" in every verse (5:63 "sinful speech"). 53:32 and 42:37 share one phrase, now "the grave acts of sin".

Correction: an earlier version of this page cited al-Nābigha for *ālāʾ* beside *niʿam*. That is how Lisān al-ʿArab quotes the line, but the poem in our own collection reads *al-laʾwāʾ*, "hardship". It is not evidence for "bounties". The Qur'an's own use at 7:69 and 7:74 is.

### Decided under the owner's delegation, 2026-12-22

The owner left wording decisions to Claude: true to the root sense, easy to read, several words where one is not enough, reasons in the translation notes, exegesis updated where it is affected, and nothing post-Qur'anic. 155 verses staged; full lists in `roots/backend/eval/translation_runs/claude-rulings-5.md` and `claude-rulings-6.md`.

| Word | Now | Why |
|---|---|---|
| *fāsiq, fisq, fasaqa* (54 verses) | "break away [from God's command]" | It had about a dozen wordings ("defiantly deviant", "deviator", "outside the bounds"). The root is a ripe date coming out of its skin, and 18:50 says what is left: Iblīs "broke away from the command of his Lord". |
| *khaṭīʾah, khāṭiʾ, khiṭʾ* (17) | "fault", "at fault" | "Error", proposed earlier, turned out to be the word for *ḍalāl* in 15 verses. The unintended kind stays "mistake" or "erred" (33:5). |
| *niʿmah* (49) | "favor" | "Blessing" is kept for *barakah*. In pre-Islamic poetry a *niʿmah* is a patron's favor that calls for gratitude. |
| *wakīl* (24) | "trustee" | 15 already had it. |
| *ṣadaqah* (13) | "gift(s) of charity", or "charity" | "Charities" reads as organizations. |
| *rabb al-ʿālamīn* (42) | "Lord of all realms" | The notes for "realms" give a reason (every order of beings; compare 26:23–24); the notes for "worlds" only call it conventional. |
| *fitnah* in 2:217 | "oppressive testing" | As in 2:191, 2:193 and 8:39, on the same subject. |
| *baʿatha* in 17:15, 17:94, 23:16, 58:18 | "raise (up)" | As in the other verses with the same phrases. "Send" is *arsala*. |
| *taqwā* without an object (5) | "wariness [of God]" | It was "conscientious wariness" here and "wariness" elsewhere. The last "mindful" and "conscious" for *ittaqā* went too (8:56, 23:87, 26:106, 26:161, 26:177, 49:13). |
| *muḥṣanāt* (5) | "protected women" | Three verses already had it; 5:5 had "guarded" and 24:23 "fortified". The root is a fortress. |
| 40:3, 56:80 | "Accepter of turning back"; "A sending down from…" | As in 9:104 and 69:43. |

Looked at and left alone: *tawbah* ("turning back") and *tanzīl* ("sending down") were already consistent; *maḍājiʿ* is "resting places" or "beds" by context.

### The whole translation, line by line (rulings 7 to 9, 2026-12-22)

Batch 1 had changed only flagged words, so the verses were consistent in places and stiff in others. All 114 surahs were then reworded line by line, with the translation notes open. 6,205 of 6,236 verses have a drafted version now. Nothing is live.

- **See it:** `docs/translation-before-after.html` shows the live and the drafted wording side by side, by surah or by word.
- **Words:** `docs/translation-word-list.md` lists every settled word with its reason (166 entries).
- **Phrases that recur** have one wording: "Who does greater wrong than one who fabricates a lie against God", "gardens beneath which rivers flow, remaining there", "wandering blindly beyond all bounds", "He will tell you what you used to do".
- **God's names** have one wording each: All-Knowing, All-Hearing, All-Seeing, All-Aware, Wise, Mighty, All-Forgiving, Ever-Merciful, Forbearing, Gentle, All-Embracing, Oft-Turning, Most High, Magnificent, "has no needs".
- **Speech marks:** every verse is balanced on its own, also inside a long speech, because a verse is often shown alone.
- **"The human being … he"** is "human beings … they" where the Arabic means people in general.
- **"Indeed", "verily", "then", "so"** are kept only where they do work in English.

**Checks.** The glossary gate has no failures (4 verses are listed exceptions). A local model compared every drafted verse with the Arabic for lost, added or changed meaning. On a test with 20 planted errors it caught 18 of the 19 it read, with 1 false alarm in 18 sound verses. Its flags were each read against the Arabic before anything was changed; see "Ruling 10" below.

### Ruling 10: fixes after the check against the Arabic (2026-12-22)

The local model flagged 205 of the 6,205 drafted verses. Each flag was read against the Arabic and, where there is one, our translation note. 105 flags needed no change: most misread which side of a trade is given up, or objected to a settled word such as "sound" or "cover over". 100 flagged verses were corrected, and 51 more were changed so that the same phrase reads the same everywhere.

What was wrong, by kind:

- **A slip in sense.** 27:11 made the wrongdoer who repents one of the envoys; it is now "But if anyone does wrong, and then replaces the evil with good, I am All-Forgiving". 72:26 said "what is unseen to Him"; it is now "what He keeps unseen".
- **"Only" had dropped out** (*innamā*): 4:17, 5:33, 6:159, 7:131, 48:10 and others.
- **Something added that the Arabic does not say:** "in great numbers" (25:25), "wherever they wish" (76:6), "ornaments of gold" (43:35), "gently" (79:2, now "with ease").
- **The draft had left what our own note argues for.** 35:10 "the sound deed lifts them up", 55:62 "apart from these two", 94:3 "that was breaking your back", 7:171 "wrenched the mountain up", 21:65 "their thinking turned upside down again", 27:25 "and so they do not prostrate".

Words settled with it:

| Word | Now | Why |
|---|---|---|
| *al-ʿālamīn* | "all realms" where the reach is open (21:107, 25:1, 81:27); "all communities" where one people is compared with others (2:47) | 26:24 explains the word as the heavens, the earth and all between them; "Lord of all realms" stays as it is |
| *mustaḍʿaf* | "kept weak" | 28:4: Pharaoh kept one group weak |
| *aḍalla aʿmālahum* | "makes their deeds go astray" (47:1, 47:4, 47:8) | keeps it apart from "worthless" in 47:9 |
| *masbūqīn* | "no one can get ahead of Us" (56:60, 70:41) | the root is a race |
| *lisān ṣidq* | "renown on tongues that speak the truth" (19:50, 26:84) | keeps both the tongue and the truth |
| *ẓahara ʿalā* | "gain the upper hand over" (9:8, 18:20) | the same phrase in both |
| *maḥrūm* | "deprived" (51:19, 56:67, 68:27, 70:25) | one word in all four |

The list of changes is `eval/translation_runs/plan-rulings-10.json`, and the wording before it is in `before-claude-rulings-10.json`.

### Ruling 12: what the translation notes argued for (2026-12-24)

While reviewing the notes, every place where a note argued better than the verse was put on a list (`eval/translation_runs/ruling12-candidates.md`). It was settled in one go: 392 verses, most of them small. The main ones:

| Where | Before | Now | Why |
|---|---|---|---|
| *kadhdhaba* of a person (39 verses, such as 26:105) | "denied the envoys" | "called the envoys liars" | Ibn Fāris: to ascribe lying to someone. "Deny" stays for signs, the Day and the truth |
| 3:11, 8:52, 8:54 | "They are like Pharaoh’s people" | "Theirs is the way of Pharaoh’s people" | *daʾb* is a steady way |
| 5:4 | "hunting animals you have trained" | adds "as one trains hunting dogs" | the word is made from "dog" |
| 5:107 | "a better right" | "those who were wronged by it" | the verse repeats its own verb |
| 7:195 | "hands to strike with" | "hands to seize with" | Ibn Fāris: taking by force |
| 17:12 | "darkened the sign of the night" | "wiped away the sign of the night" | the verb is wiping out |
| 20:102 | "dim and blue" | "blue" | "dim" came from commentary |
| 4:85 | "gives everything its due portion" | "has everything in His keeping" | Ibn Fāris quotes this verse: holding and preserving |
| *ṣabr*, 7:87 | "be patient" | "endure" | as in every other verse |
| *His Messenger* (19 verses) | "messenger" | "Messenger" | one spelling |

The list of changes is `verdicts/claude-rulings-12.json`, and the wording before it is in `before-claude-rulings-12.json`.

### The translation notes (finished 2026-12-24, staged)

4,000 notes have been brought into line with the new wording. 13,351 paragraphs were rewritten, corrected or cut. The rest stay word for word, with "Allah" changed to "God".

- The local model drafted them, and then they were reviewed in batches of 25 against the verse and the Arabic, in a loop.
- 575 paragraphs were dropped, most of them because they only said that nothing departs from the usual wording, repeated another paragraph, or talked about the tool’s own input.
- Two last searches looked for old wording that the drafting had missed: quotations of other verses, and paragraphs that still explained the previous wording of their own verse. Both are now clean.
- What came up most often: a claim about a root that no dictionary supports, a verse cited for something it does not say, "found nowhere else" where the word is found elsewhere, and explanations that came from commentary. Each was corrected against the site’s own dictionaries, or cut.
- 94:3 now explains "that" and "was breaking" (your question of 2026-12-23).

### Exegesis

`roots/backend/exegesis_revise.py` swaps exact phrases in the exegesis notes and stages the result in `exegesis_revisions`; everything it does not swap stays word for word. 2,625 of the 6,059 notes quote wording that has changed. 4,332 in all also use a rendering the translation has given up (believer, disbeliever, righteous, mindful, Hereafter, repentance, prayer for *ṣalāh*, and so on), so those follow. The run started on 2026-12-24 and finished on 2026-12-25: 4,339 notes are updated in staging, 2 stay as they were, and none are waiting.

How a note is updated (prompt x7, 2026-12-24):

- The local model swaps the flagged phrases, code checks that nothing else moved, and a second pass proofreads every swap in its sentence. On eight planted faults it caught all eight; on 11 untouched drafts it raised one flag, and that one was a fair point.
- Every draft was read, the plain ones included; 2,098 of the 4,339 were corrected after the draft.
- The exegesis has always quoted verses in its own, more literal English: about 7,600 quotations with a verse reference still match neither our old wording nor the new one. They serve the point the note is making, so they stay. Where they used a word the translation has given up (worlds, magic, worship, sins, breasts, disbelief …), a second pass over 681 notes brought them to the present wording.

### At release

- Root Sense passages that quote verses must follow the new wording: `Alw` (55:13), `fsq` (18:50, "departed"), `wkl` (3:173, "Disposer of affairs"; 9:51, "believers"), `xTA`, and any others a search for changed quotes turns up.
- Tooltips, alternative-translation notes, word anchors and embeddings.

### What the dictionaries and the poetry say about the disputed words

Sources: Ibn Fāris (*Maqāyīs*), the site's reviewed Root Sense passages, and the pre-Islamic poetry lexicon.

| Verse | Word | Evidence | Backs the note? |
|---|---|---|---|
| 14:20, 35:17 | *ʿazīz* | Ibn Fāris: one root, hardness and strength, overcoming | Yes: might, not "difficult" |
| 32:27 | *juruz* | Ibn Fāris: cutting; land whose growth is cut off | Yes: "stripped" |
| 8:30 | *th-b-t* | Root Sense: a strap pulled tight to hold something fast | Yes: "hold you fast" |
| 49:11, 104:1 | *l-m-z* | Ibn Fāris: fault-finding, one meaning only | Yes: "find fault" |
| 14:52 | *balāgh* | Ibn Fāris: reaching; Root Sense: delivery | Yes: "message delivered" |
| 47:18 | *ashrāṭ* | Ibn Fāris: a sign or mark | Yes: "markers" |
| 16:81 | *tuslimūn* | Ibn Fāris: *islām* is compliance, by the root's core sense; the root itself is soundness | The word alone suggests "submit"; the setting decided for "at peace" |
| 3:11, 5:98 | *ʿiqāb* | Ibn Fāris: requital, so called because it comes after the offense; poetry: paying back a wrongdoer | Partly: "requital" may fit better than "consequence" |
| 42:12 | *maqālīd* | Ibn Fāris: treasuries, things held fast; Root Sense: keys or storehouses | No: "controls" rests on the note alone |
| 56:36 | *abkār* | Ibn Fāris: the beginning of a thing, and also a woman never touched; Root Sense: "untouched" | Split |
| 2:196, 5:2 | *hady* | Ibn Fāris files it under sending a gift, not under guiding | No: “offering” |
| 48:26, 3:154 | *jāhiliyyah* | Ibn Fāris: the opposite of knowledge, and the opposite of steadiness; poetry: rash folly | No: nothing supports an "age" |

### Updating the translation notes (owner, 2026-12-22)

- When a verse's wording changes, its note is updated too. `translation_notes.py` rewrites only the paragraphs that quote wording no longer in the verse (about 1,590 paragraphs in 1,090 notes). The rest of each note stays word for word, with "Allah" changed to "God".
- The rewriter gets the note's own evidence plus Ibn Fāris, the Root Sense and the pre-Islamic poetry. It must flag any case where these go against the new wording.
- Drafts go to the staging table `translation_note_revisions`, and each is reviewed before release.

### What happens next

1. **Full reading** (done 2026-12-25, see the end of this file). Verses, translation notes, exegesis and expressions are all staged; nothing is live.
2. **Your look.** `translation-before-after.html` shows every changed verse, old and new. A tick box shows only the 523 verses corrected in the full reading.
3. **Release, only when you say so.**
   - Guard the Vocabulary Studio "revert-verse-translations" endpoint first. Otherwise it could wipe the new text.
   - Write the verses, the translation notes, the exegesis and the expressions, keeping the originals.
   - Update what quotes our wording: Root Sense passages, alternative-translation notes, note anchors, word tooltips and search embeddings.
   - Deploy the tooltips and sync to the live site.

### The full reading (2026-12-25)

- The owner found two faults within about ten verses: small letters at the start of verses, and "this" where the Arabic says "that". Both came from the revision itself. Earlier checks were searches for known kinds of mistake, so they missed them.
- All 6,236 verses were then read in order beside the Arabic. **523 were corrected.** In roughly 75 of them the meaning itself was off. The rest were words translated in two ways, small words left out or added, and clumsy English.
- Afterwards 110 random verses were read again: no wrong meaning, and three small slips, which were then checked across the whole Qur'an.
- The reader was the same model that did the revision (Claude Opus 5.6), so this is not an independent check.
