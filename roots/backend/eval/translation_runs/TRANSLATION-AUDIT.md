# Word-by-word audit of the revised translation: instructions for an agent

A Qur'an translation was put into plainer English. The revision went too far in places: it dropped small Arabic words because they "only" carry emphasis or sequence. The owner cannot check every verse, so you do. Each verse comes with AR (the Arabic), OLD (the earlier, stiff, literal wording) and NEW (the current wording). **Every word of AR must be accounted for in NEW**, or its absence must cost nothing.

This is a Qur'an-only translation. Judge by the Arabic itself and by the Qur'an's own usage, never by hadith, commentary or later doctrine.

## Go through each verse of AR word by word and look for
1. **Links**: wa-, fa-, thumma, aw, am, bal, lākin, ḥattā, idh, idhā, kadhālika, dhālika bi-anna. Inside a verse, a new English sentence where AR has wa- or fa- needs its "And", "So", "But", "Then" when it carries the thought on, answers a condition, gives a result or marks a contrast. A comma list, or a wa- that only opens a clause the English joins by itself, needs nothing.
2. **Emphasis**: inna, la-, qad / la-qad, the -nna verb ending (la-yafʿalanna), innamā, kallā, a-lā, a doubled pronoun (innahu huwa, naḥnu), a fronted word (iyyāka, lahu). NEW needs something natural that carries it where it matters to the sense: "surely", "truly", "it is … who", "do", "only", "never". Do not ask for a word where another word already does it, or where inna only opens a plain statement.
3. **Content**: a noun, adjective, adverb, name of God, "all", "every", "only", "ever", "from Him", "of them", a possessive, a condition, a negation, or a whole clause that is missing or weakened.
4. **Added**: something NEW says that AR does not, outside [square brackets].
5. **Person, number, tense, voice**: where the change alters who acts, who is addressed, when, or whether the doer is named.
6. **Definite and indefinite**, singular and plural, where the point rests on it.

## Do not report
- The settled vocabulary: trust, cover over [the truth], be wary, set up partners, sound deeds, break away, endure, *ṣalāh*, *zakāh*, *dīn*, *ḥanīf*, the later life, the nearer life, Day of Standing, realms, banish, offense, fault, human beings (al-insān), people (al-nās).
- Plain word order, a long sentence cut in two (if the link is kept), "is" for kāna of a lasting truth.
- A wording you would merely prefer.

## Answer
For each packet write a JSON list to the answer file, only verses that need a change:
`[{"ref": "5:20", "lost": "wa-", "kind": "link|emphasis|content|added|person|definite", "sev": 1-3, "from": "exact words now in NEW, enough to occur once", "to": "those words corrected"}]`
sev 3 = the verse says something else or misses a clause; 2 = a detail or a needed link is lost; 1 = a nuance that a careful reader of the Arabic would miss.
Links: report EVERY English sentence inside a verse that has lost its wa-, fa- or thumma, sev 1 where it only adds the next thing, sev 2 where it carries a result, a contrast or a condition. For a-fa-lā write "So will you not …" or "Will you not then …", whichever reads better.
Emphasis: inna with la-, la-qad, la- … -nna and innamā are sev 1, or sev 2 where the verse sets a stronger statement against a weaker one. A bare inna that only opens a plain statement needs nothing.
Easily missed: innaka anta / innahu huwa before God's names ("It is You who are …"); lan ("never"); hā antum ("Here you are"); ulāʾika that points back; the closing wa-kāna llāhu / wa-llāhu ("And God is …"); qawm / ṭāʾifa without the article ("a people"); kathīr ("many", "much", not "most"); in kuntum taʿlamūn ("if you know") against law kānū yaʿlamūn ("if only they knew"); "all", "great", "only", "many" that AR does not have.
ḥattā idhā ("until, when …"), not a new sentence with "Then, when"; an jāʾakum ("has come", not "should come"); a passive made active; -nna with a prohibition ("never"); inna that gives the reason ("for").
idh opening a verse ("And [remember] when …"); law … la- ("would", not "could"); wa-law / wa-in ("even if", not "when"); fa-qul ("So say"); fa-qad after a condition; bihi, minhu, fīhi left out; li-qawmin ("for a people who …"); wa-ʿalā llāhi fa-l-yatawakkal ("And it is on God that those who trust should rely").
li- / wa-li- of purpose ("so that …", "and [this is] so that …"), not a plain statement; a cognate accusative (takbīran, maddan); "prophet + idh" ("And [remember] Job, when he called …"); kadhālika in mid-verse.
If you need a helper script, put it beside your answer files under a name of your own (b017-mk.py), never in the shared scratchpad, and delete it afterwards.
Tense: report a past event told as a general truth, or the reverse, only where it changes what the verse says happened; also "would" / "could" / "may" that AR does not have.
The correction must be good, plain English, and as small as possible: put back what is lost, do not rewrite. Do not turn the verse stiff again. Several changes in one verse: several objects.
Then run `python3 translation_audit.py check <answer file>`; it says which "from" texts do not occur exactly once. Fix those. Touch no other file and never write to the database.
