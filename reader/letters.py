"""Reading the letters of a scan again with Surya, for the window: a program of its own.  letters.py FOLDER FIRST_PAGE
"stop" on stdin, or the window being gone, ends it after the page at hand; every page is kept.
One JSON line out for every step. If nobody listens any more, the paper is built with its new letters here."""
import json, os, sys, threading
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.dirname(HERE)]
import pymupdf
import extract, reread

def main(folder, first, model=reread.Surya):
    doc = json.load(open(os.path.join(folder, "doc.json"), encoding="utf-8")); pdf = pymupdf.open(doc["pdf"]); alone = []
    out = open(os.dup(1), "w", encoding="utf-8"); sys.stdout = open(os.devnull, "w")
    def say(**q):
        try: out.write(json.dumps(q, ensure_ascii=False) + "\n"); out.flush()
        except (OSError, ValueError): alone.append(1)
    def draw(n): say(done=job.done, total=job.total); return pdf[n - 1].get_pixmap(dpi=192).tobytes("png")
    job = reread.Job(draw, model)
    def listen():
        os.read(0, 9); job.stop()
    threading.Thread(target=listen, daemon=True).start()
    job.run(folder, doc["sha256"], len(pdf), first); say(end=True, done=job.done, total=job.total, error=job.error)
    if alone and job.done: extract.build(doc["pdf"], folder)
    try: out.close()
    except OSError: pass
    os._exit(0)  # the listener may still be waiting

if __name__ == "__main__": main(sys.argv[1], int(sys.argv[2]))
