"""Word glosses: put back the small pieces attached to an Arabic word (and, so, to, we, them, their, O ...) where an earlier pass had dropped them.

The literal gloss by position (word_glosses.translation_en) says which piece stands there; the wording of the word itself stays ours.
`list` prints every distinct change; exceptions go to word_gloss_attach.txt: `composed gloss => better gloss` (or `=> =` to leave the old gloss alone).
"""
import collections, os, re, sys
import word_gloss_revise as w
HERE = os.path.dirname(os.path.abspath(__file__)); FIX = os.path.join(HERE, "word_gloss_attach.txt")
SUBJ = {"1S": "I", "1P": "we", "2": "you", "3P": "they"}
FORMS = {"1S": "i me my mine myself", "1P": "we us our ours ourselves", "2": "you your yours yourself yourselves", "3M": "he him his it its himself itself",
         "3F": "she her hers it its they them their herself itself", "3P": "they them their theirs themselves"}
POSS = {"1S": "my", "1P": "our", "2": "your", "3M": "his its", "3F": "her its their", "3P": "their"}
OBJ = {"1S": "me", "1P": "us", "2": "you", "3M": "him it", "3F": "her it them", "3P": "them"}
W_OK = r"\b(and|but|nor|or|while|when|though|although|yet|by|with|so|then|as|also|neither|even|whether)\b"
F_OK = r"\b(so|then|and|but|or|for|thus|therefore|yet|nor|that|lest|because|now|by|when|if|whereupon|surely)\b"
P_OK = (r"\b(to|for|by|in|with|of|from|on|upon|at|about|against|over|through|as|like|because|into|among|than|within|under|before|after|belongs?|toward|towards|out|due|thereby|therein|therewith|"
        r"concerning|regarding|without|despite|beside|has|have|had|having|possess\w*|that|let|besides|lest|until|when|such|just|thus|how|why)\b")
CONJ = re.compile(r"^(and|but|or|nor|while|when|so|then|though|although|yet|by|for|thus|therefore|lest|because|now|if)\b\s*", re.I)
PREP = re.compile(r"^(to|for|by|in|with|of|from|on|upon|at|about|against|over|through|as|like|into|unto)\b\s*", re.I)
PART = r"(up|out|back|away|off|down|over|forth|aside|apart|along)"
NAMES = set()
GODV = set()
GOD = {(6, 38), (6, 97), (6, 126), (6, 152), (7, 101), (28, 6), (36, 33), (44, 37), (56, 61), (57, 17), (70, 41), (72, 17)}     # "we" is God here, though the verse shows no capital We of its own


def person(x):
    m = re.match(r"([123])([MF]?)([SDP])", x or "")
    if not m:
        return None
    a, b, n = m.groups()
    return ("1S" if n == "S" else "1P") if a == "1" else "2" if a == "2" else "3P" if n in "DP" else "3F" if b == "F" else "3M"


def has(t, words):
    return bool(set(re.findall(r"[a-z]+", t.lower())) & set(words.split()))


def low(g):
    m = re.match(r"[^\W\d_]+", g)
    return g if not m or m[0] in NAMES or m[0] in ("I", "God") else g[0].lower() + g[1:]


def front(g, piece):
    return (piece + " " + low(g)).strip()


HEAD = re.compile(r"^((?:(?:and|but|or|nor|so|then|yet|that|lest|if|when|while|until|because|surely|who|whom|which|what|as|did|do|does|will|would|shall|should|can|could|may|might|must)\s+)*)", re.I)
AUXV = re.compile(r"^(?:(?:and|but|so|then|that|lest|if|when|while|surely|I|we|you|they|he|she|it|who|to|not|never|will|would|shall|should|can|could|may|might|must|do|does|did|have|has|had|be|been|is|are|was|were|being|also|indeed|already|fully|firmly|scarcely|let|used to|tried to|seek to|sought to|wants? to|cannot|did not|do not)\s+)*", re.I)
ENDP = r"(on|to|from|with|upon|in|for|of|over|into|at|about|by|against|after|toward|towards|near)$"
NEED = [(r"\b(come|comes|came|coming|convey\w*|speak\w*|spoke|spoken|prostrat\w*|respond\w*|belong\w*|recit\w* to|explain\w*|happen\w*)$", "to"), (r"\b(argu\w*|dispute\w*|contend\w*)$", "with"), (r"\b(wary|awe|afraid|take care|heedless)$", "of"),
        (r"\b(promise|support|good news|listen)$", "to"), (r"\b(look|looks|looked)$", "at")]


