#!/usr/bin/env python3
"""Reviewed wording rules for the glosses that disagree with the verse (see word_gloss_align.py for how they are found).

word_gloss_rules.txt, one line per dictionary form (Buckwalter lemma):
  lemma | old > new ; old* > new* ; old > new1 / new2 ; old >> new ; keep x ; keep all
`>>` = taken even if the verse words it differently (decided by reading).
`*` after a verb carries its ending over (believed -> trusted). With several choices the first one whose words stand in the
verse is taken; if none does, the word stays open. `keep` = a literal gloss that is fine beside a freer sentence.
`1:2:3 | new gloss` settles a single word.
  python3 word_gloss_rules.py list FROM TO [--n 9]    open words by lemma
  python3 word_gloss_rules.py words LEMMA ...          open words of a lemma, one by one
  python3 word_gloss_rules.py stage [--sample N]       run the rules, write word_gloss_revisions
"""
import collections, os, re, sys
import word_gloss_revise as w, word_gloss_align as al

HERE = os.path.dirname(os.path.abspath(__file__))
AUTO = os.path.join(HERE, "word_gloss_auto.txt")      # dictionary forms whose automatic swaps have been read and accepted
SUG = {}
RULES = os.path.join(HERE, "word_gloss_rules.txt")
PP = dict(give=("gave", "given"), take=("took", "taken"), make=("made", "made"), send=("sent", "sent"), come=("came", "come"), go=("went", "gone"),
          see=("saw", "seen"), know=("knew", "known"), bring=("brought", "brought"), tell=("told", "told"), hear=("heard", "heard"), find=("found", "found"),
          keep=("kept", "kept"), leave=("left", "left"), spend=("spent", "spent"), lose=("lost", "lost"), stand=("stood", "stood"), choose=("chose", "chosen"),
          fall=("fell", "fallen"), hold=("held", "held"), lead=("led", "led"), speak=("spoke", "spoken"), strike=("struck", "struck"), teach=("taught", "taught"),
          think=("thought", "thought"), write=("wrote", "written"), eat=("ate", "eaten"), drink=("drank", "drunk"), seek=("sought", "sought"), bear=("bore", "borne"),
          hide=("hid", "hidden"), swear=("swore", "sworn"), forgive=("forgave", "forgiven"), do=("did", "done"), be=("was", "been"), say=("said", "said"),
          put=("put", "put"), set=("set", "set"), let=("let", "let"), get=("got", "got"), turn=("turned", "turned"), fight=("fought", "fought"), draw=("drew", "drawn"),
          drive=("drove", "driven"), rise=("rose", "risen"), throw=("threw", "thrown"), cast=("cast", "cast"), pay=("paid", "paid"), lay=("laid", "laid"), deal=("dealt", "dealt"),
          read=("read", "read"), feel=("felt", "felt"), grow=("grew", "grown"), build=("built", "built"), break_=("broke", "broken"), forget=("forgot", "forgotten"),
          mislead=("misled", "misled"), understand=("understood", "understood"), withhold=("withheld", "withheld"), split=("split", "split"), cut=("cut", "cut"), burn=("burned", "burned"),
          overtake=("overtook", "overtaken"), begin=("began", "begun"), run=("ran", "run"), wear=("wore", "worn"), weep=("wept", "wept"), sell=("sold", "sold"), buy=("bought", "bought"),
          meet=("met", "met"), sit=("sat", "sat"), spread=("spread", "spread"), shake=("shook", "shaken"), show=("showed", "shown"), slay=("slew", "slain"), wake=("woke", "woken"),
          repay=("repaid", "repaid"), forbid=("forbade", "forbidden"), hurt=("hurt", "hurt"), overcome=("overcame", "overcome"), stray=("strayed", "strayed"), uphold=("upheld", "upheld"), belie=("belied", "belied"), lie=("lied", "lied"), bequeath=("bequeathed", "bequeathed"), have=("had", "had"))
PP["break"] = PP.pop("break_")
w.IRR.update({f: v for v, x in PP.items() for f in x if f not in w.IRR and f not in ("found", "left", "felt", "lay", "saw", "wound", "born")})
S3 = {"do": "does", "go": "goes", "be": "is", "have": "has"}


