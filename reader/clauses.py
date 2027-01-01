"""A long German dass-clause or English that-clause at the end of a sentence: said after the main clause, not before it ("… 次のような仮定の誤りを…。「この道徳化は…」というものである。").
PLaMo gets the sentence in two marked pieces, the first closed with a colon; it then points forward by itself. Where the main clause goes on after the dass-clause, or the clause
says how much ("so …, dass"), two pieces would say something else: these stay whole. What was tried: results/ahead."""
import re

HEAD, TAIL = 40, 150  # so many letters before it and in it, at the least
TAG = re.compile(r"</?\w+>")
DASS = re.compile(r",\s*(?=(?:[»„“\"'(]|<\w+>)*(?:dass|daß)\b)")
SUB = r"(?:wenn|weil|da|obwohl|obgleich|während|indem|nachdem|falls|sofern|soweit|insofern|wie|was|wer|ob|als|damit|daß|dass)\b"
MEASURE = re.compile(r"\b(?:so|derart|dergestalt|solch\w*|dadurch|genug|zu \w+, als)\b", re.I)
JOINED = re.compile(r"(?:ohne|statt|anstatt|außer|als|so|auf|nur|vorausgesetzt)$", re.I)
GOES_ON = re.compile(r"(?:und |oder )?(?:ist|sind|war|waren|hat|haben|hatte|hatten|wird|werden|wurde|wurden|kann|können|konnte|muß|muss|müssen|soll|sollen|will|wollen|darf|dürfen|läßt|lässt|bleibt|so|dann)\b")
VERB = re.compile(r"[a-zäöü]\w*en (?:de[rmns]|die|das|dies\w*|ein\w*|sich|ihn\w*|es|sie|in|an|auf|aus|bei|durch|für|gegen|mit|nach|von|vor|zu|zum|zur|über|unter|um|nicht)\b")  # ", entsprechen dem": an adjective has no article after it
FINE = re.compile(r"(?:dass|daß|und|oder|sondern|zugleich|aber (?:nicht|auch|doch)|weder|noch|entweder|ob|als|bis|um|indem|sofern|soweit|obwohl|obgleich|falls|weil|wenn|da|wo\w*|wie|was|wer|weshalb|warum|also|das heißt|d\. ?h\.|etwa|insbesondere|"
                  r"(?:(?:in|an|auf|aus|bei|durch|für|gegen|mit|nach|von|vor|zu|über|unter|um|hinter|ohne|zwischen|seit|wegen) )?(?:de[rmns]|die|das|deren|dessen|denen|welche\w*))\b")

# English has no comma before it, and "that" is many things: only after words that are followed by what is said, thought or shown
SAY = (r"(?:argu|claim|suggest|show|hold|believ|maintain|insist|assert|contend|conclud|recogni[sz]|note|observ|point\w* out|stat|stress|emphasi[sz]|think|assum|suppos|presuppos|demonstrat|indicat|impl|mean|acknowledg|admit|conced|den|doubt|explain|remark|"
       r"declar|propos|reveal|find|see|say|realiz|realis|remind\w* \w+|convinc\w* \w+|warn|complain|object|repl|affirm|confirm|agree|fear|hop|know|appear|seem|follow|requir|demand|ensur|prov|hypothesi[sz]|speculat|infer|announc|write|add|make\w* (?:it )?(?:clear|plain|evident)|turn\w* out)"
       r"(?:e|es|s|ed|d|ing|y|ies|ied|ying|ted|ting)?|held|thought|meant|found|saw|seen|said|knew|known|wrote|written|proven|shown")
NOUN = r"claim|idea|view|belief|thesis|assumption|fact|argument|conclusion|suggestion|insight|assertion|contention|conviction|notion|hypothesis|recognition|observation|impression|possibility|danger|risk|sense|hope|fear|objection|charge|worry|point|proposition|principle|implication|consequence|conception|realization|evidence|proof|doubt|effect|conclusions|grounds"
PLAIN = r"clear|evident|obvious|true|important|possible|likely|unlikely|plausible|significant|striking|surprising|essential|crucial|necessary|noteworthy|aware|convinced|certain|sure|doubtful|apparent|worth noting"
FINITE = r"\b(?:is|are|was|were|has|have|had|does|do|did|can|could|may|might|must|will|would|shall|should|cannot|we|I|they|he|she|(?:gave|made|took|held|came|led|found|saw|wrote|\w{3,}ed|(?!(?i:thus|this|always|perhaps|besides|across|towards)\b)\w{2,}[^s\W]s) (?:the|an?|this|these|his|her|its|their|our|my|to|on|upon|no|from|by))\b"
THAT = re.compile(rf"\b(?:(?P<say>{SAY})|(?P<noun>{NOUN})|(?P<plain>{PLAIN}))(?:,? (?:however|therefore|then|thus|also|rather|instead|furthermore|for example|in fact|indeed),?)?(?: \([^()]*\))?(?P<gap>,?\s+)(?=(?:<\w+>)*that\b)", re.I)
SUB_EN = re.compile(r"(?:(?:and|but|or|yet|so) )?(?:if|when|while|whilst|although|though|because|since|as|given|unless|once|whereas|whether|after|before|until|by|in \w+ing|even (?:if|though)|insofar|provided|to|what|how|why|where|that)\b", re.I)
GOES_EN = re.compile(r"(?:but|and|yet) (?:\w+ly |rather |also )?\w{3,}[^s\W]s (?:to|the|an?|us|that|on)\b|(?:(?:and|but|or) )?(?:then|is|are|was|were|has|have|had|does|do|did|can|could|may|might|must|will|would|should|cannot|remains?|seems?|leads?|makes?|shows?|suggests?|provides?|becomes?)\b")

