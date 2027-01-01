"""Whose words are these? German says it with the verb: "Das Parlament sei keine Stätte ..." is somebody's view, not the author's.
Words against words, like negation.py: finds the sentences whose main verb is in the Konjunktiv I, and asks whether the translation says "という", "とされる" and the like.
Also the pronouns that became a person in the translation: German er and sie may be a concept or a book."""
import functools, re
import names

SURE = r"sei|seien|habe|könne|müsse|solle|dürfe|wolle|wisse|werde"
MORE = (r"gebe|lasse|bleibe|komme|gehe|stehe|führe|mache|liege|bestehe|finde|sehe|nehme|heiße|bedeute|bedürfe|gelte|erscheine|scheine|halte|bilde|bringe|handele|handle|verfüge|entspreche|spreche|beruhe|ergebe|folge|gehöre|"
        r"erfordere|verlange|verliere|gewinne|erhalte|entstehe|verstehe|setze|stelle|zeige|diene|fehle|treffe|trage|trete|falle|schaffe|beziehe|beginne|enthalte|ermögliche|erlaube|biete|wirke|lebe|denke|glaube|kenne|leiste|"
        r"brauche|sage|erkläre|begründe|beschreibe|erfülle|erreiche|erzeuge|existiere|impliziere|repräsentiere|vertrete|verkenne|übersehe|unterliege|verfalle|verfehle|markiere|erwachse|zerstöre|ziehe|zwinge|besitze|bezeichne|unterscheide|verbinde|übernehme|verweise|vollziehe|widerspreche")
SEEN = (r"akzeptiere|antworte|arbeite|beeinflusse|beeinträchtige|befinde|begebe|begegne|begnüge|begreife|behaupte|behüte|beinhalte|bejahe|bekomme|bemerke|benutze|benötige|berge|beschwöre|beschäftige|bestimme|"
        r"bestätige|betone|betrachte|betreibe|beuge|bewahre|bewege|beweise|bezahle|bezeuge|binde|breche|deute|drücke|dulde|durchdringe|durchlaufe|durchziehe|empfehle|entbehre|entfalte|enthülle|entlasse|entnehme|"
        r"entscheide|entspringe|entwerfe|entziehe|erfasse|erfolge|erhebe|erlebe|erstrecke|ertrage|erweise|erwähne|eröffne|fasse|fokussiere|formuliere|forsche|frage|fruchte|fungiere|füge|fühle|garantiere|gebrauche|"
        r"gefährde|gelange|genüge|gerate|geriere|geschehe|gewährleiste|greife|gründe|hege|helfe|herrsche|hinterlasse|hänge|ignoriere|integriere|koinzidiere|konstituiere|korrespondiere|korrigiere|lege|lehre|leite|"
        r"lerne|lese|löse|messe|missverstehe|mißverstehe|neige|nenne|passe|produziere|projiziere|prüfe|realisiere|reduziere|reflektiere|reformuliere|regiere|rekonstruiere|reproduziere|respektiere|resultiere|rette|"
        r"rücke|schlage|schließe|schneide|schreibe|schreite|spiele|stecke|sterbe|stoße|strukturiere|stütze|suche|supponiere|säkularisiere|teile|transzendiere|treibe|umfasse|untergrabe|unterstelle|untersuche|"
        r"unterwerfe|verabsolutiere|veranlasse|verantworte|verberge|verdanke|verdiene|verdränge|vereine|verfahre|verfasse|verfolge|vergehe|vergesse|vergleiche|verhalte|verlasse|verleihe|vermeide|vermische|vermute|"
        r"verneine|vernichte|verschaffe|verschwinde|verselbständige|versetze|verstecke|verstelle|versuche|verwalte|verwende|verwerfe|verzichte|wachse|wage|wende|werfe|widerstreite|wähle|wünsche|zehre|zeichne|"
        r"zerbreche|zerreiße|zähle|öffne|übergehe|überlasse|überlebe|überschreite|übersetze|übertrage|überwiege|überwinde|überzeuge")  # verbs that stand in the Konjunktiv I in the German papers of the library (54 papers, 31000 sentences, parsed 2026-12-28), and strong verbs of the same kind