def forms(v):
    y = re.search(r"[^aeiou]y$", v)
    past, pp = PP.get(v) or ((v[:-1] + "ied",) * 2 if y else (v + "d",) * 2 if v.endswith("e") else (v + "ed",) * 2)
    s = S3.get(v) or (v[:-1] + "ies" if y else v + "es" if re.search(r"(s|sh|ch|x|z)$", v) else v + "s")
    ing = v[:-2] + "ying" if v.endswith("ie") else v[:-1] + "ing" if v.endswith("e") and not v.endswith("ee") and v != "be" else \
        v + v[-1] + "ing" if v in ("put", "set", "let", "get", "cut", "run", "sit", "split", "begin", "forget") else v + "ing"
    if v in ("commit", "submit", "admit", "permit", "stop", "ban", "plan", "slip", "grip", "wrap", "drop", "strip"):
        past = pp = v + v[-1] + "ed"; ing = v + v[-1] + "ing"
    return dict(b=v, s=s, p=past, n=pp, g=ing)


def compile_rule(old, news):
    m = re.search(r"([a-z]+)\*", old)
    if not m:
        pat = re.compile(r"(?<![\w’'])" + old + r"(?![\w’'])", re.I)
        return lambda t: [pat.sub(lambda x: x.expand(n) if "\\g" in n else n, t, count=1) for n in news] if pat.search(t) else None
    F = forms(m[1]); alt = {}
    for k in "bspng":
        alt.setdefault(F[k], k)
    pat = re.compile(r"(?<![\w’'])" + old[:m.start()] + "(?P<v_>" + "|".join(sorted(alt, key=len, reverse=True)) + ")" + old[m.end():] + r"(?![\w’'])", re.I)

    def go(t):
        x = pat.search(t)
        if not x:
            return None
        k = alt[x["v_"].lower()]
        if k in "pn":
            k = "n" if re.search(r"\b(have|has|had|having|been|be|was|were|is|are|being|get|got)\b[\w ]*$", t[:x.start()], re.I) else "p"
        return [t[:x.start()] + re.sub(r"([a-z]+)\*", lambda z: forms(z[1])[k], x.expand(n) if "\\g" in n else n) + t[x.end():] for n in news]
    return go


AUX = r"\b(have|has|had|having|been|be|was|were|is|are|being|get|got)\b"
PASTS = {x[0]: "p" for x in PP.values()} | {x[1]: "n" for x in PP.values()}
OBJ = r"\b(him|them|it|us|you|me|her|himself|themselves|yourselves|yourself|myself|ourselves|itself)\b"


def plural(n):
    a, _, b = n.partition(",")
    if b:
        return b
    h, _, t = a.partition(" of ")
    h = h[:-1] + "ies" if re.search(r"[^aeiou]y$", h) else h + "es" if re.search(r"(s|sh|ch|x|z)$", h) else h + "s"
    return h + (" of " + t if t else "")


