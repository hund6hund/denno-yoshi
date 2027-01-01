"""Who does it, and to whom is it done? "das repräsentierende Individuum" represents; "代表される個人" is represented.
Words against words, like negation.py, German only: a present participle whose own verb stands in the passive before a noun of the translation.
Only the verbs listed here; no mark does not mean that the translation is right. Tried on 1262 translated sentences: 2 marks, both right."""
import functools, re

VERBS = {  # the stem before -end: how the verb is said in Japanese, without する
    "repräsentier": "代表|表象|代理|再現", "vertret": "代表|代理", "vorstell": "表象", "darstell": "表現|描写|叙述", "ausdrück": "表現", "bezeichn": "指示|表示|意味", "bedeut": "意味",
    "generalisier": "一般化", "verallgemeiner": "一般化|普遍化", "universalisier": "普遍化", "idealisier": "理想化", "abstrahier": "抽象|抽象化", "objektivier": "客観化|対象化", "vergegenständlich": "対象化|物象化",
    "legitimier": "正統化|正当化", "rechtfertig": "正当化", "begründ": "基礎づけ|基礎付け|根拠づけ|根拠付け|正当化", "konstituier": "構成", "konstruier": "構成|構築", "integrier": "統合", "organisier": "組織|組織化",
    "bestimm": "規定|決定", "beding": "制約|条件づけ|条件付け", "begrenz": "制限|限定", "einschränk": "制限|限定", "norm(?:ier)?": "規範化|規格化", "regulier": "規制|統制", "strukturier": "構造化", "transformier": "変容|変革|変形", "neutralisier": "中立化|中和",
    "herrsch": "支配", "beherrsch": "支配", "unterdrück": "抑圧", "ausbeut": "搾取", "entfremd": "疎外", "befrei": "解放", "emanzipier": "解放", "diskriminier": "差別", "ausschließ": "排除", "leit": "指導|主導", "regier": "統治", "verpflicht": "義務づけ|義務付け",
    "erkenn": "認識", "anerkenn": "承認", "wahrnehm": "知覚|認識", "beobacht": "観察", "interpretier": "解釈", "deut": "解釈", "versteh": "理解", "begreif": "把握|概念化", "reflektier": "反省|省察", "kritisier": "批判", "analysier": "分析", "beurteil": "判断|評価", "begehr": "欲望",
    "produzier": "生産|産出", "reproduzier": "再生産", "erzeug": "産出|生産|創出", "vermittel": "媒介", "sprech": "発話", "erzähl": "物語", "erinner": "想起", "negier": "否定", "transzendier": "超越", "überschreit": "超越"}
ENDS = r"end(?:e[nmrs]?)?\b"

@functools.lru_cache(20000)
def look(source, ja, lang):
    """-> reasons to doubt the translation, for the reader"""
    if lang != "de" or "end" not in source or "れ" not in ja: return ()
    why = []
    for stem, said in VERBS.items():
        m = re.search(rf"(?<!\w)(?!zu )(\w*{stem}{ENDS})(?<!end)", source, re.I)  # (?<!end): with an ending, that is before a noun or as one
        if not m or re.search(rf"\bzu {re.escape(m[1])}", source) or re.search(rf"{stem}(?:e?t(?:e[nmrs]?)?)\b", source, re.I): continue  # "der zu repräsentierende": to be represented; "repräsentiert": the passive may be of that
        done = re.search(rf"(?:{said})(?:さ|ら)?れ(?:る|た|ている|ていた|てきた)(?=[一-龥ァ-ヶ「『〈《]|もの|側)", ja)
        if done and not re.search(rf"(?:{said})(?:す|し|る|た)", ja): why.append(f"「する」と「される」が逆？：{m[1]} → {done[0]}")
    return tuple(dict.fromkeys(why))