def with_object(core, o):
    for a, b in NEED:
        if re.search(a, core, re.I):
            return f"{core} {b} {o}"
    m = AUXV.match(core); i = m.end(); W = core[i:].split()
    if len(W) < 2 or re.search(r"\b" + ENDP, core) or re.search(r"[,/(]", core):
        return f"{core} {o}"
    return core[:i] + " ".join([W[0], o] + W[1:])


def with_subject(core, s):
    m = CONJ.match(core) if not re.match(r"(for|by)\b", core, re.I) else None
    a = m[0].lower() if m else ""; b = core[m.end():] if m else core
    m = re.match(r"(that|lest|if|when|while|until|because|who|what|which)\s+", b, re.I)
    if m:
        a += m[0]; b = b[m.end():]
    b = re.sub(r"^to (?=[a-z])", "", b); f = b.split()[0].lower() if b.split() else ""
    if not f or f == "not" or f.endswith("ing") and f not in ("bring", "sing"):
        return core
    if f in ("been", "gone", "given", "fallen", "taken", "seen", "done", "known", "shown", "begun", "spoken", "written", "chosen", "broken", "forgotten", "hidden", "become"):
        b = ("have " if f != "become" else "") + b
    if f in ("do", "did", "will", "have", "are", "were", "shall", "would", "can") and "?" in core:
        w_ = b.split(); return a + " ".join([w_[0], s] + w_[1:])
    return a + s + " " + low(b)