def swap(kind, t, new):
    """Put the key word `new` in place of the content words of gloss t. kind: v verb, n noun, a as it is, r whole phrase without the article"""
    t = re.sub(r"\s+", " ", re.sub(r"\s*[\[(][^\])]*[\])]", "", t)).strip() or t
    W = [m for m in re.finditer(r"[^\W\d_]+(?:[-‑’'][^\W\d_]+)*", t) if m[0].lower() not in w.STOP and not re.fullmatch(OBJ, m[0], re.I) or m[0].lower() in ("do", "does", "did", "done", "make", "made") and False]
    if not W:
        return None
    while len(W) > 1 and W[0][0].lower() in ("any", "every", "each", "some", "all", "such", "own", "more", "most"):
        W = W[1:]
    a, b = W[0].start(), W[-1].end(); mid = t[a:b]; head = W[0][0].lower(); last = W[-1][0].lower()
    tail = re.match(r"\s+(up|out|over|away|back|off|down|forth|aside)\b", t[b:])
    if kind != "v" and tail:
        b += tail.end()
    if kind == "v":
        if re.match(r"(the|a|an|his|their|your|my|our|her|its)\b", t, re.I):
            return None
        if tail:
            b += tail.end()
        aux = re.search(AUX + r"[\w ]*$", t[:a], re.I)
        k = "g" if head.endswith("ing") and len(head) > 4 else "p" if head in PASTS or re.search(r"[^e]ed$|eed$", head) and head not in ("need", "feed", "heed", "speed") else \
            "s" if re.search(r"[^s]s$", head) and not aux else "b"
        if k == "p" and aux:
            k = "n"
        if aux and k in "bs":
            return None
        F = forms(new.split()[0].rstrip("*")); x = " ".join([F[k]] + new.split()[1:])
        o = re.search(OBJ, mid)
        if o:
            x += " " + o[0]
        return t[:a] + x + t[b:]
    if kind == "n":
        x = plural(new) if re.search(r"[^su]s$|ies$|men$|people$", last) and last not in ("always",) else new.split(",")[0]
        return t[:a] + x + t[b:]
    if kind == "r":
        o = re.match(r"\s+(ones?|people|men|folk)\b", t[b:])
        b += o.end() if o else 0
        q = re.match(r"those who (\w+)(.*)$", new)
        if q and re.match(r"(?:(?:and|for|to|of|with|by|is|surely|like|as|every|any|no)\b ?)*(?:a|an|one|the one|every|any) ", t, re.I):
            new = "one who " + {"are": "is", "have": "has"}.get(q[1], forms(q[1])["s"]) + q[2]
        m = KEEP_FRONT.match(t[:a]); rest = t[m.end():a]
        o = re.match(r"o\b ?", t, re.I)
        if o:
            return "O " + new
        if re.match(r"(those|one|the|a) ", new) or re.fullmatch(r"(the|a|an|those who|those who are|the ones?|ones?|who|who are|\s)*", rest.strip(), re.I):
            return m[0] + new + t[b:]
        return t[:a] + new + t[b:]
    return t[:a] + new + t[b:]


def rules():
    R, one = {}, {}
    for ln in open(RULES, encoding="utf-8"):
        ln = ln.strip()
        if not ln or ln.startswith("//"):
            continue
        l, body = (x.strip() for x in ln.split(" | ", 1))
        if re.fullmatch(r"\d+:\d+:\d+", l):
            one[tuple(map(int, l.split(":")))] = body; continue
        L = R.setdefault(l, [])
        for part in body.split(" ; "):
            part = part.strip()
            if part.startswith("keep "):
                L.append(("keep", None if part[5:] == "all" else re.compile(r"\b(?:" + part[5:] + r")\b", re.I)))
            elif re.match(r"[vnar] ", part) and " > " not in part:
                L.append(("sub", lambda t, k=part[0], N=[x.strip() for x in part[2:].split(" / ")]: [y for y in (swap(k, t, n) for n in N) if y] or None))
            elif part:
                force = " >> " in part          # wording decided by reading: need not stand in the verse
                o, n = part.replace(" >> ", " > ").split(" > "); m = re.search(r"\{([a-z, ]+)\}\*", o)
                for v in (m[1].split(",") if m else [None]):          # {deny,reject}* = one rule per verb
                    L.append(("force" if force else "sub", compile_rule((o.replace(m[0], v.strip() + "*") if m else o).strip(), [x.strip() for x in n.split(" / ")])))
    return R, one


BASE = {}


def base(word):
    """dictionary form of an English verb as it stands in the verse"""
    if not BASE:
        for v in PP:
            for f in forms(v).values():
                BASE.setdefault(f, v)
    x = word.lower()
    if x in BASE:
        return BASE[x]
    for suf, adds in (("ing", ("", "e")), ("ied", ("y",)), ("ed", ("", "e")), ("ies", ("y",)), ("es", ("", "e")), ("s", ("",))):
        if x.endswith(suf) and len(x) - len(suf) >= 3:
            y = x[:-len(suf)]
            if len(y) > 3 and y[-1] == y[-2] and y[-1] not in "sl":
                return y[:-1]
            c = [y + a for a in adds]
            return next((z for z in c if z in VOC), c[-1] if re.search(r"([^aeiou][aeiou][^aeiouwxy]|[cgsvz]|[aeiou]r|at|ut)$", y) and len(c) > 1 and y[-1] in "cgsvztr" else c[0])
    return x


