"""Candidates for the list of persons, found once for every German or English paper by ../ner/find.py, a program of its own that ends when it is done."""
import os
from PySide6.QtCore import QObject, QProcess, QTimer, Signal
import pages, reread, translate
NER = os.path.join(pages.ROOT, "ner"); REAL = pages.READER; MADE = 3  # as in find.py

class Finder(QObject):
    said, done = Signal(str), Signal(str)
    COMMAND = [os.path.join(NER, ".venv", "Scripts", "python.exe"), "-X", "utf8", os.path.join(NER, "find.py")]
    def __init__(self, window): super().__init__(window); self.w, self.p, self.soon = window, None, QTimer(self, singleShot=True, interval=3000, timeout=self.start)
    def look(self): self.soon.start()  # the page comes first
    def start(self):
        P = self.w.paper
        had = translate.read(os.path.join(P.folder, "found.json"))
        if P.doc["language"] not in ("de", "en") or not os.path.exists(self.COMMAND[0]) or had.get("sha256") == P.doc["sha256"] and had.get("made") == MADE: return
        if self.COMMAND is Finder.COMMAND and pages.READER != REAL: return  # a copy for a trial
        if self.p or self.w.letters.running or reread.free_memory() < 2: return self.soon.start(60000)
        self.p = QProcess(self); self.folder = P.folder; self.p.finished.connect(self.over); self.p.errorOccurred.connect(lambda e: self.over() if e == QProcess.FailedToStart else None)
        self.p.setStandardOutputFile(QProcess.nullDevice()); self.p.setStandardErrorFile(QProcess.nullDevice()); self.p.start(self.COMMAND[0], [*self.COMMAND[1:], P.folder]); self.w.naming.show()
    def over(self, *_):
        if not self.p: return
        self.p.deleteLater(); self.p = None; self.w.naming.hide(); P = self.w.paper
        if P.folder != self.folder: return self.look()
        self.w.words_changed()  # who is meant by a first name
        if n := len(P.store.candidates()): self.said.emit("人名の候補：{n}".format(n=n))
        self.done.emit(self.folder)
    def close(self):
        self.soon.stop()
        if self.p: p, self.p = self.p, None; p.kill(); p.waitForFinished(3000)
