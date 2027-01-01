"""The words that are chosen on a page: whose they are, what they are in the other language, what is done with them, and how they leave the program"""
import os, re, subprocess
from PySide6.QtCore import QStandardPaths, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox
import epub_out, export, keep, match, pages, uses, work

def show_in_folder(path): subprocess.Popen(f'explorer /select,"{os.path.normpath(path)}"')

class Words:
    """A part of the window (app.py)"""
    def under(self, v):
        """The sentences to which the chosen letters of the original belong"""
        return list(dict.fromkeys(i for x in self.parts_of(v) for i in x["ids"]))
    def part_of(self, v):
        """What is chosen on the page a sheet shows: its letters and sentences on the left, [(sentence, words)] on the right"""
        if v is self.right: return dict(words=match.chosen(v, {s["id"]: pages.plain(s["parts"]) for s in match.sentences(self.content)}))
        L, K = v.letters(), v.taken(); S = set(K); N = {i: sum(x[0] in S for x in X) for i, X in match.owned(v).items()}; N = {i: n for i, n in N.items() if n}
        return dict(letters=[(L[k][2], (v.n, L[k][3])) for k in K], rects=list(match.lines((L[k][3], L[k][0]) for k in K if not L[k][2].isspace()).values()), ids=[i for i, n in N.items() if n > 2 or len(N) == 1])
    def parts_of(self, v):
        """The same for all pages the choice runs over, in order"""
        return [x for _, x in sorted({**v.kept, **({v.n: self.part_of(v)} if v.range else {})}.items())]
    def word_menu(self, m, s, words, people, v=None):
        """What can be done with these words of the original"""
        for x in words[:4]: m.addAction("「{word}」を術語に指定".format(word=x), lambda x=x: self.keep_word(s, [x]))
        if not words: m.addAction("術語に指定", lambda: self.keep_word(s))
        if s["kind"] != "literature": m.addAction("用語集に追加", lambda: self.add_term(s, words, v))
        for x in words[:4]: m.addAction("「{word}」の用例".format(word=x), lambda x=x: self.show_uses(x))
        for x in people: m.addAction("人名「{word}」".format(word=x), lambda x=x: work.Names(self, x).exec())
    def keep_word(self, s, words=()): work.KeepWord(self, self.words_of(s), *words[:1]).exec()
    def show_uses(self, word=""):
        if not getattr(self, "uses", None): self.uses = uses.Uses(self)
        self.uses.ask(word); self.uses.show(); self.uses.raise_(); self.uses.activateWindow()
    def words_of(self, s): return list(dict.fromkeys(w for w in re.findall(r"[^\W\d_]+(?:-[^\W\d_]+)*", s["text"]) if len(w) > 3))
    def originals(self, v, at, s, o):
        """Which word of the original is meant: the one under the mouse, the chosen ones, or the one the glossary gives for the chosen Japanese"""
        L = v.letters(); text = (self.words_left(v)[0] if v is self.left else self.words_right(v)[0] if v.kept else "".join(L[k][2] for k in v.taken())).strip() if v.some else v.word(at) if at else ""; text = " ".join(text.split())
        if not text or len(text) > 60: return []
        if not re.search(r"[ぁ-んァ-ヶ一-龥]", text): return [text] if keep.find(s["text"], keep.pattern([text], self.paper.store.lang)) or text in s["text"] else []
        if not v.some:  # the PDF of the page gives some letters twice
            k = v.nearest(at); once = lambda t: re.sub(r"(.)\1+", r"\1", t); near = lambda b: once("".join(c[2] for c in L[max(0, k - len(b) - 2):k + len(b) + 3] if not c[2].isspace())); return [a for a, b in ((o["draft"] or {}).get("terms") or {}).items() if once(b) in near(b)]
        return [a for a, b in ((o["draft"] or {}).get("terms") or {}).items() if b in text or text in b]
    def add_term(self, s, words=(), v=None, ja=""):
        """The word under the mouse or the chosen ones are already filled in, on whichever side they are"""
        if v is self.right and v.some: ja = self.words_right(v)[0].strip()
        work.Term(self, s, self.words_of(s), words[0] if words else "", ja if len(ja) < 40 else "").exec()
    def named(self, v, at, s):
        """The person under the mouse, in the original or in katakana; else those of the sentence"""
        P = self.paper; got = P.store.named(s["text"]); word = at and v.word(at) or ""; spell = P.store.persons()[0]
        return [w for w in got if word and (any(x in word for x in w.split()) or spell.get(w) and spell[w] in word)] or got[:3]
    def copy(self):
        """The words chosen with the mouse, or the marked sentence, with the number of the page as it is printed"""
        P = self.paper; v = self.last or self.right
        if v.some: text, ids = (self.words_left if v is self.left else self.words_right)(v)
        elif self.on: s = P.by[self.on]; text, ids = s["text"] if v is self.left else P.said(s), [self.on]
        else: return
        made = v is self.right and any(P.shown(P.by[i])[0] == "draft" for i in ids)  # so that a draft is not quoted as if it were one's own
        n = sorted({*v.kept, *[self.n] * bool(v.range)}) if v is self.left and v.some else sorted({p for i in ids for p in P.by[i]["pages"]}) or [self.n]
        QApplication.clipboard().setText(f"{text.strip()}（{P.place([n[0], n[-1]] if len(n) > 1 else n)}{'、' + 'PLaMo翻訳' if made else ''}）")
    def where_to(self, end, kinds):
        """Asks where the file is to go -> (path, kind); the folder is remembered"""
        name = " ".join(self.called).strip(); there = self.places.get("out", ""); there = there if os.path.isdir(there) else QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
        path, kind = QFileDialog.getSaveFileName(self, "書き出す", os.path.join(there, re.sub(r'[\\/:*?"<>|…\s]+', " ", name)[:90].strip(" .") + end), kinds)
        if path: self.places["out"] = os.path.dirname(path)
        return path, kind
    def write_epub(self):
        """The translation as an EPUB, which is then shown in its folder: it is to be read on another device"""
        path, _ = self.where_to(".epub", "EPUB (*.epub)")
        if not path: return
        QApplication.setOverrideCursor(Qt.WaitCursor)  # a whole book takes some seconds
        try: epub_out.save(self.paper, path, author=re.sub(r"\s*\b\d{4}[a-z]?$", "", self.called[0]), title=self.called[1])
        except OSError: failed = True
        else: failed = False
        finally: QApplication.restoreOverrideCursor()
        if failed: QMessageBox.warning(self, "書き出す", "保存できません。ほかのソフトで開いていれば閉じてください。"); return
        show_in_folder(path)
    def write_word(self):
        """The paper as a Word document, which is then opened"""
        alone, both = "訳文のみ" + " (*.docx)", "原文と訳文" + " (*.docx)"; path, kind = self.where_to(".docx", alone + ";;" + both)
        if not path: return
        try: export.Export(self.paper, kind == both).save(path, " ".join(self.called).strip())
        except OSError: QMessageBox.warning(self, "書き出す", "保存できません。Wordで開いていれば閉じてください。"); return
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))
    def words_left(self, v): return self.joined([x for p in self.parts_of(v) for x in p["letters"]]), []
    def joined(self, L):
        """L: [(letter, line)] -> the text, a word divided at the end of a line in one"""
        out, line = "", None
        for c, k in L:
            if k != line and c.isspace(): continue
            if line is not None and k != line:
                out = out.rstrip(); out = out[:-1] if out[-1:] in "-\u00ad" and len(out) > 1 and out[-2].isalpha() and c.islower() else out + " "
            out += c; line = k
        return out
    def words_right(self, v):
        """The PDF of the page gives some letters twice and note numbers in between: what was chosen is looked up in the sentence itself."""
        L = [x for p in self.parts_of(v) for x in p["words"]]; return "".join(t + (" " if t[-1:].isascii() else "") for _, t in L), list(dict.fromkeys(i for i, _ in L))
