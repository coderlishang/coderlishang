#!/usr/bin/env python3
"""生成仿 github-readme-stats 渐变风格的汇总卡片（含私有仓库贡献）。

输出三个 SVG：
  stats-year.svg     今年汇总统计卡（本年度提交，含私有仓库）
  stats-lifetime.svg 历史汇总统计卡（注册至今累计，含私有仓库）
  langs.svg          语言占比卡（含私有仓库）
"""
import json
import math
import os
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone

API = "https://api.github.com/graphql"
TOKEN = os.environ.get("METRICS_TOKEN")
USER = "coderlishang"

# ---------------------------------------------------------------- GraphQL ----

def gql(query, variables):
    body = json.dumps({"query": query, "variables": variables}).encode()
    req = urllib.request.Request(
        API,
        data=body,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "stats-cards-action",
        },
        method="POST",
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.load(r)
            break
        except Exception:
            if attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))
    if data.get("errors"):
        raise RuntimeError(f"GraphQL error: {data['errors']}")
    return data["data"]

MAIN_QUERY = """
query($login: String!, $from: DateTime!) {
  user(login: $login) {
    createdAt
    followers { totalCount }
    repositoriesContributedTo(first: 1, contributionTypes: [COMMIT, ISSUE, PULL_REQUEST, REPOSITORY]) { totalCount }
    pullRequests(first: 1) { totalCount }
    issues(first: 1) { totalCount }
    repositories(ownerAffiliations: OWNER, isFork: false, first: 100) {
      totalCount
      nodes {
        stargazerCount
        isPrivate
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
    year: contributionsCollection(from: $from) {
      totalCommitContributions
      restrictedContributionsCount
      totalPullRequestReviewContributions
    }
  }
}
"""

