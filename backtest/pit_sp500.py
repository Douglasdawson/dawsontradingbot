"""Point-in-time S&P 500 membership (Wikipedia, untrusted text; see docs/universo-sin-sesgo.md).

    mkdir wiki && curl -A research-script -o wiki/sp500.wikitext "https://en.wikipedia.org/w/index.php?title=List_of_S%26P_500_companies&action=raw"
    curl -A research-script -o wiki/hist500.wikitext "https://en.wikipedia.org/w/index.php?title=Historical_components_of_the_S%26P_500&action=raw"
    python3 -I backtest/pit_sp500.py        # writes pit500.json in the current directory
"""
# Point-in-time S&P 500 membership rebuilt backwards from today's list by undoing the dated additions/removals (Wikipedia, untrusted text).
import re, json, datetime, collections
W = "wiki/"
m = open(W + "sp500.wikitext", encoding="utf-8").read()
h = open(W + "hist500.wikitext", encoding="utf-8").read()
i = m.find("{|"); tbl = m[i:m.find("\n|}", i)]
current = set(re.findall(r"\{\{(?:Nyse|Nasdaq|Cboe|Amex)Symbol\|([A-Za-z.\-]+)\}\}", tbl))
print("current tickers parsed:", len(current))

def clean(s):
    s = re.sub(r"<ref.*?</ref>|<ref[^>]*/>", "", s, flags=re.S)
    s = re.sub(r"\{\{[^}]*\}\}", "", s)
    s = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", s)
    return s.strip()

j = h.find('id="changes"'); k = h.find("\n|}", j)
blocks = h[j:k].split("\n|-")[3:]          # first three: table header rows
changes = []
for b in blocks:
    cells = [clean(c.lstrip("| ")) for c in re.split(r"\n\|(?!-)|\|\|", b.strip("\n").lstrip("| "))]
    if len(cells) < 5:
        continue
    try:
        d = datetime.datetime.strptime(cells[0], "%B %d, %Y").date()
    except ValueError:
        continue
    changes.append((d, cells[1], cells[3]))     # date, added ticker, removed ticker
changes.sort(reverse=True)
print("changes parsed:", len(changes), "from", changes[-1][0], "to", changes[0][0])
by_year = collections.Counter(c[0].year for c in changes); print(dict(sorted(by_year.items())))

members = set(current); snap = {}
pending = list(changes)
for year in range(2026, 2015, -1):
    cut = datetime.date(year, 1, 1)
    while pending and pending[0][0] >= cut:      # undo every change effective on/after the cut
        d, add, rem = pending.pop(0)
        if add: members.discard(add)
        if rem: members.add(rem)
    snap[year] = sorted(members)
for y in sorted(snap): print(y, "members at Jan 1:", len(snap[y]))
ever = set().union(*snap.values()) | current
gone = sorted(ever - current)
print("tickers in the index at some Jan 1 2016-2026 but not today:", len(gone))
json.dump({"snap": {str(y): v for y, v in snap.items()}, "gone": gone, "changes": [(str(d), a, r) for d, a, r in changes]}, open("pit500.json", "w"))
