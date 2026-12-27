#!/usr/bin/env python3
"""Generate a frameless monochrome minimal SVG panel (440x294) with live GitHub activity for Auvryy."""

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
        primaryLanguage { name }
        languages(first: 8, orderBy: { field: SIZE, direction: DESC }) {
          edges {
            size
            node { name }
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


def build_lang_shares(lang_weights: dict) -> list[tuple[str, float]]:
    total = sum(lang_weights.values())
    if total <= 0:
        return [("TypeScript", 40.0), ("Dart", 25.0), ("PHP", 20.0), ("Rust", 15.0)]
    ranked = sorted(lang_weights.items(), key=lambda kv: -kv[1])
    top = ranked[:4]
    top_sum = sum(v for _, v in top)
    rest = total - top_sum
    shares = [(name, (val / total) * 100.0) for name, val in top]
    if rest > 0 and (rest / total) * 100.0 >= 1.0:
        shares.append(("Other", (rest / total) * 100.0))
    return shares


def fetch_stats() -> dict:
    token = resolve_token()

    if token:
        try:
            user = gh_graphql(GRAPHQL_QUERY, {"login": USERNAME}, token)
            repos_block = user["repositories"]
            nodes = repos_block["nodes"]
            public_repos = repos_block["totalCount"]

            recent_repos = []
            lang_bytes = {}
            for repo in nodes:
                if repo["name"].lower() == USERNAME.lower():
                    continue
                if len(recent_repos) < 3:
                    recent_repos.append(
                        {
                            "name": repo["name"],
                            "lang": (repo.get("primaryLanguage") or {}).get("name") or "Code",
                            "date": format_short_date(repo.get("pushedAt") or ""),
                        }
                    )
                for edge in repo["languages"]["edges"]:
                    lname = edge["node"]["name"]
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
                "lang_shares": build_lang_shares(lang_bytes),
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
    lang_counts = {}
    for r in own_repos:
        if r["name"].lower() == USERNAME.lower():
            continue
        if len(recent_repos) < 3:
            recent_repos.append(
                {
                    "name": r["name"],
                    "lang": r.get("language") or "Code",
                    "date": format_short_date(r.get("pushed_at") or ""),
                }
            )
        lang = r.get("language")
        if lang and lang not in IGNORED_LANGS:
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
        "lang_shares": build_lang_shares(lang_counts),
    }


def render_bars(weekly_counts: list[int]) -> str:
    counts = weekly_counts[-16:]
    if len(counts) < 16:
        counts = [0] * (16 - len(counts)) + counts

    peak = max(counts) or 1
    x0 = 14.0
    y_base = 114
    max_h = 32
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
    y = 166
    for repo in recent_repos[:3]:
        name = escape(truncate(repo["name"], 20))
        lang = escape(truncate(repo["lang"], 12))
        date = escape(repo["date"])
        rows.append(
            f'<text x="14" y="{y}" class="repo-name">{name}</text>'
            f'<text x="366" y="{y}" text-anchor="end" class="repo-lang">{lang}</text>'
            f'<text x="434" y="{y}" text-anchor="end" class="repo-date">{date}</text>'
        )
        y += 18
    return "\n    ".join(rows)


def render_lang_bar(lang_shares: list[tuple[str, float]]) -> tuple[str, str]:
    classes = ["t4", "t3", "t2", "t1", "t0"]
    x0 = 14.0
    total_w = 420.0
    gap = 2.5
    usable_w = total_w - gap * max(0, len(lang_shares) - 1)

    bar_parts = []
    legend_parts = []
    cursor_x = x0
    legend_x = x0

    for i, (name, pct) in enumerate(lang_shares):
        cls = classes[i % len(classes)]
        seg_w = max(6.0, (pct / 100.0) * usable_w)
        if i == len(lang_shares) - 1:
            seg_w = max(6.0, (x0 + total_w) - cursor_x)

        bar_parts.append(
            f'<rect x="{cursor_x:.1f}" y="226" width="{seg_w:.1f}" height="4" rx="1" class="{cls}"/>'
        )
        cursor_x += seg_w + gap

        if i < 4:
            pct_text = f"{round(pct)}%"
            legend_parts.append(
                f'<rect x="{legend_x:.1f}" y="241" width="6" height="6" rx="1" class="{cls}"/>'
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
      font-size: 27px;
      font-weight: 400;
      letter-spacing: -0.02em;
      fill: #F4F4F5;
    }}
    .handle {{
      font-family: 'Geist Mono', 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 11px;
      fill: #8B949E;
    }}
    .meta {{
      font-family: 'Geist Mono', 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 10.5px;
      fill: #A1A1AA;
    }}
    .label {{
      font-family: 'Geist Mono', 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 10px;
      letter-spacing: 0.1em;
      fill: #71717A;
    }}
    .metric-big {{
      font-family: 'Instrument Serif', 'Iowan Old Style', Georgia, serif;
      font-size: 18px;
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
      .handle, .meta, .repo-lang {{ fill: #52525B; }}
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
  <text x="14" y="23" class="name">Andy Sarne</text>
  <text x="434" y="22" text-anchor="end" class="handle">@Auvryy</text>
  <text x="14" y="40" class="meta">BSIT · LSPU · Arch Linux · Neovim</text>
  <text x="434" y="40" text-anchor="end" class="repo-date">{repos_count} repos</text>

  <line x1="14" y1="52" x2="434" y2="52" class="rule"/>

  <!-- 16-Week Cadence -->
  <text x="14" y="70" class="label">ACTIVITY · 16W</text>
  <text x="434" y="71" text-anchor="end"><tspan class="metric-big">{contribs_fmt}</tspan><tspan class="metric-unit" dx="4">{escape(stats['contrib_label'])}</tspan></text>

  <g>
    {bars_svg}
  </g>
  <line x1="14" y1="117" x2="434" y2="117" class="rule"/>
  <text x="14" y="128" class="axis">16W</text>
  <text x="434" y="128" text-anchor="end" class="axis">NOW</text>

  <!-- Recent Public Repos -->
  <text x="14" y="148" class="label">RECENT</text>
  <g>
    {recent_svg}
  </g>

  <!-- Language Bar -->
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