TOLDBY = (r"ahne|argumentiere|beachte|beantworte|beauftrage|bedauere|bedenke|befehle|befürchte|befürworte|begrüße|behandele|behandle|beharre|bekenne|beklage|belehre|beobachte|berichte|berufe|berücksichtige|beschließe|"
          r"bestreite|beteuere|bezweifele|definiere|dringe|dränge|entdecke|entgegne|entschließe|erachte|erfahre|ergreife|ergänze|erinnere|erkenne|erteile|erwarte|erwidere|erwäge|erzähle|fordere|gestalte|gestatte|"
          r"gestehe|hoffe|höre|insistiere|interpretiere|klage|konstatiere|kritisiere|leugne|lobe|mahne|melde|plädiere|postuliere|propagiere|rechne|rechtfertige|rufe|rühme|schicke|schildere|streite|unterrichte|urteile|"
          r"verbessere|verbiete|vernehme|verpflichte|verrate|verschweige|versichere|verspreche|verteidige|vertraue|warne|weigere|widerlege|zweifele|überlege|überrasche")  # verbs of reporting and arguing that those papers happen not to show; gaps found by comparing with "Das kleine Wörterbuch der Redeeinleiter" (IDS, owid.de/plus/redeeinleiter)
STORY = (r"bedinge|bedrücke|begleite|begütige|behalte|bekreuzige|benachrichtige|besinne|besorge|bestrebe|bete|brumme|brülle|deklamiere|diktiere|donnere|drohe|durchfahre|dünke|echoe|entschuldige|entsinne|erbiete|"
         r"ermesse|ermuntere|errate|ersuche|ertöne|examiniere|fahre|fange|fauche|flehe|flüstere|fürchte|gelle|gewahre|grinse|grolle|grunze|grüße|hauche|hebe|heule|hole|höhne|jage|jammere|jauchze|kichere|klinge|kläre|"
         r"kolportiere|kommandiere|kreische|lache|lehne|lächele|lüge|merke|murmele|platze|poltere|prophezeie|rate|raune|reize|rempele|rotiere|schalte|schelte|scherze|schimpfe|schluchze|schmeichele|schnarre|schnaube|"
         r"schreie|schwöre|sehne|seufze|singe|sorge|spotte|spöttele|stammele|stottere|stöhne|träume|täusche|unterbreche|verdenke|verlaute|vermahne|vermeine|verwundere|wette|wimmere|wittere|wundere|wähne|zittere|"
         r"überrede")  # the other verbs of that dictionary, for stories and newspapers
KI = re.compile(rf"\b(?:{SURE}|{MORE}|{SEEN}|{TOLDBY}|{STORY})\b")
QUOTED = re.compile(r"»[^«]*«|„[^“”\"]*[“”\"]|“[^”]*”|\([^()]*\)|\[[^\]]*\]")
SUB = re.compile(r"^(?:und |oder |aber |sondern |denn |doch )?(?:daß|dass|ob|weil|wenn|als|da(?= \w+ \w)|damit(?! (?:ist|sind|wird|werden|hat|haben|sei|seien|habe|werde|könne|kann|wäre|soll|muß|muss|ändert|stellt|entsteht)\b)|obwohl|obgleich|während|indem|nachdem|bevor|ehe|bis|sofern|soweit|soviel|insofern(?! (?:ist|sind|wird|sei|seien|habe|werde|könne|müsse|hat|kann|gebe)\b)|falls|sobald|solange|wie|wo|wobei|wodurch|womit|wonach|worin|woran|worauf|wozu|warum|weshalb|inwiefern|inwieweit|"
                 r"(?:\w+ )?(?:dessen|deren|denen|welche[rsnm]?|wer|wen|wem|was))\b", re.I)
