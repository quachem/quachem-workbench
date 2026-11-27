"""Scan files for any 8-character piece of the Lambda key; redact matches. Prints counts only."""
import os, sys
k = open(os.path.expanduser("~/.config/qcw/lambda-api-key"), encoding="utf-8").read().strip()
pieces = {k[i:i+8] for i in range(len(k) - 7)}
for root in sys.argv[1:]:
    for dp, _, fs in os.walk(root):
        for f in fs:
            p = os.path.join(dp, f)
            t = open(p, encoding="utf-8", errors="surrogateescape").read()
            hits = [x for x in pieces if x in t]
            if hits:
                t2 = t.replace(k, "[REDACTED]")
                for x in hits: t2 = t2.replace(x, "[REDACTED]")
                open(p, "w", encoding="utf-8", errors="surrogateescape").write(t2)
            print(len(hits), p)
