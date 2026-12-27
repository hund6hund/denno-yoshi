"""python zotero/build.py   - packs the button for Zotero into taiyaku-reader.xpi, with this folder's place and the icon of 余師 (viewer/yoshi.ico) put into it"""
import json, os, struct, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); HOME = os.path.dirname(os.path.dirname(HERE)); OUT = os.path.join(HERE, "taiyaku-reader.xpi")
def icons():
    """{size: PNG}, as they lie in the .ico"""
    b = open(os.path.join(HOME, "viewer", "yoshi.ico"), "rb").read(); L = [struct.unpack_from("<BBBBHHII", b, 6 + 16 * i) for i in range(struct.unpack_from("<H", b, 4)[0])]
    return {e[0] or 256: b[e[7]:e[7] + e[6]] for e in L}
def pack(out, home):
    assert not set(home) & set(' &^%!"'), "start-*.cmd is started without quotes"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name in ("manifest.json", "bootstrap.js", "locale/ja-JP/taiyaku-reader.ftl"):
            z.writestr(name, open(os.path.join(HERE, name), encoding="utf-8").read().replace('"@HOME@"', json.dumps(home)))
        have = icons()
        for size, name in json.load(open(os.path.join(HERE, "manifest.json"), encoding="utf-8"))["icons"].items(): z.writestr(name, have[int(size)])
if __name__ == "__main__": pack(OUT, HOME); print(OUT)
