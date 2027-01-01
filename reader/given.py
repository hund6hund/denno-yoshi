"""What the reader has said of a paper as a whole: in which language it is written. Kept in given.json beside doc.json, so that it stays when the paper is read anew.
Where nothing was said the language is the one that was found."""
import json, os
import disk

def said(folder):
    try:
        with open(os.path.join(folder, "given.json"), encoding="utf-8") as f:
            d = json.load(f); return d if isinstance(d, dict) else {}
    except (OSError, ValueError): return {}
def stamp(folder):
    """When the corrections were written, and what Surya read"""
    return [os.stat(f).st_mtime_ns if os.path.exists(f) else 0 for f in (os.path.join(folder, n) for n in ("edits.json", "reading.json"))]
def onto(doc, folder):
    """doc.json with what was said"""
    d = said(folder)
    if d.get("language"): doc["language"], doc["language_by"] = d["language"], "hand"
    return doc
def say(folder, **what):
    """what: language= -> also in doc.json as it is now"""
    f = os.path.join(folder, "doc.json")
    with disk.alone(f):  # a correction may be writing it at this moment
        with open(f, encoding="utf-8") as h: doc = json.load(h)
        t = os.stat(f).st_mtime_ns; disk.write(os.path.join(folder, "given.json"), json.dumps({**said(folder), **what}, ensure_ascii=False))
        if "language" in what and doc["language"] != what["language"] and os.path.exists(g := os.path.join(folder, "found.json")): os.remove(g)  # the persons were looked for in the other language: this is done again
        disk.write(f, json.dumps(onto(doc, folder), ensure_ascii=False)); os.utime(f, ns=(t + 10**7, t + 10**7))  # another file, but no newer reading: a correction that is not in it yet must still be seen to be newer (mend.py, catch_up)
def put(doc, folder, was):
    """doc.json after the paper was read. was: what stamp() said when the reading began. If something was corrected since then, by another program, this reading is not the last word"""
    f = os.path.join(folder, "doc.json"); os.makedirs(folder, exist_ok=True)
    with disk.alone(f):
        onto(doc, folder); now = stamp(folder); newest = max(now)
        if now != was and os.path.exists(f) and os.stat(f).st_mtime_ns > newest: return  # it was read with that already
        disk.write(f, json.dumps(doc, ensure_ascii=False))
        if now != was: os.utime(f, ns=(newest - 10**7,) * 2)  # older than the correction: so it is read again

