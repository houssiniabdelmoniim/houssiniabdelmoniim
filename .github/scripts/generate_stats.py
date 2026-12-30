"""Generates the flame streak + top languages card as a self-hosted SVG.

Run by the GitHub Action in .github/workflows/stats.yml. Uses only the
Python standard library and the GitHub GraphQL API.
"""
import datetime as dt
import html
import json
import os
import urllib.request

USER = os.environ.get("GH_USER", "houssiniabdelmoniim")
TOKEN = os.environ.get("GH_TOKEN", "")
OUT = os.environ.get("OUT_FILE", "Github code/stats-card.svg")

BG, LINE, RED, DEEP = "#0b0607", "#2c1519", "#ff2a2a", "#7f0000"
TXT, MUT, PINK = "#efe3e3", "#a08a8d", "#ffb3b3"
PALETTE = ["#ff2a2a", "#ff8a4c", "#ffc27a", "#ffb3b3", "#9f2727"]
OTHER = "#6e5a5d"
FONT = "'JetBrains Mono','Fira Code',ui-monospace,Consolas,Menlo,monospace"


# ---------------------------------------------------------------- GitHub API
def gql(query, variables=None):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables or {}}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        data = json.load(r)
    if "errors" in data:
        raise RuntimeError(json.dumps(data["errors"])[:500])
    return data["data"]


def fetch():
    info = gql(
        "query($u:String!){user(login:$u){id createdAt "
        "contributionsCollection{contributionYears}}}",
        {"u": USER},
    )["user"]
    years = info["contributionsCollection"]["contributionYears"]
    parts = []
    for y in years:
        parts.append(
            f'y{y}: contributionsCollection(from:"{y}-01-01T00:00:00Z", to:"{y}-12-31T23:59:59Z")'
            "{contributionCalendar{weeks{contributionDays{date contributionCount}}}}"
        )
    cal = gql("query($u:String!){user(login:$u){" + " ".join(parts) + "}}", {"u": USER})["user"]
    days = {}
    for y in years:
        for w in cal[f"y{y}"]["contributionCalendar"]["weeks"]:
            for d in w["contributionDays"]:
                days[d["date"]] = d["contributionCount"]
    repos = gql(
        "query($u:String!,$id:ID!){user(login:$u){repositories(first:100,"
        "ownerAffiliations:[OWNER,COLLABORATOR],isFork:false){nodes{"
        "primaryLanguage{name} defaultBranchRef{target{... on Commit{"
        "history(author:{id:$id}){totalCount}}}}}}}}",
        {"u": USER, "id": info["id"]},
    )["user"]["repositories"]["nodes"]
    langs = {}
    for r in repos:
        lang = (r.get("primaryLanguage") or {}).get("name")
        ref = r.get("defaultBranchRef") or {}
        n = ((ref.get("target") or {}).get("history") or {}).get("totalCount", 0)
        if lang and n:
            langs[lang] = langs.get(lang, 0) + n
    return {"created": info["createdAt"][:10], "days": days, "langs": langs}


# ------------------------------------------------------------------ computing
def compute(days, today=None):
    today = today or dt.datetime.now(dt.timezone.utc).date()
    items = sorted((dt.date.fromisoformat(k), v) for k, v in days.items())
    items = [(d, v) for d, v in items if d <= today]
    total = sum(v for _, v in items)
    best = (0, None, None)
    run_len, run_start, prev = 0, None, None
    runs = []
    for d, v in items:
        if v > 0:
            if run_len and prev is not None and (d - prev).days == 1:
                run_len += 1
            else:
                run_len, run_start = 1, d
            prev = d
            runs.append((run_len, run_start, d))
        else:
            run_len, prev = 0, None
    if runs:
        best = max(runs, key=lambda r: (r[0], r[2]))
    cur = (0, None, None)
    if runs and runs[-1][2] >= today - dt.timedelta(days=1):
        cur = runs[-1]
    return total, cur, best


def fmt_range(a, b, today):
    if a is None:
        return "No streak yet"
    f = lambda d: d.strftime("%b ") + str(d.day) + ("" if d.year == today.year else f", {d.year}")
    return f"{f(a)} – {f(b)}"


def lang_slices(langs):
    total = sum(langs.values())
    if not total:
        return []
    top = sorted(langs.items(), key=lambda kv: -kv[1])
    main, rest = top[:5], sum(v for _, v in top[5:])
    out = [(n, v / total * 100) for n, v in main]
    if rest:
        out.append(("Other", rest / total * 100))
    return out


