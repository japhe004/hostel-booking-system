"""Join template tags/expressions that are split across newlines so Django parses them.

Rewrites: newline(s)+indentation inside {{ ... }} and {% ... %} -> a single space.
Only touches the whitespace *between* the delimiters; expression content is unchanged.
"""
import os, re, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")
pats = [re.compile(r"\{\{[^{}]*\}\}", re.S), re.compile(r"\{%.*?%\}", re.S)]

fixed_total = 0
for dirpath, _, files in os.walk(root):
    for fn in files:
        if not fn.endswith(".html"):
            continue
        path = os.path.join(dirpath, fn)
        src = open(path, encoding="utf-8", newline="").read()
        out = src
        count = 0
        for pat in pats:
            def repl(m):
                global count
                text = m.group(0)
                if "\n" not in text:
                    return text
                count += 1
                return re.sub(r"\s*\n\s*", " ", text)
            out = pat.sub(repl, out)
        if count:
            open(path, "w", encoding="utf-8", newline="").write(out)
            print(f"fixed {count:2d}  {os.path.relpath(path, root)}")
            fixed_total += count
print("TOTAL FIXED:", fixed_total)
