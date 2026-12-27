"""python have.py REQUIREMENTS   - ends with 0 if every part named there is installed already in just that version. pip would fetch the models of a language once more, a gigabyte."""
import re, sys
from importlib.metadata import PackageNotFoundError, version
def there(line):
    m = re.match(r"([\w.-]+)==([\w.]+)\s*$", line.strip()) or re.search(r"/([\w.]+)-(\d[\w.]*)-py\w*-\w+-\w+\.whl$", line.strip())
    if not m: return not line.strip() or line.lstrip().startswith("#")  # a line it does not know: pip had better look
    try: return version(m[1]) == m[2]
    except PackageNotFoundError: return False
if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as f: sys.exit(not all(map(there, f)))
