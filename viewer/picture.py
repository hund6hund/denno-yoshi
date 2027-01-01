"""The pictures of the original, as they stand on its page. What is in them is shown and never translated."""
import pymupdf
LEAST, LEAST_EPUB = 90, 60  # smaller ones are signs of the publisher and ornaments

def on(page, epub=False):
    """[(x0, y0, x1, y1)] from above; none on a scan, which is one picture from edge to edge: where a figure stands on it is not known"""
    area = abs(page.rect.get_area()); L = [pymupdf.Rect(i["bbox"]) & page.rect for i in page.get_image_info()]
    if any(r.get_area() > .7 * area for r in L) and not epub: return []
    out = []
    for r in L:  # one picture is often kept in strips
        while near := [q for q in out if q.intersects(r + (-2, -2, 2, 2))]: [out.remove(q) for q in near]; [r := r | q for q in near]
        out.append(r)
    least = LEAST_EPUB if epub else LEAST; return sorted((tuple(round(v, 1) for v in r) for r in out if r.width >= least and r.height >= least), key=lambda r: (r[1], r[0]))

def drawn(g, wide):
    """A picture, so many pixels wide. g: pdf, page, rect"""
    with pymupdf.open(g["pdf"]) as d: r = pymupdf.Rect(g["rect"]); return d[g["page"] - 1].get_pixmap(matrix=pymupdf.Matrix(*[max(.1, min(8, wide / r.width))] * 2), clip=r, alpha=False)

def put(pdf, places):
    """The pictures at their places on a page that was set with room for them. places: [dict(pdf, page, rect, x, y, w, h)]"""
    d = pymupdf.open("pdf", pdf)
    for g in places: r = (g["x"], g["y"], g["x"] + g["w"], g["y"] + g["h"]); d[0].insert_image(r, pixmap=drawn(g, g["w"] * 3))
    return d.tobytes()
