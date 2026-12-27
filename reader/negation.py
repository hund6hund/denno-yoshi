"""Does a negation or restriction of the original show in the translation? Words against words, German and English.
It finds a "nicht" that is gone; it seldom finds one whose reach has changed. No mark does not mean that the translation is right.
How often it hits and misses: results/negation. The words were settled there; change them only together with score_new.py."""
import functools, re

JA_NO = (r"ない|なく|なかっ|なけれ|なき|なし|せず|[らわかたさまなばがしれえべけせめてねぎじびみりいき]ず(?=に|、|。|と|とも|$)|ざる|ざれ|ぬ(?=[^く]|$)|ません|無|不|非|未|否|欠|失|拒|免れ|避け|"
         r"誰も|決して|いかなる|反し|代わり|抜き|困難|難し")
JA_AFFIX = r"無|不|非|未|否|欠|失|拒|免れ|避け|困難|難し|反し|いかなる|代わり|抜き"  # may stand for a word like "unmöglich" rather than for the "nicht"
JA_ONLY = r"だけ|のみ|しか|限|ばかり|唯一|単に|単なる|すぎ|過ぎ|ただ|もっぱら|専ら|初めて|こそ|ほかなら|一方的|至って"
JA_LIMIT = r"に(?:すぎ|過ぎ)な|ほか(?:は)?な[いく]|に(?:留|とど)ま|場合に限"
JA_HARD = r"ほとんど|ほぼ|めったに|滅多に|まず|難し|困難|かろうじて|到底|ろくに|余地|稀|まれ"
JA_IDLE = r"しかし|しかも|しかる|間違いな[くい]|疑いな[くい]|かもしれな[いく]|少なから|にもかかわらず|限定(?:的|条件|要素)|無条件|不可欠|不可避|無意識|不変|差し支えな[いく]"
JA_PART = (r"わけで(?:は|も)|とは限ら|必ずしも|一概に|とは言[いえ]|(?:すべて|全て|全部|常に|完全に|全面的に|同じ|同様|必然的)[^。、]{0,14}(?:ではな|でな|にはな|とはい|できな|しな|しも)|ほど|いくつか|一部|中に(?:は|も)|まったく同|"
           r"(?:十分|完全|全面的)に[^。、]{0,20}(?:ない|ず|なく|なかっ)")
SHIKA = r"しか(?!し)[^。]{0,40}?(?:ない|なく|なかっ|なけれ|ず|ません)"
BUT = r"(?:だけ|のみ|ばかり)(?:で(?:は|も)?な[いく]|ならず|でなく)"

RULES = dict(
    de=dict(
        no=r"\b(?:nicht|nichts|kein(?:e|en|em|er|es|s|erlei)?|nie|niemals|niemand(?:em|en|es)?|nirgend(?:s|wo)|mitnichten|weder|keineswegs|keinesfalls|ohne)\b",
        only=r"\b(?:nur|bloß|lediglich|ausschließlich|allein|einzig)\b", hard=r"\bkaum\b",
        both=r"\bnicht (?:nur|allein|bloß|lediglich)\b",
        idle=r"\b(?:nicht zuletzt|nicht umhin|nicht selten|nichts als|nicht ohne)\b",
        shika=r"\b(?:erst|kaum|höchstens|außer|anders|nichts)\b",
        part=r"\bnicht (?:alle[nrms]?\b|jede|immer\b|ganz\b|völlig|vollständig|vollends|unbedingt|notwendig|rundherum|rundweg|in (?:der|dem)selben|überall|so \w+ wie|genau(?:so)?\b|gleich\b)",
        affix=r"\b(?:un(?!d\b|s\b|ser|ter|gefähr)|in(?:kompat|dir|stabil|adäqu|akzept)|irr|miß|miss)\w+|\w+los(?:e[nrsm]?|igkeit)?\b|\b(?:verlor\w*|verlier\w*|fehl\w*|mangel\w*|vermeid\w*|verweiger\w*|ausgeschl\w*|schwierig\w*|schwer\w*)\b"),
    en=dict(
        no=r"\b(?:not|cannot|no|nothing|never|nobody|nowhere|none|neither|without)\b|n[’']t\b",
        only=r"\b(?:only|merely|solely|exclusively|just|alone)\b", hard=r"\b(?:hardly|scarcely|barely|rarely|seldom|(?<!a )(?<!very )few(?!er)|(?<!a )little)\b",
        both=r"\b(?:not|cannot|n[’']t)(?: \w+){0,3}? (?:only|merely|just|simply|solely)\b",
        idle=r"\bno doubt\b|\bnot least\b|\bnothing (?:but|other than)\b|\bnot without\b|\bnot infrequently\b|\bwhether or not\b|\bcannot (?:but|help)\b|\bnot surprisingly\b|\bthe only\b",
        shika=r"\b(?:until|hardly|at most|except|but|other than|nothing|unless|no more than)\b",
        part=r"\b(?:not|n[’']t|cannot)(?: be)? (?:all\b|every|always|entirely|wholly|completely|fully|necessarily|quite|exactly|altogether|the same|identical|equally|as \w+ as|so \w+ as)",
        affix=r"\b(?:non|un(?!d(?:er|o)|i|til|less)|in(?:compat|equal|justice|evit|depend|vis|viol)|im(?:poss|mun)|dis(?!c|t|p)|ir)[\w-]+|\w+less\b|\b(?:lost|lose|lack|fail\w*|exclud\w*|exten\w*|reject\w*|refus\w*|avoid\w*|difficult\w*|misunder\w*)\b"))