VOC = set()


def auto(g, pos, x):
    """gloss with the verse's own word x in place of the old key word"""
    if pos == "V":
        return swap("v", g, base(x))
    x = re.sub(r"[’']s$", "", x)
    return swap("a", g, x if x[0].isupper() and x.lower() in ("satan", "god", "lord", "qur’an", "mighty", "wise") else x.lower())


def fits(new, vs):
    st = w.stems(new)
    return not st or bool(st & vs) or any(len(os.path.commonprefix([a, b])) >= max(4, .7 * min(len(a), len(b))) for a in st for b in vs)


BROKEN = re.compile(r"\b(the|a|an|my|his|her|its|your|our|their) (the|a|an|those|one who|is|are|was|be|to|of|from|with|remember|serve|he|they|you|we)\b|\b(\w+)[ -]\3\b"
                    r"|\b(in|at|with|by) (breaks?|the ones who have)\b|\bones? who (have|has|are|is) (those|one)\b|\b(up|down|over) (up|down|over)\b|\bin (those|one) who\b|\bastray away\b|\bones to\b|[?\\<>*]|^\W*$", re.I)
KEEP_FRONT = re.compile(r"^((?:(?:and|so|then|but|or|surely|truly|for|to|from|of|with|by|in|on|upon|among|against|about|like|as|is|are|be|were|was|not|do|over)\b ?)*)", re.I)


# small repairs that came out of reading every distinct change (2026-12-26)
CLEAN = [(re.compile(a, re.I), b) for a, b in [
    (r"\s*\((?:past(?: tense)?|generic|dual|plural|state change|vocative|liabilities|and protective|of deeds|anything)\)", ""), (r"\b(\w+)/\1\b", r"\1"), (r"\btrust\[d\]", "trusted"),
    (r"\btrusted/believed\b", "trusted"), (r"\b(have|has|had|be|been|being|is|are|was|were|have we|had he) gave\b", r"\1 given"), (r"\b(we|he|they) (have|has|had) gave\b", r"\1 \2 given"),
    (r"^a news\b", "news"), (r"\ba some\b", "some"), (r"\ba plants\b", "as plants"), (r"^a possession$", "possession"), (r"dīn[‑/-]\w+", "dīn"), (r"\b(give|gives|gave) good news (you|her|him|them|us)\b", r"\1 \2 good news"),
    (r"\bkept secret (it|them)\b", r"kept \1 secret"), (r"\b(threw|throw) away (it|them|him)\b", r"\1 \2 away"), (r"\bbe came to nothing\b", "come to nothing"), (r"\bmade to serve (them|it|you)\b", r"made \1 serve"),
    (r"\b(rel(?:y|ies|ied)) (?:my|your|him|them)sel(?:f|ves)\b", r"\1"), (r"\bwhat is falsehood\b", "falsehood"), (r"\btrialing\b", "trial"), (r"\byou showing\b", "you show"), (r"\bshowing it out\b", "show it"),
    (r"\bstandard that tells\b", "Standard"), (r"\bthe standard\b", "the Standard"), (r"\bgo in (them|it)\b", r"go into \1"), (r"\b(for|to) lie$", r"\1 lies"), (r"\bwith their others like\b", "with others like them"),
    (r"\byour others like\b", "others like you"), (r"\bcorrect(?:ive|ional) punishment", "punishment"), (r"^clear, manifest$", "clear"), (r"^gave, bestowed$", "gave"), (r"^bestows, gives$", "gives"), (r"\boffense-sin\b", "offense"),
    (r"\b(?:the ones who |those who |who )do wrongdoers\b", "wrongdoers"), (r"\bthe truth (?:of (?:the |\[)?truth\]?|\[it\] over|it|\[up\])$", "the truth"), (r"\bcovering over$", "covering over the truth"), (r"\bcall(ed)? them a liar\b", r"call\1 them liars"),
    (r"^(so )?(do|does|did) think$", r"\1\2 they think"), (r"\bwary of protection\b", "wary"), (r"^will you are wary\b", "will you be wary"), (r"^then are wary$", "then be wary of"), (r"\bto secure trust\b", "to trust"),
    (r"\bbe set up partners\b", "partners be set up"), (r"^is set up partners$", "partners are set up"), (r"\((the)\) way", r"\1 way"), (r"^the ally / protecting ally$", "the ally"), (r"\bforgives/frees\b", "forgives"), (r"\bcause hurt\b", "hurt"), (r"\bcause me hurt\b", "hurt me"),
    (r"^with a going astray$", "astray"), (r"\s{2,}", " ")]]


