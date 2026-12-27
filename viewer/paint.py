"""The picture of a page of the original. PDFium draws it (QtPdf) on a thread of its own, so the window never waits for it. Letters and places come from MuPDF as before: only what is seen is made here.
Without QtPdf, or if it cannot open the file, MuPDF draws the page on the window's thread."""
import pymupdf
from PySide6.QtCore import QObject, QSize, Signal
from PySide6.QtGui import QImage, QPainter, QPixmap
import night
try: from PySide6.QtPdf import QPdfDocument, QPdfDocumentRenderOptions, QPdfPageRenderer
except ImportError: QPdfDocument = None

def is_scan(page): return any((b := pymupdf.Rect(i["bbox"])).width * b.height > page.rect.width * page.rect.height / 2 for i in page.get_image_info())
def tinted(p, page): p = night.tint(p, not (night.on and is_scan(page))); return QPixmap.fromImage(QImage(p.samples_mv, p.width, p.height, p.stride, QImage.Format_RGB888))
def picture(page, k): return tinted(page.get_pixmap(matrix=pymupdf.Matrix(k, k), alpha=False), page)
def size(page, k): r = (page.rect * pymupdf.Matrix(k, k)).irect; return QSize(r.width, r.height)
def blank(page, k): p = QPixmap(size(page, k)); p.fill(night.colour("#fff", night.PAPER)); return p

class Painter(QObject):
    """One page at a time; the one being looked at goes before those made ready. key: (page, size, night)"""
    drawn = Signal(object, object)  # key, picture
    def __init__(self, parent=None):
        super().__init__(parent); self.todo, self.at, self.able = [], None, False
        if not QPdfDocument: return
        self.doc, self.by, self.how = QPdfDocument(self), QPdfPageRenderer(self), QPdfDocumentRenderOptions(); self.how.setRenderFlags(QPdfDocumentRenderOptions.RenderFlag.Annotations)
        self.by.setRenderMode(QPdfPageRenderer.RenderMode.MultiThreaded); self.by.setDocument(self.doc); self.by.pageRendered.connect(self.done)
    def open(self, file, pages):
        self.todo, self.at = [], None
        if QPdfDocument: self.able = self.doc.load(file) == QPdfDocument.Error.None_ and self.doc.pageCount() == pages
    def ask(self, key, k, first=False):
        if self.at and self.at[1] == key: return
        had = [x for x in self.todo if x[0] == key]; self.todo = [x for x in self.todo if x[0] != key]; x = had[0] if had else (key, k); self.todo.insert(0 if first else len(self.todo), x); self.go_on()
    def go_on(self):
        if self.todo and not self.at: key, k = self.todo.pop(0); self.at = self.by.requestPage(key[0].number, size(key[0], k), self.how), key
    def done(self, n, _, image, how, i):
        if not self.at or self.at[0] != i: return  # of the paper before
        key, self.at = self.at[1], None; self.go_on()
        if key[2] == night.on: self.drawn.emit(key, self.finished(image, key[0]))
    def finished(self, image, page):
        """On white, or on the dark paper"""
        w, h = image.width(), image.height(); room = bytearray(w * h * 3) if night.on else None; out = QImage(room, w, h, w * 3, QImage.Format_RGB888) if night.on else QImage(w, h, QImage.Format_RGB32)
        out.fill(0xffffffff); p = QPainter(out); p.drawImage(0, 0, image); p.end(); return tinted(pymupdf.Pixmap(pymupdf.csRGB, w, h, bytes(room), False), page) if night.on else QPixmap.fromImage(out)
    def busy(self): return bool(self.at or self.todo)