def compose(k, g, v, S, before, verse, prev):
    """S = list of features of the word's segments"""
    why = []; v0 = re.sub(r"\[[^\]]*\]", "", v); v = re.sub(r"[\[\]()]", "", v).strip(); vl = v.lower(); core = g
    pre = [f.split("|")[1] for f in S if f.startswith("PREFIX")]; suf = [f.split(":", 1)[1] for f in S if f.startswith("SUFFIX|PRON:")]
    stem = next((f for f in S if f.startswith("STEM")), ""); verb = "POS:V" in stem; noun = bool(re.search(r"POS:(N|ADJ|PN)\b", stem))
    sp = next((x for x in stem.split("|") if re.fullmatch(r"[123][MF]?[SDP]", x)), "") if verb else ""
    # object / possessive / pronoun after a particle
    ob = suf[:]
    if verb and ob and ob[0] == sp and sp not in ("3MS", "3FS"):
        ob = ob[1:]
    if verb and ob and ob[0] == sp and sp in ("3MS", "3FS") and False:
        ob = []
    p = person(ob[-1]) if ob else None
    if p and has(v, FORMS[p]) and not has(g, FORMS[p]):
        if verb:
            o = [x for x in re.findall(r"[a-z]+", vl) if x in OBJ[p].split()]
            if o:
                core = with_object(core, o[-1]); why.append("object")
        elif noun and re.match(r"(will|is|are|was|were|has|have|be)\b", core):
            o = [x for x in re.findall(r"[a-z]+", vl) if x in OBJ[p].split()]
            if o:
                core = with_object(core, o[-1]); why.append("object")
        elif noun and not re.search(r"\bwhose\b|[’']s\b|\bthat\b", core):
            q = [x for x in re.findall(r"[a-z]+", vl) if x in POSS[p].split()]; why.append("possessive")
            if q:
                m = re.match(r"^((?:(?:and|so|then|but|to|for|by|in|with|of|from|on|upon|at|like|as)\s+)*)(?:(?:the|a|an)\s+)?(.*)$", core, re.I); core = (m[1] + q[0] + " " + low(m[2]) if m[1] else q[0] + " " + low(m[2]))
            else:
                o = re.search(r"\b(of|for|to|with|from|in) (me|us|you|him|it|her|them)\b", vl); core = f"{core} {o[0]}" if o else core
        elif not noun and not re.search(r"\b(which|whom|whose|there\w*)\b", core, re.I):
            o = [x for x in re.findall(r"[A-Za-z]+", v) if x.lower() in FORMS[p].split()]; why.append("pronoun"); core = f"{low(core).rstrip(' ,')} {o[-1]}"
    # subject inside the verb
    if verb and "IMPV" not in stem:
        q = person(sp)
        if q in SUBJ and not (prev is None and has(before, FORMS[q].split()[0])) and has(v, FORMS[q].split()[0]) and not has(g, FORMS[q].split()[0]):
            s = SUBJ[q]
            if s == "we" and (verse in GODV or re.match(r"(?:And |So |Then |But |Surely |And surely )?[Ww]e\b", verse)) and re.search(r"\bWe\b", v):
                s = "We"          # the verse opens with God speaking (people's words open with a quotation mark)
            if s in ("we", "you") and re.search(r"(?<![.?!”:] )(?<!“)\b" + s.capitalize() + r"\b", verse[1:]) and re.search(r"\b" + s.capitalize() + r"\b", v):
                s = s.capitalize()
            x = with_subject(core, s)
            if x != core:
                core = x; why.append("subject")
    if "Al+" in pre and noun and re.search(r"\bthe\b", v0, re.I) and not re.search(r"\b(the|a|an|any|all|some|every|each|and|what|at|mankind|humankind|al-\w+|that|this|those|these|his|her|its|their|my|our|your|who|whom|which)\b", g, re.I) and g[:1].islower() and re.search(r"\bthe " + re.escape(re.sub(r"^(?:and|of|to|for|by|with|in|like|over|at|from|on) ", "", g).split()[0].lower()) + r"\b", verse.lower()):
        core = front(core, "the") if not PREP.match(core) else PREP.sub(lambda m: m[1] + " the ", core, count=1); why.append("the")
    if "ya+" in pre and not re.search(r"\bo\b", g, re.I):
        core = "O " + re.sub(r"^(My|If|Alas)\b", lambda m: m[0].lower(), re.sub(r"\s*\([^)]*\)", "", core)); why.append("O")
    core = re.sub(r"^has already$", "already", core) if any(x.startswith(("w:", "f:")) for x in pre) else core
    # prefixes, inside out
    c = None; rest = v
    if any(x.startswith(("w:", "f:")) for x in pre):
        m = CONJ.match(v); c = m[1].lower() if m else None; rest = v[m.end():] if m else v
    if any(x in ("bi+", "ka+") or x == "l:P+" for x in pre) and not re.search(P_OK, g, re.I):
        m = PREP.match(rest)
        if m and prev not in ("kafara", "kaAfir", "ka`firuwn", "ka*~aba", "jaHada", "yajoHadu"):
            core = front(core, m[1].lower()); why.append("preposition")
    if any(x.startswith("w:") for x in pre) and not re.search(W_OK, g, re.I):
        core = front(core, c if c and re.search(W_OK, c) else "and"); why.append("and")
    elif any(x.startswith("f:") for x in pre) and not re.search(F_OK, g, re.I) and c:
        core = front(core, c); why.append("so")
    return re.sub(r"\s+", " ", core).strip(), why


NOTE = re.compile(r"(?<=\S)\s*\((?:proper (?:personal )?name|personal name|a male personal name|name of an idol|Egyptian ruler|eponymous ancestor|a specific people/region|comparative|superlative|numeral|dual|dual subjects|plural|plural imperative|genitive|genitive plural|infinitive|"
                  r"passive|present|past|past knowledge|subject|vocative|state change|specific month|time duration|time unit|daytime|Scripture|Sustainer|Master|master|God|the skies|the land|earth|inner state|faculty|perceiving|organs of sight|animal|carcass|date-palm|water sources|watercourses|"
                  r"clothing|body remains|angelic being|divine attribute|the prophetic office|Day of Judgment|formations|group|humankind|descendants|wives|partners|women|worshipers|devotedly|duration|endlessness|season of heat|event|heavily|favor|a favor|bestow|arbitrate|pressure|"
                  r"accusations|by guesswork|as a collective|the act of praising|may die|would punish|hostility|unaware|directs|fashion|period|age|face|mounts|harm|glowing|removed|rear parts|as proper|in conduct|in security|of illness)\)", re.I)