REL = re.compile(r"^(?:(?:in|an|auf|aus|bei|durch|für|gegen|mit|nach|über|um|unter|von|vor|zu|zwischen|hinter|ohne) )?(?:der|die|das|den|dem)\b")
IND = re.compile(r"\b(?:ist|sind|war|waren|hat|haben|hatte|hatten|wird|werden|wurde|wurden|kann|können|konnte|konnten|muß|muss|müssen|mußte|musste|soll|sollen|sollte|will|wollen|wollte|darf|dürfen|mag|läßt|lässt|wäre|wären|hätte|hätten|könnte|könnten|würde|würden|müßte|müsste|dürfte|ließ|gab|kam|ging|stand|fand|sah|schrieb|schrieben|sprach|hieß|blieb|hielt|nahm|weiß|"
                 r"\w{2,}(?:iert|ierte|ierten|tet|chte|gte|nte|lte|rte)|(?!(?:nicht|selbst|jetzt|erst|zuerst|zunächst|oft|fast|seit|statt|damit|somit|insgesamt|überhaupt|sonst|längst|höchst|meist|sofort|dort|bereit|bestimmt|erneut|direkt|konkret|abstrakt|gut|weit|zeit|bekannt|mit|samt|halt|echt|recht|leicht|schlecht|strikt|exakt|absolut|explizit|implizit|adäquat|privat|spät|rot|tot|laut|nächst|äußerst|möglichst|zuletzt|anerkannt|dargestellt|(?:ge|be|ver|er|ent|zer|\w+ge)\w+t)\b)[a-zäöüß]{3,}t)\b")
IND2 = re.compile(r"\b(?:be(?:hauptet|tont|steht|merkt|deutet|zeichnet|schreibt|greift|ginnt|zieht|ruht|tritt|gründet|stimmt)|ver(?:steht|tritt|weist|langt|wirft|sucht|bindet|kennt)|er(?:klärt|kennt|scheint|gibt|innert|wähnt|läutert)|ent(?:spricht|steht|hält|wickelt)|geht|gibt|gilt|genügt|gehört)\b")
OWN = re.compile(r"\b(?:hin|dar|an|ge|er|be|vor|ein|zu|her|fest|klar|ver)?(?:ge)?(?:wiesen|nannt|wähnt|merkt|sagt|dankt|innert|tont|stellt|legt|hoben|führt|geben|gangen|setzt|zeichnet|fügt|schickt|halten|gestanden|deutet|griffen|stattet|laubt|räumt|zogen|lassen|geschlagen|empfohlen|zitiert|skizziert|notiert|resümiert|rekapituliert)\b\s*[.:;,–—!]?\s*$|\b(?:hingewiesen|verwiesen|genannt|erwähnt|benannt|bemerkt|angemerkt|gesagt|gedankt|erinnert|betont|festgehalten|hervorgehoben|angeführt|zitiert|vorausgeschickt|hinzugefügt|dahingestellt|empfohlen|zugestanden|eingeräumt|gestattet|erlaubt|gezeigt|dargestellt|dargelegt)\b")
WISH = re.compile(r"\b(?:man (?:sehe|füge|versuche|vergleiche|nehme|beachte|denke|bedenke|stelle|lese|setze|sage|halte|verstehe|komme|führe|frage)\b|(?:sehe|vergleiche|nehme|denke|stelle|lese|setze) man\b|es sei denn|^(?:und |oder )?sei(?:en)? es\b|wie (?:dem|immer)\b[^,]{0,20}\bsei|Gott sei|sei'?s\b|als (?:sei|habe|könne|werde|ob)\b)", re.I)

TOLD = re.compile(r"(?:behaupte|\b(?:be|unter|ge|aus)?sag|mein[te]|glaub|beton|erklär|schreib|lehr|bemerk|beteuer|denk|vermut|vorwirf|hinweis|zeig|Behauptung|Hinweis|These|Formel|Auffassung|Ansicht|Vorwurf|Meinung|Annahme|Idee|Vorstellung|Kritik|Einwand|Argument|Urteil|Missverständnis|Mißverständnis)\w*(?: \w+){0,5}$")

