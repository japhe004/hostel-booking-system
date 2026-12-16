"""Find every template tag/expression split across a newline in all templates."""
import re, os, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")
pat_var = re.compile(r"\{\{[^{}]*\}\}", re.S)
pat_tag = re.compile(r"\{%.*?%\}", re.S)

for dirpath, _, files in os.walk(root):
    for fn in files:
        if not fn.endswith(".html"):
            continue
        path = os.path.join(dirpath, fn)
        src = open(path, encoding="utf-8").read()
        line_starts = [0] + [m.start() + 1 for m in re.finditer(r"\n", src)]
        def lineno(pos):
            lo, hi = 0, len(line_starts) - 1
            while lo < hi:
                mid = (lo + hi + 1) // 2
                if line_starts[mid] <= pos:
                    lo = mid
                else:
                    hi = mid - 1
            return lo + 1
        for label, pat in (("VAR", pat_var), ("TAG", pat_tag)):
            for m in pat.finditer(src):
                text = m.group(0)
                if "\n" in text:
                    print(f"{label} {os.path.relpath(path, root)}:{lineno(m.start())} -> {text[:90]!r}")