def tidy(g, F):
    """drop grammar notes and either/or slashes from a gloss"""
    n = F.get(g, g); n = g if n == "=" else n
    n = re.sub(r"\s+", " ", NOTE.sub("", n)).strip()
    return F.get(n, n) if F.get(n) != "=" else n


def fixes(path=FIX):
    F = {}
    if os.path.exists(path):
        for ln in open(path, encoding="utf-8"):
            if " => " in ln and not ln.startswith("//"):
                a, b = ln.rstrip("\n").split(" => "); F[a.strip()] = b.strip()
    return F


def run(c, final, conv, lem, en, skip=()):
    """final: every word's gloss; returns {k: (new, why)} for the ones that change"""
    seg = collections.defaultdict(list); cap = collections.Counter(); lo = collections.Counter()
    for a, b, p, f in c.execute("select chapter,verse,word_pos,features_raw from morphology order by chapter,verse,word_pos,segment"):
        seg[a, b, p].append(f)
    for t in en.values():
        for m in re.finditer(r"(?<=[a-z,;] )[^\W\d_]+", t):
            (cap if m[0][0].isupper() else lo)[m[0].lower()] += 1
    NAMES.update(x.capitalize() for x in cap if cap[x] > lo[x]); NAMES.update(["We", "You", "He", "Him", "His", "Us", "Me", "My", "Our", "Your", "Haman", "Hāmān", "Thamud", "Thamūd", "Majuj", "Majūj", "Zechariah", "Zakariya"])
    GODV.update(en[k] for k in GOD); F = fixes(); D = fixes(os.path.join(HERE, "word_gloss_tidy.txt")); at = {tuple(map(int, a.split(":"))): b for a, b in F.items() if re.fullmatch(r"\d+:\d+:\d+", a)}; out = {}
    raw = final; final = {k: tidy(g, D) if k not in skip and g else g for k, g in raw.items()}
    out.update({k: (g, ["tidy"]) for k, g in final.items() if g != raw[k]}); out.update({k: (g, ["one"]) for k, g in at.items()})
    for k, S in seg.items():
        g = final.get(k, "")
        if not g or k in skip or k in at or not conv.get(k):
            continue
        n, why = compose(k, g, conv[k], S, final.get((k[0], k[1], k[2] - 1), ""), en[k[:2]], lem[k[0], k[1], k[2] - 1][0] if lem.get((k[0], k[1], k[2] - 1), ("", ""))[1] else None)
        if n != g:
            x = F.get(n)
            if x == "=" or x == g:
                continue
            out[k] = (x or n, why)
    return out


def main():
    import word_gloss_rules as r
    c = w.db(); new, keep, _, cur, lem, form, en = r.run(c); conv = r.al.load(c)[0]
    final = {**cur, **new}; out = run(c, final, conv, lem, en, r.rules()[1])
    print(len(out), "words", collections.Counter(y for _, x in out.values() for y in x).most_common())
    L = collections.defaultdict(list)
    for k, (n, why) in out.items():
        L[" ".join(why), final[k], conv[k].strip(), n].append(k)
    print(len(L), "distinct"); last = None
    with open(sys.argv[2], "w") as f:
        for (why, g, v, n), ks in sorted(L.items(), key=lambda z: (z[0][0], z[0][3].lower())):
            f.write((f"\n## {why}\n" if why != last else "") + f"{n} < {g} | {v} {ks[0][0]}:{ks[0][1]}:{ks[0][2]}" + (f" x{len(ks)}" if len(ks) > 1 else "") + "\n"); last = why


if __name__ == "__main__":
    main()