def _clauses(t):
    t = QUOTED.sub(lambda m: "_" if m[0][0] in "([" else "_Q_", t)
    return [c.strip(" _") for c in re.split(r"[,;:]| [–—-] |—", t) if c.strip(" _")]

@functools.lru_cache(20000)
def verb(text):
    """The Konjunktiv I that is the main verb of a German sentence, or None"""
    if QUOTED.fullmatch(text.strip(" .")): return None
    after, last = False, ""  # after: the clause before was a dependent one, its end may still be running
    for c in _clauses(text):
        if re.match(r"(?:so|wie) (?:\w+ )?[A-ZÄÖÜ]|so (?:meint|sagt|schreibt|heißt|argumentiert|behauptet|betont|glaubt)\b", c) and len(c.split()) < 8 and not KI.search(c): continue  # ", so Habermas,"
        before, last = last, c
        if SUB.match(c) or after is None and REL.match(c): after = None; continue
        m = next((m for m in KI.finditer(c) if not (m[0] not in ("sei", "seien", "könne", "müsse", "solle", "dürfe", "wolle", "wisse") and re.search(r"\b(?:[ij]ch|meine[rsnm]?)\b", c, re.I))), None)
        if not m and KI.search(c) and c.split()[0].lower() in ("ich", "jch"): return None
        i = min((x.start() for x in (next((x for x in IND.finditer(c) if not (m and re.search(r"ten?$", x[0]) and x[0] not in ("hatte", "hatten", "könnte", "könnten", "müßte", "müsste", "dürfte", "sollte", "konnte", "konnten", "wollte", "musste", "mußte"))), None), IND2.search(c)) if x), default=None)  # "erzeugte Rationalität werde"
        if m and (i is None or m.start() < i):
            if TOLD.search(before): return None  # "Adorno behauptet, Widerlegung sei ...": who says it stands there
            tail = c[m.end():].strip(" .!?")
            if WISH.search(c) or m[0] in ("sei", "seien") and (OWN.search(c[:m.start()].lower()) or OWN.search(text[text.find(m[0]):].split(",")[0] if len(tail) > 60 else c)): return None
            if REL.match(c) and not tail: after = None; continue  # "der ... sei": a relative clause ends in its verb
            if tail or not c[:m.start()].strip(): return m[0]
        if i is not None and not (REL.match(c) and re.search(r"\w+$", c) and i + 12 > len(c)): return None  # an indicative main verb governs what follows
        after = None
    return None

# The Konjunktiv II, where its form alone tells it: the auxiliaries and modals, and the strong verbs that differ from their preterite (after "Liste starker Verben", de.wikipedia). Not "sollte", "wollte", "machte", "gingen", which may be plain past; not "möchte", an everyday verb of its own.
_PRE = r"(?:(?:ab|an|auf|aus|bei|dar|durch|ein|fest|fort|her|hin|hinaus|hinzu|hervor|mit|nach|statt|teil|über|um|unter|vor|voraus|weg|wieder|zu|zurück|zusammen|wider)?(?:be|ver|ent|er|zer|ge|miss|miß)?)"
_BOTH = (r"gäb|käm|nähm|läg|säß|säh|spräch|bräch|träf|trät|lör|zög|stünd|fänd|gält|hälf|hülf|stürb|würf|schlüg|trüg|wüchs|schlöss|schlöß|flöss|flöß|göss|göß|nöss|nöß|böt|schöss|schöß|flög|bög|lög|frör|läs|bät|schäh|gäß|schwänd|"
         r"gänn|gönn|wänn|wönn|schüf|höb|lüd|grüb|brächt|dächt")  # -e and -en