def run(c):
    conv, cur, lem, form, en = al.load(c); t = al.train(lem, en); R, one = rules()
    vs = {k: w.stems(x) for k, x in en.items()}
    VOC.update(x.lower() for t_ in en.values() for x in re.findall(r"[^\W\d_]+", t_))
    ok_auto = set(open(AUTO, encoding="utf-8").read().split()) if os.path.exists(AUTO) else set()
    pos = {(a, b, p): x for a, b, p, x in c.execute("SELECT chapter,verse,word_pos,CASE WHEN tag='V' THEN 'V' ELSE 'N' END FROM morphology WHERE root_buckwalter<>'' ")}
    new, keep, open_ = {}, set(), []
    for k, (l, r) in lem.items():
        g = cur.get(k, ""); ref = f"{k[0]}:{k[1]}"
        if not g and k not in one:
            continue
        if k in one:
            (keep.add(k) if one[k] == g else new.__setitem__(k, one[k])); continue
        g2 = re.sub(r"\bAllah\b", "God", g, flags=re.I)
        st = w.stems(g2); s, x, p = al.carried(t, l, en[k[:2]]) if r else ("", "", 0)
        bad = any(e.get("forbidden") and w.rx(e["forbidden"]).search(g2) for e in w.entries_for({l}, ref)) if l else False
        off = bad or (r and st and p > .02 and s not in st and not st & vs[k[:2]])
        done = not off
        if off:
            for kind, f in R.get(l, []):
                if kind == "keep":
                    if (f is None or f.search(g2)) and not bad:
                        keep.add(k); done = True; break
                else:
                    c_ = f(g2)
                    if c_:
                        ok = [n for n in c_ if (kind == "force" or fits(n, vs[k[:2]])) and not BROKEN.search(n)]
                        if ok:
                            g2 = re.sub(r"\ba (?=[aeiou])", "an ", re.sub(r"\ban (?=[^aeiou])", "a ", ok[0])); done = True; break
            sug = None if done or p < .12 else auto(g2, pos.get(k), x)
            if sug and l in ok_auto:
                g2 = sug; done = True
        if g2 != g:
            for a_, b_ in CLEAN:
                g2 = a_.sub(b_, g2)
            g2 = g2.strip()
        if g2 != g:                     # a capital only where the verse has one (Protector / protector)
            for x_ in set(re.findall(r"\b[A-Z][a-z]{3,}", g2)) - set(re.findall(r"[A-Z][a-z]+", g)):
                if not re.search(r"\b" + x_, en[k[:2]]) and re.search(r"\b" + x_.lower(), en[k[:2]]):
                    g2 = g2.replace(x_, x_.lower())
            new[k] = g2
        if not done:
            open_.append((k, l, g, x, bad)); SUG[k] = (sug, p)
    return new, keep, open_, cur, lem, form, en


