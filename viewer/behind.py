"""The window is closed while something is being translated or read: the program goes on out of sight, and ends when that is done.
It shows itself by its icon at the clock. Every sentence and every page is kept as it comes, so nothing is lost if the computer is shut down meanwhile."""
import time
import pages
from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QApplication, QDialog, QMenu, QSystemTrayIcon

class Behind(QObject):
    STILL = 600  # seconds without anything new: PLaMo or Surya does not answer, and nobody is there to see it
    def __init__(self, window):
        super().__init__(window); self.w, self.may, self.on, self.off, self.icon = window, False, False, False, None  # may: only the program itself stays, not a window made for a check; off: the computer is shut down
        self.watch = QTimer(self, interval=1000, timeout=self.look)
    def busy(self):
        w = self.w; return bool(w.letters.running or w.mend.busy() or w.mend.stale or w.work.left() or w.work.worker.owed)
    def begin(self):
        """-> True if there is something to go on with"""
        if self.on or self.off or not self.may or not self.busy(): return False
        w = self.w; self.on = True; self.seen, self.since = None, time.monotonic(); QApplication.setQuitOnLastWindowClosed(False)
        for d in w.findChildren(QDialog): d.hide()
        w.hide(); self.icon = self.icon or self.sign(); self.icon.show(); self.watch.start(); self.look(); return True
    def sign(self):
        i = QSystemTrayIcon(QApplication.windowIcon(), self); self.menu = QMenu(); self.menu.addAction("開く", self.back); self.menu.addAction("停止して終了", self.finish); i.setContextMenu(self.menu)
        i.activated.connect(lambda why: why == QSystemTrayIcon.Trigger and self.back()); return i
    def back(self): self.w.door.show("")
    def look(self):
        w = self.w; now = w.work.left(), len(w.work.worker.owed), w.letters.done, len(w.mend.asked)
        if now != self.seen: self.seen, self.since = now, time.monotonic()
        text = w.letters.text() or w.work.tell(); self.icon.setToolTip(pages.where.NAME + ("　" + text if text else ""))
        if not self.busy() or time.monotonic() - self.since > self.STILL: self.finish()
    def end(self):
        """The window is there again"""
        if self.on: self.on = False; self.watch.stop(); self.icon.hide(); QApplication.setQuitOnLastWindowClosed(True); self.w.work.settle.start()
    def finish(self):
        self.watch.stop(); self.icon.hide(); self.w.work.stop(); self.w.close(); QApplication.quit()
    def shut_down(self, *_): self.off = True; QTimer.singleShot(120000, self, lambda: setattr(self, "off", False))  # asked by Windows: nothing holds it up; it may be called off