WINDOW_QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    c: contributionsCollection(from: $from, to: $to) {
      totalCommitContributions
      restrictedContributionsCount
      totalPullRequestReviewContributions
    }
  }
}
"""

# ---------------------------------------------------------------- fetch ------

def parse_dt(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def fetch_all():
    if not TOKEN:
        sys.exit("METRICS_TOKEN is not set")
    year_start = datetime(now.year, 1, 1, tzinfo=timezone.utc).isoformat()
    data = gql(MAIN_QUERY, {"login": USER, "from": year_start})["user"]

    # 注册至今的累计提交（contributionsCollection 单窗口最长一年，需按窗口累加）
    cur, end = parse_dt(data["createdAt"]), datetime.now(timezone.utc)
    lifetime_commits = lifetime_reviews = 0
    while cur < end:
        nxt = min(cur + timedelta(days=365), end)
        win = gql(WINDOW_QUERY, {"login": USER, "from": cur.isoformat(), "to": nxt.isoformat()})
        c = win["user"]["c"]
        lifetime_commits += c["totalCommitContributions"] + (c.get("restrictedContributionsCount") or 0)
        lifetime_reviews += c["totalPullRequestReviewContributions"]
        cur = nxt

    year = data["year"]
    stars = sum(r["stargazerCount"] for r in data["repositories"]["nodes"])

    langs = {}
    for repo in data["repositories"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            langs[name] = langs.get(name, 0) + edge["size"]
            if edge["node"].get("color"):
                langs.setdefault("_colors", {})[name] = edge["node"]["color"]
    colors = langs.pop("_colors", {})

    return {
        "year_commits": year["totalCommitContributions"] + (year.get("restrictedContributionsCount") or 0),
        "year_reviews": year["totalPullRequestReviewContributions"],
        "lifetime_commits": lifetime_commits,
        "lifetime_reviews": lifetime_reviews,
        "stars": stars,
        "prs": data["pullRequests"]["totalCount"],
        "issues": data["issues"]["totalCount"],
        "contribs": data["repositoriesContributedTo"]["totalCount"],
        "followers": data["followers"]["totalCount"],
        "langs": sorted(langs.items(), key=lambda kv: -kv[1])[:8],
        "colors": colors,
    }

# ---------------------------------------------------------------- style ------

OCTICONS = {
    "star": "M8 .25a.75.75 0 0 1 .673.418l1.882 3.815 4.21.612a.75.75 0 0 1 .416 1.279l-3.046 2.97.719 4.192a.751.751 0 0 1-1.088.791L8 12.347l-3.766 1.98a.75.75 0 0 1-1.088-.79l.72-4.194L.818 6.374a.75.75 0 0 1 .416-1.28l4.21-.611L7.327.668A.75.75 0 0 1 8 .25Zm0 2.445L6.615 5.5a.75.75 0 0 1-.564.41l-3.097.45 2.24 2.184a.75.75 0 0 1 .216.664l-.528 3.084 2.769-1.456a.75.75 0 0 1 .698 0l2.77 1.456-.53-3.084a.75.75 0 0 1 .216-.664l2.24-2.183-3.096-.45a.75.75 0 0 1-.564-.41L8 2.694Z",
    "clock": "m.427 1.927 1.215 1.215a8.002 8.002 0 1 1-1.6 5.685.75.75 0 1 1 1.493-.154 6.5 6.5 0 1 0 1.18-4.458l1.358 1.358A.25.25 0 0 1 3.896 6H.25A.25.25 0 0 1 0 5.75V2.104a.25.25 0 0 1 .427-.177ZM7.75 4a.75.75 0 0 1 .75.75v2.992l2.028.812a.75.75 0 0 1-.557 1.392l-2.5-1A.751.751 0 0 1 7 8.25v-3.5A.75.75 0 0 1 7.75 4Z",
    "pr": "M1.5 3.25a2.25 2.25 0 1 1 3 2.122v5.256a2.251 2.251 0 1 1-1.5 0V5.372A2.25 2.25 0 0 1 1.5 3.25Zm5.677-.177L9.573.677A.25.25 0 0 1 10 .854V2.5h1A2.5 2.5 0 0 1 13.5 5v5.628a2.251 2.251 0 1 1-1.5 0V5a1 1 0 0 0-1-1h-1v1.646a.25.25 0 0 1-.427.177L7.177 3.427a.25.25 0 0 1 0-.354ZM3.75 2.5a.75.75 0 1 0 0 1.5.75.75 0 0 0 0-1.5Zm0 9.5a.75.75 0 1 0 0 1.5.75.75 0 0 0 0-1.5Zm8.25.75a.75.75 0 1 0 1.5 0 .75.75 0 0 0-1.5 0Z",
    "issue": "M8 9.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3Z",
    "contribs": "M1.75 0h12.5C15.216 0 16 .784 16 1.75v12.5A1.75 1.75 0 0 1 14.25 16H1.75A1.75 1.75 0 0 1 0 14.25V1.75C0 .784.784 0 1.75 0ZM1.5 1.75v12.5c0 .138.112.25.25.25h12.5a.25.25 0 0 0 .25-.25V1.75a.25.25 0 0 0-.25-.25H1.75a.25.25 0 0 0-.25.25ZM11.75 3a.75.75 0 0 1 .75.75v7.5a.75.75 0 0 1-1.5 0v-7.5a.75.75 0 0 1 .75-.75Zm-8.25.75a.75.75 0 0 1 1.5 0v5.5a.75.75 0 0 1-1.5 0ZM8 3a.75.75 0 0 1 .75.75v3.5a.75.75 0 0 1-1.5 0v-3.5A.75.75 0 0 1 8 3Z",
}
TEXT = "#334155"
ICON = "#24292f"
RING = "#434343"

STATS_GRAD = ["EC6C6C", "FFD479", "FFFC79", "73FA79"]
LANGS_GRAD = ["73FA79", "73DFFF", "D783FF"]

# ------------------------------------------------------------- helpers -------

def fmt(n):
    n = abs(n)
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1000:
        return f"{n / 1000:.1f}k"
    return str(n)


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def exp_cdf(x):
    return 1 - 2 ** -x


def ln_cdf(x):
    return x / (1 + x)


def rank_level(commits, prs, issues, reviews, stars, followers, all_commits):
    # 复刻 github-readme-stats calculateRank（MIT License）
    cm = 1000 if all_commits else 250
    total = 2 + 3 + 1 + 1 + 4 + 1
    r = 1 - (
        2 * exp_cdf(commits / cm)
        + 3 * exp_cdf(prs / 50)
        + 1 * exp_cdf(issues / 25)
        + 1 * exp_cdf(reviews / 2)
        + 4 * ln_cdf(stars / 50)
        + 1 * ln_cdf(followers / 10)
    ) / total
    thresholds = [1, 12.5, 25, 37.5, 50, 62.5, 75, 87.5, 100]
    levels = ["S", "A+", "A", "A-", "B+", "B", "B-", "C+", "C"]
    return levels[next(i for i, t in enumerate(thresholds) if r * 100 <= t)], r

# ---------------------------------------------------------------- render -----

def icon(x, y, d, size=1.0):
    if d is None:  # issue-opened: 圆环 + 内点
        return (f'<g transform="translate({x},{y}) scale({size})" fill="none" stroke="{ICON}">'
                f'<circle cx="8" cy="8" r="7"/>'
                f'</g><g transform="translate({x},{y}) scale({size})">'
                f'<circle cx="8" cy="8" r="1.5" fill="{ICON}"/></g>')
    return (f'<g transform="translate({x},{y}) scale({size})">'
            f'<path fill-rule="evenodd" d="{d}" fill="{ICON}"/></g>')


def ring(cx, cy, r, level, percentile):
    # 进度弧：从顶部顺时针，长度 = percentile
    frac = max(min(percentile, 1), 0.02)
    angle = 2 * math.pi * frac
    ax = cx + r * math.sin(angle)
    ay = cy - r * math.cos(angle)
    large = 1 if angle > math.pi else 0
    return (
        f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{RING}" stroke-opacity="0.25" stroke-width="4"/>'
        f'<path d="M {cx} {cy - r} A {r} {r} 0 {large} 1 {ax:.2f} {ay:.2f}" fill="none" '
        f'stroke="{RING}" stroke-width="4" stroke-linecap="round"/>'
        f'<text x="{cx}" y="{cy + 8}" text-anchor="middle" font-size="24" font-weight="bold" fill="{RING}">{level}</text>'
    )


def stats_svg(stats, commits_label, contribs_label, commits, reviews, all_commits):
    level, pct = rank_level(commits, stats["prs"], stats["issues"], reviews,
                            stats["stars"], stats["followers"], all_commits)
    rows = [
        ("star", "获标星数:", fmt(stats["stars"])),
        ("clock", commits_label, fmt(commits)),
        ("pr", "发起的 PR 总数:", fmt(stats["prs"])),
        ("issue", "提出的 issue 总数:", fmt(stats["issues"])),
        ("contribs", contribs_label, fmt(stats["contribs"])),
    ]
    w, h, row_h, top = 480, 190, 30, 58
    parts = [
        f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg">',
        '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="0">',
        "".join(f'<stop offset="{i / 3:.2f}" stop-color="#{c}"/>' for i, c in enumerate(STATS_GRAD)),
        "</linearGradient></defs>",
        f'<rect width="{w}" height="{h}" rx="12" fill="url(#g)"/>',
    ]
    font = "Segoe UI, Ubuntu, Sans-Serif"
    for i, (ic, label, value) in enumerate(rows):
        y = top + i * row_h
        parts.append(icon(28, y - 13, None if ic == "issue" else OCTICONS[ic]))
        parts.append(f'<text x="52" y="{y}" font-family="{font}" font-size="15" fill="{TEXT}">{label}</text>')
        parts.append(f'<text x="268" y="{y}" font-family="{font}" font-size="15" font-weight="bold" fill="{TEXT}">{value}</text>')
    parts.append(ring(415, h // 2, 38, level, pct))
    parts.append("</svg>")
    return "\n".join(parts)


def langs_svg(stats):
    langs = stats["langs"]
    colors = stats["colors"]
    total = sum(s for _, s in langs) or 1
    n = len(langs)
    rows = (n + 1) // 2
    w, bar_y, top, row_h = 480, 36, 82, 26
    h = top + rows * row_h + 8
    font = "Segoe UI, Ubuntu, Sans-Serif"
    parts = [
        f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg">',
        '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="0">',
        "".join(f'<stop offset="{i / 2:.2f}" stop-color="#{c}"/>' for i, c in enumerate(LANGS_GRAD)),
        "</linearGradient></defs>",
        f'<rect width="{w}" height="{h}" rx="12" fill="url(#g)"/>',
    ]
    # 顶部比例条（clipPath 保证整体圆角）
    bar_x, bar_w = 30, 420
    parts.append(f'<clipPath id="bar"><rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="12" rx="6"/></clipPath>')
    parts.append(f'<g clip-path="url(#bar)">')
    x = bar_x
    for name, size in langs:
        seg = bar_w * size / total
        color = colors.get(name, "#8b949e")
        parts.append(f'<rect x="{x:.2f}" y="{bar_y}" width="{seg + 0.6:.2f}" height="12" fill="{color}"/>')
        x += seg
    parts.append('</g>')
    # 两列图例
    for i, (name, size) in enumerate(langs):
        col, row = divmod(i, rows)
        lx = 30 + col * 215
        ly = top + row * row_h
        color = colors.get(name, "#8b949e")
        parts.append(f'<circle cx="{lx + 6}" cy="{ly - 5}" r="5" fill="{color}"/>')
        parts.append(f'<text x="{lx + 18}" y="{ly}" font-family="{font}" font-size="14" fill="{TEXT}">{esc(name)}</text>')
        parts.append(f'<text x="{lx + 190}" y="{ly}" text-anchor="end" font-family="{font}" font-size="14" fill="{TEXT}">{size / total * 100:.2f}%</text>')
    parts.append("</svg>")
    return "\n".join(parts)

# ---------------------------------------------------------------- main -------

now = datetime.now(timezone.utc)

if os.environ.get("MOCK"):
    stats = {
        "year_commits": 42, "year_reviews": 0, "lifetime_commits": 146,
        "lifetime_reviews": 1, "stars": 11, "prs": 0, "issues": 1,
        "contribs": 6, "followers": 3,
        "langs": [("TypeScript", 2300000), ("Java", 808000), ("Vue", 439000),
                  ("CSS", 204000), ("Go", 22700), ("HTML", 2620)],
        "colors": {"TypeScript": "#3178c6", "Java": "#b07219", "Vue": "#41b883",
                   "CSS": "#563d7c", "Go": "#00ADD8", "HTML": "#e34c26"},
    }
else:
    stats = fetch_all()

with open("stats-year.svg", "w") as f:
    f.write(stats_svg(stats, "今年提交总数:", "贡献的项目数（去年）:",
                      stats["year_commits"], stats["year_reviews"], all_commits=False))
with open("stats-lifetime.svg", "w") as f:
    f.write(stats_svg(stats, "累计提交总数:", "贡献的项目数（累计）:",
                      stats["lifetime_commits"], stats["lifetime_reviews"], all_commits=True))
with open("langs.svg", "w") as f:
    f.write(langs_svg(stats))

print("year commits:", stats["year_commits"])
print("lifetime commits:", stats["lifetime_commits"])
print("stars:", stats["stars"], "prs:", stats["prs"], "issues:", stats["issues"])
print("languages:", [(n, s) for n, s in stats["langs"]])