def english(text):
    for m in THAT.finditer(text):
        at = m.start("gap"); head, tail = TAG.sub("", text[:at]), TAG.sub("", text[m.end():])
        if len(head) < HEAD: continue
        if len(re.split(r"[;?!]", tail)[0]) < TAIL: return None
        if sorted(re.findall(r"<(\w+)>", text[:at])) != sorted(re.findall(r"</(\w+)>", text[:at])) or head.count("(") > head.count(")"): return None
        last = re.split(r"[;:]\s|[—–]| - ", head)[-1].strip("“\"‘([ "); clause = re.split(r",\s", last)[-1].lstrip("“\"‘([ "); word = (m["say"] or m["noun"] or m["plain"]).split()[0]; before = last[:last.lower().rfind(word.lower())].rstrip()
        noun = m["noun"] or word.lower() in ("claim", "hope", "fear", "doubt") and re.search(r"(?:\b(?:the|an?|this|his|her|its|their|our|my|any|no|some)|[’']s)(?: \S+){0,2}$", before, re.I)
        if SUB_EN.match(clause) or SUB_EN.match(last) and "," not in last or re.search(r"\b(?:so|such|too)\b(?: \S+){0,4}$", last, re.I): return None
        if re.search(r"(?<!, )\b(?:who|whom|which|whose|that|those|what|how)\b(?: \S+){0,5}$", before, re.I): return None  # "those who argue that … are": the main clause is still open
        if not re.search(FINITE, before) and (noun or not m["say"] or re.search(r"ing$", word, re.I) or before.endswith(" to")): return None  # "The view that … is": likewise
        if m["say"] and not re.search(r"\w", before) or re.match(r"that\W*(?:\.\.\.|…)", tail): return None
        if noun and re.search(r"\b(?:in|would|could|can|will|may|to|we|I|they)$|\bbetween\b", before): return None  # "in fact that", "we view that as", "between the view that … and"
        if noun and re.match(r"that (?:he|she|it|they|we|I|one)\b(?! (?:is|are|was|were|has|have|had|can|could|may|might|must|will|would|should|cannot|do|does|did)\b)", tail) : return None  # "the claim that he makes"
        if any(GOES_EN.match(p.lstrip("”\"’ ")) for p in re.split(r",\s+", re.split(r"[;:]", tail)[0])[1:]): return None
        return at, m.end()
    return None

def cut(text, lang="de"):
    """-> (end of the main clause, begin of the dass-clause) or None. text may hold marks <x1>…</x1>"""
    if lang == "en": return english(text)
    if lang != "de": return None
    for m in DASS.finditer(text):
        head, tail = TAG.sub("", text[:m.start()]), TAG.sub("", text[m.end():])
        if len(head) < HEAD: continue
        if len(re.split(r"[;?!]", tail)[0]) < TAIL: return None
        if sorted(re.findall(r"<(\w+)>", text[:m.start()])) != sorted(re.findall(r"</(\w+)>", text[:m.start()])): return None  # a mark that reaches over the cut
        last = re.split(r"[;:]\s", head)[-1].lstrip("»„“\"([ ")
        if MEASURE.search(last) or JOINED.search(head) or re.match(SUB, last, re.I) and "," not in last: return None
        for part in re.split(r",\s+", re.split(r"[;:]", tail)[0])[1:]:
            part = part.lstrip("»„“\"([ ")
            if GOES_ON.match(part) or VERB.match(part) and not FINE.match(part): return None
            if re.match(r"[a-zäöü]", part) and not FINE.match(part) and not re.match(r"\w+(?<!te)(?:e|en|er|es|em)\b", part): return None  # ", beruht auf", ", allerdings von"
        return m.start(), m.end()
    return None

def pair(text, at, k=1):
    """The two pieces as numbers k and k + 1"""
    return f"<s{k}>{text[:at[0]]}:</s{k}> <s{k + 1}>{text[at[1]:]}</s{k + 1}>"

def together(grown, sizes):
    """Pieces as they come -> sentences as they come. sizes: of how many pieces each is made"""
    k, held = 0, []
    for _, piece in grown:
        held.append(piece)
        if len(held) == sizes[k]: yield k, "".join(held); k += 1; held = []