_ONE = r"blieb|ging|hielt|ließ|fiel|hieß|schrieb|schien|rief|hing|lief|wies|stieg|litt|stritt|schwieg|riet|fing|glich|wich|riss|zwäng|spräng|trög"  # only -e: "blieben" is also the past
SECOND = re.compile(rf"\b(?:(?:wäre|hätte|würde|könnte|müsste|müßte|dürfte|bräuchte|wüsste|wüßte)n?|täte|(?:be|ver|ge|ent)ständen?|(?:ge|miss|miß)längen?|{_PRE}(?:(?:{_BOTH})en?|(?:{_ONE})e))\b")
NOT2 = re.compile(r"(?:be)?trügen|betrüge|bewiesen?|verwiese?n|gewiesen?|wiese|geläs|gebäten|gespräche|(?:ein)?flößen|gönnen?|gewiche|verbliche")  # other words of the same letters: "trügen" is also "to deceive"
def second(text):
    """The forms of the Konjunktiv II in a German sentence, in main and dependent clauses alike"""
    t = re.sub(r"^[^\w]*(?:Würde(?= (?:ich|er|sie|es|man|wir|der|die|das|dies\w*|sich|nicht|mit|ein\w*|[A-ZÄÖÜ])\b)|(?!Würde)[A-ZÄÖÜ]\w+)", lambda m: m[0].lower(), text)
    return list(dict.fromkeys(m[0] for m in SECOND.finditer(t) if not NOT2.fullmatch(m[0])))

SAID = re.compile(r"と(?:いう|いった)(?=[。」）（]|の(?:だ|である|が|は)|こと(?:だ|である|になる)|わけ|$)|と(?:も|は)?(?:され|みなされ|見なされ|言われ|いわれ)(?:る|た|て|、)|とのこと|そうだ[。、]|らしい|だという|(?:に(?:よれ|言わせれ|いわせれ|従え)ば|によると|曰く|いわく|の(?:見解|考え|主張|説|理解|見方|解釈|議論|立場)(?:では|によ|に従|から))|"
                  r"と(?:、)?(?:[^、。「」]{0,12}は)?(?:述べ|主張|論じ|考え|見な|みな|説[いか明]|指摘|語[りるっ]|記[しす]|書[いくか]|批判|強調|断[言じ]|捉え|とらえ|理解|言[いうっえ]|いう(?:主張|見解|考え|説|指摘|批判|議論|立場|見方|理解|認識|解釈)|結論|反論|異議|応じ|答え|付け加え|評[すし]|解[すし]|信じ|呼(?:び|ん(?!だ(?:もの|ところ|[一-龥ァ-ヶ「『]))|ぶ(?!もの|ところ|[一-龥ァ-ヶ「『])))|(?:た|る|だ|べき|[なしたよ]い)とし、")  # not "前提とし、", "向けようとし、"

def says(ja): return bool(SAID.search(ja))

ENDS = re.compile(r"(?<!違)(?<!争)(?<!問)(?<!扱)(?<!らい)(?<!ひと)(?<!一)[るたいだうくすつぬぶむぐん]$")  # a verb or an adjective, not a noun
def _reported(x, how):
    x = re.sub(r"なの(?:である|だ)$", "である", x); x = re.sub(r"(?<=[るたいうくすつぬぶむぐ])の(?:である|だ)$", "", x); x = re.sub(r"です$", "である", x)
    return x + ("という" if how == "という" and ENDS.search(x) else "だという" if how == "という" else "とされる")
def report(ja, how):
    """The same translation, ending in 〜という。 or 〜とされる。 (how), or None where that cannot be put. Of several sentences only the last one is changed."""
    m = re.fullmatch(r"(.*?)(。?)((?<=。)\s*(?:\d{1,3}|[⁰¹²³⁴-⁹]+))?", ja.strip(), re.S); x, tail = m[1], m[3] or ""
    if not x or re.search(r"[？?!！…]$|か$|^（[^（）]*）$", x) or any(x.count(a) != x.count(b) for a, b in ("（）", "「」")): return None
    if x.endswith("」"):  # what is quoted may be a whole sentence of its own
        inner = x[:-1].rstrip("。"); return inner + "」" + ("という" if how == "という" and ENDS.search(inner) else "だという" if how == "という" else "とされる") + "。" + tail
    p = re.search(r"\s*（[^（）]*）$", x)
    if p and (ENDS.search(x[:p.start()].rstrip("。")) or re.search(r"\d|頁|参照", p[0])): return _reported(x[:p.start()].rstrip("。"), how) + p[0] + "。" + tail  # "… である（28頁）。"
    return _reported(x, how) + "。" + tail