RULES = {l: {k: re.compile(p, re.I) for k, p in r.items()} for l, r in RULES.items()}

def _source(t, r):
    both = len(r["both"].findall(t))
    return dict(no=len(r["no"].findall(t)) - both, only=len(r["only"].findall(t)) - both > 0, both=both > 0, hard=bool(r["hard"].search(t)))

def _ja(t):
    shika = bool(re.search(SHIKA, t)); rest = re.sub(SHIKA, "◇", t); both = bool(re.search(BUT + r"|単に[^。]{0,20}(?:で(?:は|も)?な[いく]|ならず|でなく)", rest)); rest = re.sub(BUT, "◆", rest)
    rest = re.sub(r"なければなら(?:ない|なかっ|ず)|なくてはなら(?:ない|なかっ)|ざるを得な[いかく]|に(?:ほか|他)なら(?:ない|なかっ)|かもしれ(?:ない|ませ)|に違いな[いか]|に(?:すぎ|過ぎ)な[いかく]", "", rest)
    return dict(no=bool(re.search(JA_NO, rest)), only=shika or bool(re.search(JA_ONLY, rest) or re.search(JA_LIMIT, t)), shika=shika, both=both, hard=bool(re.search(JA_HARD, t)))

@functools.lru_cache(20000)
def look(source, ja, lang):
    """-> reasons to doubt the translation, for the reader"""
    r = RULES.get(lang)
    if not r: return ()
    the = lang == "en" and bool(re.search(r"\bthe only\b", source, re.I)); s = re.sub(r"\bnicht-(?=\w)", "un", r["idle"].sub(" ", source), flags=re.I); t = re.sub(JA_IDLE, "", ja)  # Nicht-Theologen: 非神学者
    a, b, why = _source(s, r), _ja(t), []
    no = _ja(re.sub(JA_AFFIX, "", t))["no"] if r["affix"].search(s) else b["no"]
    name = lambda k: "、".join(dict.fromkeys(m[0] for m in r[k].finditer(s))) or "the only"
    if a["no"] > 0 and not no: why.append(f"否定が訳にない？：{name('no')}")
    if (a["only"] or the) and not b["only"]: why.append(f"限定が訳にない？：{name('only')}")
    if a["both"] and not (b["both"] or b["no"]): why.append(f"「{name('both')}」が訳にない？")
    if a["hard"] and not (b["hard"] or b["no"]): why.append(f"「{name('hard')}」が訳にない？")
    if b["shika"] and not (a["only"] or the) and not r["shika"].search(s): why.append("「しか…ない」が原文にない？")
    if r["part"].search(source) and not re.search(JA_PART, ja): why.append(f"「{r['part'].search(source)[0]}」：全否定になった？")
    return tuple(why)

def split(text, lang):
    """The text in pieces, those of negation and restriction as [word]: to be seen side by side in the original and in what was translated back."""
    r = RULES.get(lang); out, at = [], 0
    if not r: return [text]
    for m in re.finditer("|".join(f"(?:{r[k].pattern})" for k in ("no", "only", "hard")), text, re.I): out += [text[at:m.start()], [m[0]]]; at = m.end()
    return [x for x in out + [text[at:]] if x]
