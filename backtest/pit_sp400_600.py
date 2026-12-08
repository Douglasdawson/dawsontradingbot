"""Point-in-time S&P 400 and S&P 600 membership, same method as pit_sp500.py (see docs/universo-sin-sesgo.md).

    mkdir wiki400 && for t in "Historical_components_of_the_S%26P_400:hist400" "List_of_S%26P_400_companies:cur400" "List_of_S%26P_600_companies:cur600"; do
      curl -A research-script -o "wiki400/${t##*:}.wikitext" "https://en.wikipedia.org/w/index.php?title=${t%%:*}&action=raw"; done
    python3 -I backtest/pit_sp400_600.py      # writes pit_400_600.json in the current directory
"""
import re, json, datetime, collections, sys
def clean(s):
    s = re.sub(r"<ref.*?</ref>|<ref[^>]*/>", "", s, flags=re.S)
    s = re.sub(r"\{\{[^}]*\}\}", "", s)
    s = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", s)
    return s.strip()
def changes_of(t):
    j = t.find('id="changes"'); k = t.find("\n|}", j)
    out = []
    for b in t[j:k].split("\n|-")[3:]:
        cells = [clean(c.lstrip("| ")) for c in re.split(r"\n\|(?!-)|\|\|", b.strip("\n").lstrip("| "))]
        if len(cells) < 5: continue
        try: d = datetime.datetime.strptime(cells[0], "%B %d, %Y").date()
        except ValueError: continue
        out.append((d, cells[1], cells[3]))
    return sorted(out, reverse=True)
def current_of(t):
    j = t.find('id="changes"')
    head = t[:j] if j > 0 else t
    return set(re.findall(r"\{\{(?:Nyse|Nasdaq|Cboe|Amex)Symbol\|([A-Za-z.\-]+)\}\}", head))
def snaps(current, changes):
    members, pending, snap = set(current), list(changes), {}
    for y in range(2026, 2015, -1):
        cut = datetime.date(y, 1, 1)
        while pending and pending[0][0] >= cut:
            d, a, r = pending.pop(0)
            if a: members.discard(a)
            if r: members.add(r)
        snap[y] = sorted(members)
    return snap
res = {}
for name, cur, hist in (("S&P 400", "wiki400/cur400.wikitext", "wiki400/hist400.wikitext"), ("S&P 600", "wiki400/cur600.wikitext", "wiki400/cur600.wikitext")):
    ct = open(cur, encoding="utf-8").read(); ht = open(hist, encoding="utf-8").read()
    c, ch = current_of(ct), changes_of(ht)
    sn = snaps(c, ch)
    since16 = [x for x in ch if x[0].year >= 2016]
    ever = set().union(*sn.values()); gone = sorted(ever - c)
    print(name, "current", len(c), "changes", len(ch), "since 2016:", len(since16), "| members Jan 1:", {y: len(sn[y]) for y in (2016, 2019, 2022, 2025)}, "| left since:", len(gone))
    res[name] = {"snap": {str(y): v for y, v in sn.items()}, "gone": gone}
json.dump(res, open("pit_400_600.json", "w"))