THEY = dict(de=re.compile(r"\b(?:er|sie|ihm|ihn|ihnen|ihr(?:e[nmrs]?)?|sein(?:e[nmrs]?)?|dessen|deren)\b", re.I), en=re.compile(r"\b(?:they|them|their|theirs)\b", re.I))
HE = re.compile(r"彼女(?:ら|たち)?|彼(?:ら|等|たち)?(?![方岸此])")
@functools.lru_cache(20000)
def persons(source, ja, lang):
    """-> (pronouns of the original, persons in the translation) where a thing may have become a person"""
    if lang not in THEY: return None
    s = re.sub(r"\b(?:Sie|Ihnen|Ihre?[nmrs]?)\b(?<!^Sie)(?<!^Ihre)", " ", source) if lang == "de" and re.search(r"[a-zäöüß,] (?:Sie|Ihnen)\b", source) else source
    a, b = list(dict.fromkeys(m[0] for m in THEY[lang].finditer(s))), list(dict.fromkeys(HE.findall(ja)))
    return (a, b) if a and b else None

TWICE = re.compile(r"彼(?:女|ら)?(?:は|が|も)[^。「」]{0,14}彼(?:女|ら)?(?:に|を|から)")
SOMEONE = dict(
    de=re.compile(r"\b(?:Autor|Verfasser|Philosoph|Denker|Theoretiker|Kritiker|Dialektiker|Politiker|Vertreter|Gegner|Anhänger|Schüler|Lehrer|Leser|Bürger|Herrscher|Forscher|Wissenschaftler|Historiker|Künstler|Redner|Sprecher|Teilnehmer|Mensch|Mann|Männer|Frau|Kind|Papst|Bischof|Bischöfe|König|Kaiser|Fürst|Richter|Arbeiter|Abgeordnete|Wähler|Minister|Präsident|Kanzler|Person(?=en\b|\b)|[A-ZÄÖÜ][a-zäöüß]+(?:iker|ologe|osoph|jurist|ianer|aner|ist(?=en\b)|forscher|theoretiker|führer))(?:e?n|s|in|innen)?\b|\b(?:jemand|niemand|jeder, der|wer)\b"),
    en=re.compile(r"\b(?:author|philosopher|thinker|theorist|critic|scholar|reader|citizen|writer|historian|student|people|persons?|human beings?|men|man|wom[ae]n|child(?:ren)?|members?|participants?|agents?|subjects?|individuals?|others|\w{3,}(?:ians|ists|ologists))s?\b", re.I))
def doubtful(k, sentences, ja, people, lang):
    """In a paragraph translated as a whole er and sie mostly found their person. What is left to doubt: "he ... him" in one breath, or nobody near who could be meant."""
    if TWICE.search(ja): return True
    near, s = [], sentences[k]
    for j in range(k, max(-1, k - 12), -1):
        if sentences[j]["kind"] == s["kind"]: near.append(sentences[j]["text"])
        if len(near) == 5 or sentences[j]["kind"] == "heading": break
    t = " ".join(near); return not (SOMEONE[lang].search(t) if lang in SOMEONE else True) and not (people and re.search(r"(?<!\w)(?:" + "|".join(map(re.escape, people)) + r")(?:s|’s|'s|sche[nrsm]?)?(?!\w)", t))

