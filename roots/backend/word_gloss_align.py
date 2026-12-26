"""Which English word of our verse translation carries each Arabic word? (IBM model 1 on lemma -> English stem, all 6,236 verses)"""
import collections, math, re
import word_gloss_revise as w


def load(c):
    conv = {(a, b, p): x or "" for a, b, p, x in c.execute("select chapter,verse,word_pos,translation_en from word_glosses")}
    cur = dict(conv)
    for a, b, p, x in c.execute("select chapter,verse,word_pos,coalesce(nullif(preferred_translation,''),meaning_short) from ai_word_meanings order by config_id"):
        cur[a, b, p] = x or ""
    if c.execute("select 1 from sqlite_master where name='word_gloss_before'").fetchone():      # after an apply: start from the old glosses again
        cur = {(a, b, p): x or "" for a, b, p, x in c.execute("select chapter,verse,word_pos,translation_en from word_glosses_before")}
        for a, b, p, x in c.execute("select m.chapter,m.verse,m.word_pos,coalesce(nullif(b.preferred_translation,''),m.meaning_short) from ai_word_meanings m join word_gloss_before b using(chapter,verse,word_pos,config_id) order by m.config_id"):
            cur[a, b, p] = x or ""
    lem, form = {}, {}
    for a, b, p, ar, l, r in c.execute("select chapter,verse,word_pos,group_concat(form_arabic,''),max(lemma_buckwalter),max(root_buckwalter) from (select * from morphology order by chapter,verse,word_pos,segment) group by 1,2,3"):
        lem[a, b, p] = (l or "", r or ""); form[a, b, p] = (ar or "").replace("@", "")
    en = {(a, b): x.replace("*", "") for a, b, x in c.execute("select chapter,verse,coalesce(nullif(revised_text,''),translation_text) from ai_translations where config_id=10")}
    return conv, cur, lem, form, en


def words(t):
    out = []
    for m in re.finditer(r"[^\W\d_]+(?:[’'][^\W\d_]+)?", t):
        x = m[0].lower()
        if x not in w.STOP:
            s = w.stem(re.sub(r"[’']s$", "", x))
            if s:
                out.append((s, m[0]))
    return out


def train(lem, en, rounds=8):
    src = collections.defaultdict(list)
    for (a, b, p), (l, r) in lem.items():
        if r:
            src[a, b].append(l)
    E = {k: [s for s, _ in words(t)] for k, t in en.items()}
    t = {}
    for k, L in src.items():
        for l in L:
            for s in E[k]:
                t[l, s] = 1.0
    for _ in range(rounds):
        cnt, tot = collections.Counter(), collections.Counter()
        for k, L in src.items():
            for s in E[k]:
                z = sum(t[l, s] for l in L) + 1e-3
                for l in L:
                    x = t[l, s] / z; cnt[l, s] += x; tot[l] += x
        t = {k: x / (tot[k[0]] + .5) for k, x in cnt.items()}
    return t


def carried(t, l, text):
    """(stem, English word, strength) that most likely carries lemma l in this verse"""
    best = max(((t.get((l, s), 0), s, x) for s, x in words(text)), default=(0, "", ""))
    return best[1], best[2], best[0]
