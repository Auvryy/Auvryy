#!/usr/bin/env python3
"""Generate a frameless minimal SVG panel (448x252) with live GitHub activity and automatic language colors."""

import hashlib
import json
import os
import subprocess
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from html import escape

USERNAME = os.environ.get("GITHUB_USERNAME", "Auvryy")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT_PATH = os.path.join(ROOT, "assets", "hero-ascii.svg")

IGNORED_LANGS = {
    "HTML",
    "CSS",
    "SCSS",
    "Blade",
    "Shell",
    "Dockerfile",
    "Makefile",
    "Nix",
    "Batchfile",
    "PowerShell",
    "Procfile",
}

# Fallback Linguist palette used only if REST fallback runs without GraphQL colors.
FALLBACK_LANG_COLORS = {
    "TypeScript": "#3178C6",
    "JavaScript": "#F1E05A",
    "PHP": "#4F5D95",
    "Dart": "#00B4AB",
    "Rust": "#DEA584",
    "Python": "#3572A5",
    "Svelte": "#FF3E00",
    "Vue": "#41B883",
    "Go": "#00ADD8",
    "Java": "#B07219",
    "Kotlin": "#A97BFF",
    "Swift": "#F05138",
    "C": "#555555",
    "C++": "#F34B7D",
    "C#": "#178600",
    "Ruby": "#701516",
    "Astro": "#FF5A03",
    "Zig": "#EC915C",
    "Elixir": "#6E4A7E",
    "Lua": "#000080",
    "SQL": "#E38C00",
}

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    name
    login
    repositories(
      first: 100
      ownerAffiliations: OWNER
      isFork: false
      privacy: PUBLIC
      orderBy: { field: PUSHED_AT, direction: DESC }
    ) {
      totalCount
      nodes {
        name
        pushedAt
        primaryLanguage { name color }
        languages(first: 8, orderBy: { field: SIZE, direction: DESC }) {
          edges {
            size
            node { name color }
          }
        }
      }
    }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
}
"""


def hsl_to_hex(h: float, s: float, l: float) -> str:
    c = (1.0 - abs(2.0 * l - 1.0)) * s
    x = c * (1.0 - abs((h / 60.0) % 2.0 - 1.0))
    m = l - c / 2.0
    if h < 60:
        r, g, b = c, x, 0.0
    elif h < 120:
        r, g, b = x, c, 0.0
    elif h < 180:
        r, g, b = 0.0, c, x
    elif h < 240:
        r, g, b = 0.0, x, c
    elif h < 300:
        r, g, b = x, 0.0, c
    else:
        r, g, b = c, 0.0, x
    return "#{:02X}{:02X}{:02X}".format(
        round((r + m) * 255),
        round((g + m) * 255),
        round((b + m) * 255),
    )


def lang_color(name: str, api_colors: dict[str, str]) -> str:
    if name == "Other":
        return ""  # Uses theme-adaptive neutral class
    color = api_colors.get(name) or FALLBACK_LANG_COLORS.get(name)
    if color:
        return color
    # Deterministic color fallback for any uncatalogued language
    digest = int(hashlib.sha256(name.encode("utf-8")).hexdigest()[:6], 16)
    return hsl_to_hex(digest % 360, 0.52, 0.58)


def resolve_token() -> str:
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        return token
    try:
        out = subprocess.check_output(
            ["gh", "auth", "token"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
        ).strip()
        if out:
            return out
    except (FileNotFoundError, subprocess.SubprocessError):
        pass
    return ""


def gh_rest(url: str, token: str):
    headers = {
        "User-Agent": "Auvryy-Profile-Generator",
        "Accept": "application/vnd.github+json",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def gh_graphql(query: str, variables: dict, token: str):
    payload = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "User-Agent": "Auvryy-Profile-Generator",
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        body = json.loads(resp.read().decode("utf-8"))
        if body.get("errors"):
            raise RuntimeError(str(body["errors"]))
        return body["data"]["user"]


def format_short_date(iso_str: str) -> str:
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        return dt.strftime("%b %d")
    except ValueError:
        return ""


def truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def build_lang_shares(lang_weights: dict[str, int], api_colors: dict[str, str]) -> list[tuple[str, float, str]]:
    total = sum(lang_weights.values())
    if total <= 0:
        defaults = [("TypeScript", 40.0), ("Dart", 25.0), ("PHP", 20.0), ("Rust", 15.0)]
        return [(n, p, lang_color(n, api_colors)) for n, p in defaults]
    ranked = sorted(lang_weights.items(), key=lambda kv: -kv[1])
    top = ranked[:4]
    top_sum = sum(v for _, v in top)
    rest = total - top_sum
    shares = [(name, (val / total) * 100.0, lang_color(name, api_colors)) for name, val in top]
    if rest > 0 and (rest / total) * 100.0 >= 1.0:
        shares.append(("Other", (rest / total) * 100.0, ""))
    return shares


def fetch_stats() -> dict:
    token = resolve_token()
    api_colors: dict[str, str] = {}

    if token:
        try:
            user = gh_graphql(GRAPHQL_QUERY, {"login": USERNAME}, token)
            repos_block = user["repositories"]
            nodes = repos_block["nodes"]
            public_repos = repos_block["totalCount"]

            recent_repos = []
            lang_bytes: dict[str, int] = {}
            for repo in nodes:
                if repo["name"].lower() == USERNAME.lower():
                    continue
                pl = repo.get("primaryLanguage") or {}
                pl_name = pl.get("name") or "Code"
                if pl.get("color"):
                    api_colors[pl_name] = pl["color"]
                if len(recent_repos) < 3:
                    recent_repos.append(
                        {
                            "name": repo["name"],
                            "lang": pl_name,
                            "color": lang_color(pl_name, api_colors),
                            "date": format_short_date(repo.get("pushedAt") or ""),
                        }
                    )
                for edge in repo["languages"]["edges"]:
                    lname = edge["node"]["name"]
                    lcolor = edge["node"].get("color")
                    if lcolor:
                        api_colors[lname] = lcolor
                    if lname in IGNORED_LANGS:
                        continue
                    lang_bytes[lname] = lang_bytes.get(lname, 0) + edge["size"]

            cal = user["contributionsCollection"]["contributionCalendar"]
            weeks = cal["weeks"][-16:]
            weekly_counts = [
                sum(d["contributionCount"] for d in w["contributionDays"])
                for w in weeks
            ]
            total_contribs = cal["totalContributions"]

            return {
                "public_repos": public_repos,
                "total_contributions": total_contribs,
                "contrib_label": "/ yr",
                "weekly_counts": weekly_counts,
                "recent_repos": recent_repos,
                "lang_shares": build_lang_shares(lang_bytes, api_colors),
            }
        except (urllib.error.URLError, RuntimeError, KeyError) as exc:
            print(f"GraphQL fallback to REST: {exc}")

    user = gh_rest(f"https://api.github.com/users/{USERNAME}", token)
    repos = gh_rest(
        f"https://api.github.com/users/{USERNAME}/repos?per_page=100&type=owner&sort=pushed",
        token,
    )
    events = gh_rest(
        f"https://api.github.com/users/{USERNAME}/events/public?per_page=100",
        token,
    )

    own_repos = [r for r in repos if not r.get("fork")]
    public_repos = user.get("public_repos", len(own_repos))

    recent_repos = []
    lang_counts: dict[str, int] = {}
    for r in own_repos:
        if r["name"].lower() == USERNAME.lower():
            continue
        lang = r.get("language") or "Code"
        if len(recent_repos) < 3:
            recent_repos.append(
                {
                    "name": r["name"],
                    "lang": lang,
                    "color": lang_color(lang, api_colors),
                    "date": format_short_date(r.get("pushed_at") or ""),
                }
            )
        if lang != "Code" and lang not in IGNORED_LANGS:
            lang_counts[lang] = lang_counts.get(lang, 0) + 1

    now = datetime.now(timezone.utc)
    weekly_counts = [0] * 16
    for ev in events:
        created = ev.get("created_at")
        if not created:
            continue
        dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
        delta_weeks = int((now - dt) // timedelta(days=7))
        if 0 <= delta_weeks < 16:
            weekly_counts[15 - delta_weeks] += 1

    return {
        "public_repos": public_repos,
        "total_contributions": sum(weekly_counts),
        "contrib_label": "events",
        "weekly_counts": weekly_counts,
        "recent_repos": recent_repos,
        "lang_shares": build_lang_shares(lang_counts, api_colors),
    }


def render_bars(weekly_counts: list[int]) -> str:
    counts = weekly_counts[-16:]
    if len(counts) < 16:
        counts = [0] * (16 - len(counts)) + counts

    peak = max(counts) or 1
    x0 = 14.0
    y_base = 108
    max_h = 36
    bar_w = 18.0
    gap = (420.0 - 16 * bar_w) / 15.0  # Exact 420px span: 14 -> 434
    parts = []

    for i, count in enumerate(counts):
        bx = x0 + i * (bar_w + gap)
        ratio = count / peak
        scaled = (ratio ** 0.62) if count > 0 else 0.0
        bh = max(4, round(scaled * max_h)) if count > 0 else 2
        by = y_base - bh

        if count == 0:
            cls = "t0"
        elif ratio >= 0.70:
            cls = "t4"
        elif ratio >= 0.32:
            cls = "t3"
        elif ratio >= 0.10:
            cls = "t2"
        else:
            cls = "t1"

        parts.append(
            f'<rect x="{bx:.1f}" y="{by}" width="{bar_w:.0f}" height="{bh}" rx="1" class="{cls}"/>'
        )
    return "\n    ".join(parts)


def render_recent_repos(recent_repos: list[dict]) -> str:
    rows = []
    y = 165
    for repo in recent_repos[:3]:
        name = escape(truncate(repo["name"], 22))
        lang = escape(truncate(repo["lang"], 12))
        date = escape(repo["date"])
        color = repo.get("color") or ""
        dot_fill = f'fill="{escape(color)}"' if color else 'class="t2"'
        rows.append(
            f'<text x="14" y="{y}" class="repo-name">{name}</text>'
            f'<circle cx="282" cy="{y - 3.5:.1f}" r="2.8" {dot_fill}/>'
            f'<text x="291" y="{y}" class="repo-lang">{lang}</text>'
            f'<text x="434" y="{y}" text-anchor="end" class="repo-date">{date}</text>'
        )
        y += 19
    return "\n    ".join(rows)


def render_lang_bar(lang_shares: list[tuple[str, float, str]]) -> tuple[str, str]:
    x0 = 14.0
    total_w = 420.0
    gap = 2.5
    usable_w = total_w - gap * max(0, len(lang_shares) - 1)

    bar_parts = []
    legend_parts = []
    cursor_x = x0
    legend_x = x0

    for i, (name, pct, color) in enumerate(lang_shares):
        seg_w = max(6.0, (pct / 100.0) * usable_w)
        if i == len(lang_shares) - 1:
            seg_w = max(6.0, (x0 + total_w) - cursor_x)

        fill_attr = f'fill="{escape(color)}"' if color else 'class="t0"'
        bar_parts.append(
            f'<rect x="{cursor_x:.1f}" y="226" width="{seg_w:.1f}" height="4" rx="1" {fill_attr}/>'
        )
        cursor_x += seg_w + gap

        if i < 4 and name != "Other":
            pct_text = f"{round(pct)}%"
            legend_parts.append(
                f'<rect x="{legend_x:.1f}" y="241" width="6" height="6" rx="1" {fill_attr}/>'
                f'<text x="{legend_x + 11:.1f}" y="248" class="legend-name">{escape(name)}'
                f'<tspan class="legend-pct" dx="5">{pct_text}</tspan></text>'
            )
            legend_x += 11 + (len(name) + len(pct_text)) * 6.7 + 22

    return "\n    ".join(bar_parts), "\n    ".join(legend_parts)


def render_svg(stats: dict) -> str:
    bars_svg = render_bars(stats["weekly_counts"])
    recent_svg = render_recent_repos(stats["recent_repos"])
    lang_bar_svg, lang_legend_svg = render_lang_bar(stats["lang_shares"])
    contribs_fmt = f"{stats['total_contributions']:,}"
    repos_count = stats["public_repos"]

    return f"""<svg width="448" height="252" viewBox="0 0 448 252" fill="none" xmlns="http://www.w3.org/2000/svg">
  <style>
    .name {{
      font-family: 'Instrument Serif', 'Iowan Old Style', Georgia, 'Times New Roman', serif;
      font-size: 28px;
      font-weight: 400;
      letter-spacing: -0.02em;
      fill: #F4F4F5;
    }}
    .label {{
      font-family: 'Geist Mono', 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 10px;
      letter-spacing: 0.1em;
      fill: #71717A;
    }}
    .metric-big {{
      font-family: 'Instrument Serif', 'Iowan Old Style', Georgia, serif;
      font-size: 19px;
      font-weight: 400;
      fill: #F4F4F5;
    }}
    .metric-unit {{
      font-family: 'Geist Mono', 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 10px;
      fill: #71717A;
    }}
    .axis {{
      font-family: 'Geist Mono', 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 9.5px;
      letter-spacing: 0.06em;
      fill: #71717A;
    }}
    .repo-name {{
      font-family: 'Geist Mono', 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 11.5px;
      font-weight: 500;
      fill: #F4F4F5;
    }}
    .repo-lang {{
      font-family: 'Geist Mono', 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 10.5px;
      fill: #A1A1AA;
    }}
    .repo-date {{
      font-family: 'Geist Mono', 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 10.5px;
      fill: #71717A;
    }}
    .legend-name {{
      font-family: 'Geist Mono', 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 10.5px;
      fill: #D4D4D8;
    }}
    .legend-pct {{ fill: #71717A; }}
    .rule {{ stroke: #27272A; stroke-width: 1; }}
    .t4 {{ fill: #F4F4F5; }}
    .t3 {{ fill: #A1A1AA; }}
    .t2 {{ fill: #71717A; }}
    .t1 {{ fill: #52525B; }}
    .t0 {{ fill: #30363D; }}

    @media (prefers-color-scheme: light) {{
      .name, .metric-big, .repo-name {{ fill: #18181B; }}
      .legend-name {{ fill: #3F3F46; }}
      .repo-lang {{ fill: #52525B; }}
      .label, .metric-unit, .axis, .repo-date, .legend-pct {{ fill: #71717A; }}
      .rule {{ stroke: #E4E4E7; }}
      .t4 {{ fill: #18181B; }}
      .t3 {{ fill: #52525B; }}
      .t2 {{ fill: #71717A; }}
      .t1 {{ fill: #A1A1AA; }}
      .t0 {{ fill: #D4D4D8; }}
    }}
  </style>

  <!-- Identity -->
  <text x="14" y="25" class="name">Andy Sarne</text>
  <text x="434" y="24" text-anchor="end" class="repo-date">{repos_count} repos</text>

  <line x1="14" y1="39" x2="434" y2="39" class="rule"/>

  <!-- 16-Week Cadence -->
  <text x="14" y="59" class="label">ACTIVITY · 16W</text>
  <text x="434" y="60" text-anchor="end"><tspan class="metric-big">{contribs_fmt}</tspan><tspan class="metric-unit" dx="4">{escape(stats['contrib_label'])}</tspan></text>

  <g>
    {bars_svg}
  </g>
  <line x1="14" y1="111" x2="434" y2="111" class="rule"/>
  <text x="14" y="123" class="axis">16W</text>
  <text x="434" y="123" text-anchor="end" class="axis">NOW</text>

  <!-- Recent Public Repos -->
  <text x="14" y="145" class="label">RECENT</text>
  <g>
    {recent_svg}
  </g>

  <!-- Language Bar (automatic GitHub Linguist colors) -->
  <line x1="14" y1="214" x2="434" y2="214" class="rule"/>
  <g>
    {lang_bar_svg}
  </g>
  <g>
    {lang_legend_svg}
  </g>
</svg>
"""


def main():
    stats = fetch_stats()
    svg = render_svg(stats)
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"Generated {OUT_PATH} ({len(svg)} bytes) for {USERNAME}")


if __name__ == "__main__":
    main()