def main():
    c = w.db(); a = sys.argv[1:]
    new, keep, open_, cur, lem, form, en = run(c); R0 = rules()[0]
    print(f"changed {len(new)}, kept on purpose {len(keep)}, open {len(open_)} in {len({o[1] for o in open_})} lemmas")
    lar = dict(c.execute("select lemma_buckwalter,max(lemma_arabic) from morphology where root_buckwalter<>'' group by 1"))
    if a[0] == "list":
        L = collections.defaultdict(lambda: (collections.Counter(), collections.Counter(), []))
        for k, l, g, x, bad in open_:
            L[l][0][g.lower()] += 1; L[l][1][x.lower()] += 1; L[l][2].append(k)
        n = int(a[a.index("--n") + 1]) if "--n" in a else 9
        for l, v in sorted(L.items(), key=lambda z: (-len(z[1][2]), z[0]))[int(a[1]):int(a[2])]:
            r = v[2][0]
            print(f"{l} {lar.get(l, '')} {len(v[2])} V: {', '.join(f'{x} {m}' if m > 1 else x for x, m in v[1].most_common(4))} | {', '.join(f'{x} {m}' if m > 1 else x for x, m in v[0].most_common(n))} [{r[0]}:{r[1]}:{r[2]}]")
    elif a[0] == "auto":            # auto FROM TO : what the automatic swap would do, by lemma; --take FILE writes the lemmas shown
        L = collections.defaultdict(lambda: collections.defaultdict(list))
        for k, l, g, x, bad in open_:
            L[l][g.lower(), (SUG[k][0] or "?").lower(), "" if SUG[k][0] else x.lower()].append(k)
        Z = sorted(L.items(), key=lambda z: (-sum(map(len, z[1].values())), z[0]))[int(a[1]):int(a[2])]
        for l, v in Z:
            print(f"{l} {lar.get(l, '')} " + "; ".join(f"{o} > {n}{'(' + y + ')' if y else ''}{' x' + str(len(ks)) if len(ks) > 1 else ''}" for (o, n, y), ks in sorted(v.items(), key=lambda q: -len(q[1]))[:7]) + f" [{ks[0][0]}:{ks[0][1]}]" if (ks := next(iter(v.values()))) else "")
        open(os.path.join(HERE, "eval", "release_20261226", "auto_shown.txt"), "w").write("\n".join(l for l, _ in Z))
    elif a[0] == "accept":          # accept [LEMMA to leave out ...]
        L = [x for x in open(os.path.join(HERE, "eval", "release_20261226", "auto_shown.txt")).read().split() if x not in a[1:]]
        open(AUTO, "a", encoding="utf-8").write("\n".join(L) + "\n"); print("accepted", len(L))
    elif a[0] == "words":
        for k, l, g, x, bad in open_:
            if l in a[1:] or (a[1] == "ruled" and l in R0):
                t = en[k[:2]]; i = t.find(x); print(f"{k[0]}:{k[1]}:{k[2]} {form[k]} | {g} | …{t[max(0, i - 45):i + 45]}…")
    elif a[0] == "stage":
        import word_gloss_attach as att          # then the small attached words (and, so, to, we, them ...)
        for k, (g, _) in att.run(c, {**cur, **new}, al.load(c)[0], lem, en, rules()[1]).items():
            if g != cur.get(k, ""):
                new[k] = g; keep.discard(k)
            else:
                new.pop(k, None)
        print("with attached words:", len(new))
        c.execute("DELETE FROM word_gloss_revisions WHERE model='rules'")
        c.executemany("INSERT OR REPLACE INTO word_gloss_revisions(chapter,verse,word_pos,lemma,old_gloss,new_gloss,status,final_gloss,model,reviewed_at) VALUES(?,?,?,?,?,?,?,?,?,datetime('now'))",
                      [(*k, lem.get(k, ("",))[0], cur.get(k, ""), g, "approved", g, "rules") for k, g in new.items()] + [(*k, lem[k][0], cur[k], cur[k], "kept", cur[k], "rules") for k in keep])
        c.commit()
    if "--sample" in a:
        import random
        random.seed(int(a[a.index("--sample") + 2]) if len(a) > a.index("--sample") + 2 else 1)
        K = [k for k in new if lem[k][0] not in ("{ll~ah", "'aAmana", "mu&omin", "qawom", "ka`firuwn", "kafara", "{t~aqaY`", "mut~aqiyn", "A^xir", "d~unoyaA", "m~ubiyn", "diyn")]
        for k in sorted(random.sample(K, min(len(K), int(a[a.index("--sample") + 1])))):
            print(f"{k[0]}:{k[1]}:{k[2]} {form[k]} | {cur[k]} -> {new[k]}")


if __name__ == "__main__":
    main()
