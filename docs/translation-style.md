# Translation house rules

These rules govern the main English translation (`ai_translations`, config 10) and everything
that echoes it (word tooltips, Translation Notes). Every revision prompt quotes this file.
The per-word decisions live in `roots/backend/translation_glossary.json`.

## Owner rulings (2026-12-20)

1. **Qur'an-only.** Meaning comes from the Qur'an's own usage and contemporaneous (pre-Islamic)
   attestation. No influence from hadith, tafsir or any other post-Qur'anic literature.
2. **ʾāmana rests on trust.** ʾāmana / muʾmin / īmān are rendered with *trust*, never with
   "believe", "believer" or "faith".
3. **kafara is covering over.** kafara / kāfir / kufr are rendered as *cover over [the truth]*,
   never "disbelieve" or "unbeliever".
4. **God, not Allah.**
5. **Hard cases stay in Arabic.** Where an English word can't be chosen with confidence, keep
   the word in italic transliteration (like *ṣalāh*), and the site shows a tooltip.

## Readability (approved with the plan)

- **Plain English in the verse; the root image goes to the tooltip and the Translation Note.**
  - *fāṭir* is "Originator" in the verse. "Split open into being" goes in the note.
  - Never invent hyphenated coinages ("split‑originated", "judgment‑way").
- **Readability never means switching to the traditional rendering.**
  - The glossary fixes the meaning. A readability edit only changes the English form.
  - Example: *fiṭrah* must not become "innate nature", which is a hadith-shaped reading.
- **The Translation Note is the reasoned case for the current wording.**
  - A rendering the note argues against ("rather than difficult") is not allowed, even if it is the usual gloss.
  - Only an owner ruling or an approved glossary word overrides a note, and the note is then rewritten to match.
- **Context decides between senses.** The root, Ibn Fāris and the pre-Islamic poetry give the range of a word. The surrounding verses decide which sense to pick (owner, 2026-12-22).
- **Brackets** only for words English grammar needs. The fixed phrase "[the truth]" after
  "cover over" is the one standing exception.
- **Register:** modern and dignified. No "thou", no slang.
- **Names:** the established English forms (Abraham, Moses, Pharaoh, Mary…).
- **Change as little as possible.**
  - A verse that reads well stays as it is.
  - Fix only the flagged words and any phrase that is not natural English.
  - Leave every other meaning choice alone.

## Every Arabic word is accounted for (owner, 2026-12-24)
- Small words count. *wa-*, *fa-*, *thumma*, *bal*, *lākin* keep their "and", "so", "but", "then", at the opening of a verse and inside it.
- *inna* is there for a reason, so it is shown in English (owner, 2026-12-24). It may be left unmarked only where another word already carries it, and the reason must be one of those below.
  - It opens or closes a statement: "Surely God is …", "Surely those who …". With *la-*: "truly" or "surely".
  - It gives the reason for a command, a prohibition or a ruling: ", for God is …".
  - *fa-inna* answers a condition: "if …, then surely God is …".
  - Someone speaks about himself: "I do fear …", "I do seek refuge …", "We were indeed wrongdoers".
  - A stressed pronoun follows (*innahu huwa*, *innaka anta*, *innā naḥnu*): "It is He who …", with nothing added.
  - A long topic is taken up again: "As for those who …, We surely …".
  - Two or three *inna* in one short sentence may share one marker (2:69, 2:74, 16:110).
- *la-qad*: "certainly", "surely", "did", "have … already". *la-…-nna*: "will surely". *lan*, and *-nna* with a prohibition: "never". *innamā*: "only", on the word it restricts.
- *law … la-*: "would", not "could". *in*: "if"; *law*: "if … had / were". *idh* opening a scene: "[Remember] when". *ḥattā idhā*: "until, when".
- **Every verse opens with a capital letter**, also when it carries on the sentence of the verse before (owner, 2026-12-25). The site shows verses one at a time. A verse that opens with a relative clause names who is meant: "Those who trust in the unseen …", "The One who created you …".
- **Near and far pointing words are kept apart** (owner, 2026-12-25). *hādhā, hādhihi, hāʾulāʾi* = "this, these". *dhālika, tilka, ulāʾika* = "that, those", also of the Book and its signs (2:2 "That is the Book"; 12:1 "Those are the signs of the clear Book"). The idea that *dhālika* "means *hādhā*" comes from later commentary. *kadhālika* = "That is how …", "In that way …". *dhālika bi-anna* = "That is because …".
- *ulāʾika hum* + noun = "those are the …"; + verb sense = "those are the ones who …". "It is they who" is for the pronoun *hum* alone. Where *ulāʾika* only picks up a long subject ("those who deny Our signs are the companions of the Fire"), the subject's own "those" carries it.
- *qawm* without the article: "a people". Partitive *min*: "some of".
- Nothing is added outside [brackets]: no "all", "every", "good", "can", "other" that the Arabic does not have.
- Verses with the same Arabic have the same English (`translation_parallels.py`).
- Before a change to many verses: count what it removes, by type, and tell the owner.
- A name that stands for an Arabic pronoun goes in [brackets]: "So he showed [Pharaoh] the greatest sign".
- *alā* = "Truly,". *balā* against a claim = "On the contrary!". *a-wa-lam* keeps its "and".
- **The final check is a full reading**: every verse beside its Arabic, in order. Is it accurate, root-based and readable? A doubtful word is then checked in every verse that has it. A search finds only the kinds of mistake one already thought of (owner, 2026-12-25). The settled word choices are listed in `roots/backend/eval/translation_runs/AUDIT-STATE.md`.
