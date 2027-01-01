"""python zotero/build.py   - packs the button for Zotero into taiyaku-reader.xpi, with this folder's place and the icon of 余師 (viewer/yoshi.ico) put into it"""
import json, os, struct, sys, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); HOME = os.path.dirname(os.path.dirname(HERE)); OUT = os.path.join(HERE, "taiyaku-reader.xpi")
def icons():
    """{size: PNG}, as they lie in the .ico"""
    b = open(os.path.join(HOME, "viewer", "yoshi.ico"), "rb").read(); L = [struct.unpack_from("<BBBBHHII", b, 6 + 16 * i) for i in range(struct.unpack_from("<H", b, 4)[0])]
    return {e[0] or 256: b[e[7]:e[7] + e[6]] for e in L}
def pack(out, home):
    own, python = os.path.join(home, "電脳余師.exe"), os.path.join(home, "viewer", ".venv", "Scripts", "pythonw.exe"); app = own if os.path.exists(own) else python if os.path.exists(os.path.join(home, "installed")) else ""  # where it was installed; the form without the .exe is opened by its Python
    assert app or not set(home) & set(' &^%!"'), "start-*.cmd is started without quotes"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name in ("manifest.json", "bootstrap.js", "locale/ja-JP/taiyaku-reader.ftl"):
            z.writestr(name, open(os.path.join(HERE, name), encoding="utf-8").read().replace('"@HOME@"', json.dumps(home)).replace('"@APP@"', json.dumps(app)))
        have = icons()
        for size, name in json.load(open(os.path.join(HERE, "manifest.json"), encoding="utf-8"))["icons"].items(): z.writestr(name, have[int(size)])
if __name__ == "__main__": out = sys.argv[1] if len(sys.argv) > 1 else OUT; pack(out, HOME); print(out)