TELL = r"(?:sagt|schreibt|betont|behauptet|meint|erklärt|argumentiert|kritisiert|versteht|sieht|bezeichnet|beschreibt|begreift|konstatiert|fordert|definiert|bestimmt|spricht|nennt|vertritt|hebt|geht|weist|wirft|stellt|unterscheidet|entwickelt|zufolge|hält|führt|formuliert|plädiert|diagnostiziert|charakterisiert|warnt|schärft|folgert|notiert|urteilt|moniert|zeigt|verteidigt|begrüßt|äußert|lehnt|sah|schrieb|meinte|betonte|sprach|hielt)"
FIRST = r"(?:[A-ZÄÖÜ][\w.-]* )?"  # a first name
BESIDE = r"(?:\b[Ww]ie (?:auch |schon |bei |für |etwa )*|\b[Aa]nders als (?:bei |für )?|\bim (?:Gegensatz|Unterschied|Vergleich) zu |\b(?:ähnlich|ebenso|genauso) wie (?:bei |für )?|\bals (?:bei |für )?)"  # only compared with; "Wie Hegel hält Schmitt ...", but not "Wie Hegel schreibt, ..."
UNDER = re.compile(r"\b(?:in|im|an|am|auf|aus|bei|durch|für|gegen|mit|nach|über|um|unter|vom?|vor|zu[mr]?|zwischen|gegenüber|laut|gemäß|so|ohne|und|des|der) (?:[A-ZÄÖÜ][\w.-]* )?$", re.I)
def _role(t, a, b):
    """How likely the person named in t[a:b] is the one who speaks there: 3 it is said so, 2 the subject, 1 named, 0 only compared with"""
    before, after = t[:a], t[b:]
    if (m := re.search(BESIDE + FIRST + "$", before)) and not (re.match("wie", m[0], re.I) and re.match(rf"[^,]*\b{TELL}\s*(?:[,.]|$)", after)): return 0
    if re.match(r"s? (?:Auffassung|Ansicht|These|Meinung|Sicht|Argument|Kritik|Position)|s? zufolge\b", after): return 3
    if re.match(r"['’]?s\b", after): return 1
    if re.search(r"\b(?:so (?:auch |etwa |der \w+ )?|(?:nach|laut|gemäß) )" + FIRST + "$", before, re.I): return 3
    if re.search(r"\b(?:für|bei) (?:den \w+ )?" + FIRST + "$", before, re.I): return 2
    if re.search(r"\b(?:von|durch) " + FIRST + "$", before): return 2 if re.search(r"\b(?:wird|werden|wurden?|worden)\b", t) else 1
    if UNDER.search(before): return 1
    if re.match(rf"(?: \w+){{0,3}} {TELL}\b", after) or re.search(rf"\b{TELL}(?: \w+){{0,2}} (?:\w+ )?{FIRST}$", before): return 3
    return 2

def _inside(t, N):
    """The persons who do something within the view itself: "Erstens habe Fraenkel gezeigt, ..." is not what Fraenkel says"""
    out = set()
    for c in _clauses(t):
        if KI.search(c): out |= {m[1] for m in re.finditer(rf"\b{N}\b(?!['’])", c) if not UNDER.search(c[:m.start()]) and not re.match(r" zufolge\b", c[m.end():])}
    return out

def holders(k, sentences, people, full=()):
    """Whose view sentence k may give: [(name, the sentence that speaks for it)], the likeliest first. All who are named nearby: the reader chooses."""
    if not people: return []
    N = "(" + "|".join(sorted(map(re.escape, people), key=len, reverse=True)) + ")"; name = re.compile(rf"\b{N}(?=(?:s|['’]s?)?(?!\w))"); best, seen = {}, 0; text = lambda s: QUOTED.sub(lambda m: " " * len(m[0]), names.hide(s["text"], people, full)); not_ = _inside(text(sentences[k]), N)
    for j in range(k, -1, -1):
        s = sentences[j]
        if s["kind"] != sentences[k]["kind"]:
            if s["kind"] == "heading": break
            continue
        if seen > 8 or seen > 4 and best: break  # the four sentences before it; more only while nobody is named
        t = text(s)
        for m in name.finditer(t):
            if m[1] in not_: continue
            r = _role(t, m.start(1), m.end(1)); worth = (r > 0, r - .35 * seen)
            if m[1] not in best or worth > best[m[1]][0]: best[m[1]] = worth, s
        seen += 1
    return [(n, s) for n, (_, s) in sorted(best.items(), key=lambda x: x[1][0], reverse=True)]
