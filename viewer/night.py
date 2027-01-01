"""Night: the window and both pages dark. By day everything is left to Windows."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPalette
from PySide6.QtWidgets import QApplication
on = False
INK, PAPER, WINDOW, FIELD = "#d2cec6", "#1c1c1c", "#2b2b2b", "#202020"  # neither pure white nor pure black: white letters on black seem to glow

def colour(day, dark): return QColor(dark if on else day)
def ink(): return INK if on else "#000"
def link(to, t): return f'<a href="{to}" style="color:{ink()}; text-decoration:none">{t}</a>'  # t: HTML; it looks like the text around it
def pale(): return 142 if on else 90  # the grey of what is not translated yet; at night tint() makes it darker again
def tint(p, thin=True):
    """The picture of a page: black becomes the light letters, white the dark paper, everything between lies between.
    thin: letters of a font. Their strokes are often finer than a pixel, so they are grey, and grey sinks into dark paper: it is drawn nearer to the letters. A scan is bold enough."""
    if on:
        if thin: p.gamma_with(1.8)
        p.tint_with(int(INK[1:], 16), int(PAPER[1:], 16))
    return p
_bolder = None
def letters(data, w, h):
    """The picture jtypeset makes of some letters, on nothing. At night their fine strokes, which cover a pixel only in part, are drawn nearer to full, as tint() does on a page."""
    if on:
        global _bolder
        import numpy as np
        if _bolder is None: _bolder = (255 * (np.arange(256) / 255) ** (1 / 1.8) + .5).astype(np.uint8)
        a = np.frombuffer(data, np.uint8).reshape(-1, 4).copy(); a[:, 3] = _bolder[a[:, 3]]; data = a.tobytes()
    return QImage(data, w, h, w * 4, QImage.Format_ARGB32)
def set(yes):
    global on
    on = yes; app = QApplication.instance(); app.styleHints().setColorScheme(Qt.ColorScheme.Dark if yes else Qt.ColorScheme.Unknown)
    app.setStyle("Fusion" if yes else "windowsvista")  # the style of Windows we use by day cannot be dark
    if not yes: return app.setPalette(QPalette())
    c = QPalette(); R = QPalette
    for role, x in ((R.Window, WINDOW), (R.WindowText, INK), (R.Base, FIELD), (R.AlternateBase, WINDOW), (R.Text, INK), (R.Button, "#353535"), (R.ButtonText, INK), (R.ToolTipBase, WINDOW), (R.ToolTipText, INK), (R.BrightText, "#ffffff"), (R.PlaceholderText, "#8c8a86"),
        (R.Light, "#4a4a4a"), (R.Midlight, "#404040"), (R.Mid, "#262626"), (R.Dark, "#1a1a1a"), (R.Shadow, "#101010"), (R.Highlight, "#2f5573"), (R.HighlightedText, "#f0eee9"), (R.Accent, "#4f86b0"), (R.Link, "#8ab8dc"), (R.LinkVisited, "#8ab8dc")): c.setColor(role, QColor(x))
    for role in (R.WindowText, R.Text, R.ButtonText): c.setColor(R.Disabled, role, QColor("#77746f"))
    app.setPalette(c)