# ------------------------------------------------------------------ rendering
def render(total, cur, best, created, slices, today):
    W, H = 830, 195
    esc = html.escape
    css = (
        f".n{{font:700 38px {FONT};fill:#fff}}.l{{font:700 9px {FONT};letter-spacing:2px;fill:{MUT}}}"
        f".v{{font:700 24px {FONT};fill:{TXT}}}.d{{font:10px {FONT};fill:{MUT}}}"
        f".lg{{font:12px {FONT};fill:{TXT}}}.pc{{font:700 12px {FONT};fill:{MUT}}}"
        ".fl{transform-box:fill-box;transform-origin:50% 100%;animation:fl 1.6s ease-in-out infinite}"
        "@keyframes fl{0%,100%{transform:scale(1,1) skewX(0)}33%{transform:scale(.95,1.06) skewX(2deg)}66%{transform:scale(1.04,.96) skewX(-2deg)}}"
        ".fi{transform-box:fill-box;transform-origin:50% 100%;animation:fi 1.1s ease-in-out infinite}"
        "@keyframes fi{0%,100%{transform:scale(1)}50%{transform:scale(.88,1.1)}}"
        ".gl{animation:gl 2s ease-in-out infinite}@keyframes gl{0%,100%{opacity:.25}50%{opacity:.55}}"
        "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
    )
    cx, cy, r = 520, 98, 46
    arcs, legend, start = "", "", 0.0
    for i, (name, pct) in enumerate(slices):
        color = OTHER if name == "Other" else PALETTE[i]
        ln = max(pct - 1.2, 0.5)
        a = 14 + i * 7
        css += (
            f".a{i}{{stroke-dasharray:{ln:.2f} 100;stroke-dashoffset:{-start:.2f};animation:a{i} 7s ease-out infinite}}"
            f"@keyframes a{i}{{0%{{stroke-dasharray:0 100}}{a}%,92%{{stroke-dasharray:{ln:.2f} 100}}98%,100%{{stroke-dasharray:0 100}}}}"
        )
        arcs += (
            f'<circle class="a{i}" pathLength="100" cx="{cx}" cy="{cy}" r="{r}" fill="none" '
            f'stroke="{color}" stroke-width="26" transform="rotate(-90 {cx} {cy})"/>'
        )
        start += pct
        y = 62 + i * 20
        legend += (
            f'<circle cx="608" cy="{y-4}" r="4.5" fill="{color}"/>'
            f'<text class="lg" x="622" y="{y}">{esc(name)}</text>'
            f'<text class="pc" x="800" y="{y}" text-anchor="end">{round(pct)}%</text>'
        )
    if not slices:
        legend = f'<text class="d" x="608" y="70">No commits found yet</text>'
    fp = "M0 -62 C8 -30 46 -14 46 28 C46 56 26 70 0 70 C-26 70 -46 56 -46 28 C-46 8 -34 -4 -26 -18 C-22 -2 -14 4 -8 4 C-12 -22 -8 -44 0 -62Z"
    ip = "M0 -20 C4 -4 24 4 24 32 C24 48 14 58 0 58 C-14 58 -24 48 -24 32 C-24 20 -16 14 -12 6 C-8 14 -4 16 -2 16 C-4 0 -4 -10 0 -20Z"
    since = created[:10]
    sd = dt.date.fromisoformat(since)
    since_txt = f"{sd.strftime('%b')} {sd.day}, {sd.year} – Present"
    defs = (
        f'<linearGradient id="fg" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="{RED}"/><stop offset="1" stop-color="{DEEP}"/></linearGradient>'
        '<filter id="b" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="9"/></filter>'
    )
    for gid, begin in (("lg1", "0s"), ("lg2", "-1.5s")):
        defs += (
            f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="0" x2="0" y1="0" y2="50">'
            f'<stop offset="0" stop-color="{RED}" stop-opacity="0"/><stop offset=".5" stop-color="#ff7a7a"/>'
            f'<stop offset="1" stop-color="{RED}" stop-opacity="0"/>'
            f'<animateTransform attributeName="gradientTransform" type="translate" from="0 -14" to="0 160" dur="3s" begin="{begin}" repeatCount="indefinite"/>'
            "</linearGradient>"
        )
    body = (
        f'<g transform="translate(110,98)"><ellipse class="gl" cx="0" cy="20" rx="46" ry="52" fill="{RED}" filter="url(#b)"/>'
        f'<path class="fl" d="{fp}" fill="url(#fg)"/><path class="fi" d="{ip}" fill="{PINK}" opacity=".35"/>'
        f'<text class="n" x="0" y="42" text-anchor="middle">{cur[0]}</text></g>'
        f'<text class="l" x="110" y="184" text-anchor="middle">DAY STREAK</text>'
        f'<line x1="214" y1="36" x2="214" y2="160" stroke="{LINE}" stroke-width="1.5"/>'
        f'<line x1="214" y1="36" x2="214" y2="160" stroke="url(#lg1)" stroke-width="2" stroke-linecap="round"/>'
        f'<text class="l" x="244" y="60">TOTAL CONTRIBUTIONS</text><text class="v" x="244" y="88">{total}</text>'
        f'<text class="d" x="244" y="102">{since_txt}</text>'
        f'<text class="l" x="244" y="132">LONGEST STREAK</text><text class="v" x="244" y="160">{best[0]} days</text>'
        f'<text class="d" x="244" y="174">{fmt_range(best[1], best[2], today)}</text>'
        f'<line x1="430" y1="36" x2="430" y2="160" stroke="{LINE}" stroke-width="1.5"/>'
        f'<line x1="430" y1="36" x2="430" y2="160" stroke="url(#lg2)" stroke-width="2" stroke-linecap="round"/>'
        f'<text class="l" x="608" y="38">TOP LANGUAGES</text><text class="l" x="800" y="38" text-anchor="end">BY COMMITS</text>'
        f"{arcs}{legend}"
    )
    label = f"Streak {cur[0]} days, longest {best[0]} days, {total} contributions, top languages by commits"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="{esc(label)}">'
        f"<style>{css}</style><defs>{defs}</defs>"
        f'<rect x="1" y="1" width="{W-2}" height="{H-2}" rx="14" fill="{BG}" stroke="{LINE}" stroke-width="1.5"/>{body}</svg>'
    )


def main():
    if not TOKEN:
        raise SystemExit("GH_TOKEN is missing")
    data = fetch()
    today = dt.datetime.now(dt.timezone.utc).date()
    total, cur, best = compute(data["days"], today)
    svg = render(total, cur, best, data["created"], lang_slices(data["langs"]), today)
    os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"ok: {total} contributions, streak {cur[0]}, best {best[0]}")


if __name__ == "__main__":
    main()
