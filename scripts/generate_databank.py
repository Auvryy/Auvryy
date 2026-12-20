#!/usr/bin/env python3
"""Generate an Apple-minimal cute blinking Evernight chibi ASCII + live fastfetch SVG."""

import json
import os
import urllib.request
from datetime import datetime, timezone
from html import escape

USERNAME = os.environ.get("GITHUB_USERNAME", "Auvryy")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT_PATH = os.path.join(ROOT, "assets", "hero-ascii.svg")


def gh_get(url: str):
    headers = {"User-Agent": "Auvryy-Fastfetch-Generator", "Accept": "application/vnd.github+json"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_stats():
    user = gh_get(f"https://api.github.com/users/{USERNAME}")
    repos = gh_get(f"https://api.github.com/users/{USERNAME}/repos?per_page=100&type=owner")

    own_repos = [r for r in repos if not r.get("fork")]
    total_stars = sum(r.get("stargazers_count", 0) for r in own_repos)
    public_repos = user.get("public_repos", len(own_repos))
    followers = user.get("followers", 0)

    lang_counts = {}
    for r in own_repos:
        lang = r.get("language")
        if lang:
            lang_counts[lang] = lang_counts.get(lang, 0) + 1

    total_lang_repos = sum(lang_counts.values()) or 1
    top_langs = sorted(lang_counts.items(), key=lambda x: -x[1])[:4]
    top_langs_str = " · ".join(
        f"{name} {round((count / total_lang_repos) * 100)}%"
        for name, count in top_langs
    )

    return {
        "public_repos": public_repos,
        "total_stars": total_stars,
        "followers": followers,
        "top_langs_str": top_langs_str,
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
    }


def render_chibi_svg() -> str:
    # Palette
    H = "#F0C4D1"  # pale pink hair
    R = "#C83E5B"  # crimson ribbon / eyes / accent
    F = "#F5F5F7"  # face / highlights
    B = "#E598AD"  # soft blush
    D = "#6E6A86"  # dark dress outline
    I = "#8BBCE8"  # soft ice star accent

    # Each line is a list of (color, text) tuples for crisp, clean alignment
    common_top = [
        [(I, "        *"), (H, "          .         "), (R, "+")],
        [(H, "             .-\"\"\"\"\"\"\"\"-.     "), (I, "*")],
        [(H, "           .'  _  __  _  '."), (R, "  /\\")],
        [(H, "          /  .' \\/  \\/ '.  \\"), (R, "><")],
        [(H, "         /  /            \\  \\")],
        [(H, "        |  |   "), (F, "/"), (H, "\\/"), (F, "\\  /"), (H, "\\/"), (F, "\\"), (H, "  |  |")],
    ]

    eyes_open = [
        [(H, "        |  |  "), (F, "|  "), (R, "●"), (F, "    "), (R, "●"), (F, "  |"), (H, "  |  |")],
        [(H, "        |  |  "), (F, "| "), (B, ",,"), (F, "  "), (F, "v"), (F, "   "), (B, ",,"), (F, "|"), (H, "  |  |")],
    ]
    eyes_blink = [
        [(H, "        |  |  "), (F, "|  "), (R, "-"), (F, "    "), (R, "-"), (F, "  |"), (H, "  |  |")],
        [(H, "        |  |  "), (F, "| "), (B, ",,"), (F, "  "), (F, "w"), (F, "   "), (B, ",,"), (F, "|"), (H, "  |  |")],
    ]

    common_bottom = [
        [(H, "        |  \\  "), (F, "\\          /"), (H, "  /  |")],
        [(H, "         \\  '._"), (F, "'--------'"), (H, "_.'  /")],
        [(H, "          '._   "), (D, "/"), (R, "><"), (D, "\\"), (H, "   _.'")],
        [(H, "            / "), (D, "/  "), (R, "/\\"), (D, "  \\"), (H, " \\")],
        [(H, "           / "), (D, "|   "), (F, "||"), (D, "   |"), (H, " \\   "), (I, ".")],
        [(D, "            /__/"), (R, "|"), (D, "____"), (R, "|"), (D, "\\__\\")],
        [(D, "              "), (F, "||    ||")],
        [(R, "              ^^    ^^")],
    ]

    def build_lines(rows, y_start):
        out = []
        for idx, segs in enumerate(rows):
            ty = y_start + idx * 17
            tspans = "".join(f'<tspan fill="{c}">{escape(t)}</tspan>' for c, t in segs)
            out.append(f'<text x="36" y="{ty}" class="ascii" xml:space="preserve">{tspans}</text>')
        return "\n".join(out)

    top_svg = build_lines(common_top, 92)
    open_svg = f'<g class="eyes-open">\n{build_lines(eyes_open, 92 + 6 * 17)}\n</g>'
    blink_svg = f'<g class="eyes-blink">\n{build_lines(eyes_blink, 92 + 6 * 17)}\n</g>'
    bot_svg = build_lines(common_bottom, 92 + 8 * 17)

    return f"{top_svg}\n{open_svg}\n{blink_svg}\n{bot_svg}"


def render_svg(stats: dict) -> str:
    rows = [
        ("name", "Andy Gabriel Sarne"),
        ("school", "BSIT @ LSPU · Laguna, PH"),
        ("focus", "Full-Stack · Mobile · Systems"),
        ("builds", "snarx · xagy · BagooPH · SuriOS"),
        ("os", "Arch Linux"),
        ("editor", "Neovim"),
        ("---", ""),
        ("repos", f"{stats['public_repos']} public"),
        ("stars", str(stats["total_stars"])),
        ("followers", str(stats["followers"])),
        ("langs", stats["top_langs_str"]),
    ]

    info_lines = []
    y = 106
    for k, v in rows:
        if k == "---":
            info_lines.append(f'<line x1="416" y1="{y - 5}" x2="862" y2="{y - 5}" stroke="#2C2C2E" stroke-width="1"/>')
            y += 14
            continue
        info_lines.append(
            f'<text x="416" y="{y}" class="key">{escape(k)}</text>'
            f'<text x="510" y="{y}" class="val">{escape(v)}</text>'
        )
        y += 22

    swatches = ["#1C1C1E", "#C83E5B", "#F0C4D1", "#8BBCE8", "#5E5CE6", "#64D2FF", "#30D158", "#F5F5F7"]
    swatch_rects = "".join(
        f'<rect x="{416 + i * 26}" y="{y + 6}" width="18" height="10" rx="3" fill="{c}"/>'
        for i, c in enumerate(swatches)
    )

    chibi_svg = render_chibi_svg()

    return f"""<svg width="900" height="404" viewBox="0 0 900 404" fill="none" xmlns="http://www.w3.org/2000/svg">
  <style>
    .ascii {{ font-family: 'JetBrains Mono', 'SF Mono', 'Fira Code', ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 13px; }}
    .bar {{ font-family: -apple-system, BlinkMacSystemFont, 'SF Pro Text', 'Segoe UI', sans-serif; font-size: 12px; font-weight: 500; fill: #8E8E93; }}
    .prompt {{ font-family: 'SF Mono', 'JetBrains Mono', ui-monospace, Menlo, monospace; font-size: 13px; font-weight: 700; fill: #F5F5F7; }}
    .prompt-acc {{ fill: #F0C4D1; }}
    .key {{ font-family: 'SF Mono', 'JetBrains Mono', ui-monospace, Menlo, monospace; font-size: 12.5px; font-weight: 600; fill: #F0C4D1; }}
    .val {{ font-family: -apple-system, BlinkMacSystemFont, 'SF Pro Text', 'Segoe UI', sans-serif; font-size: 13px; font-weight: 400; fill: #E5E5EA; }}
    .dim {{ font-family: 'SF Mono', ui-monospace, Menlo, monospace; font-size: 11px; fill: #636366; }}

    @keyframes blinkCursor {{ 0%, 49% {{ opacity: 1; }} 50%, 100% {{ opacity: 0; }} }}
    .cursor {{ animation: blinkCursor 1.1s steps(1) infinite; }}

    @keyframes eyesOpen {{ 0%, 92% {{ opacity: 1; }} 93%, 98% {{ opacity: 0; }} 99%, 100% {{ opacity: 1; }} }}
    @keyframes eyesClosed {{ 0%, 92% {{ opacity: 0; }} 93%, 98% {{ opacity: 1; }} 99%, 100% {{ opacity: 0; }} }}
    .eyes-open {{ animation: eyesOpen 4.2s steps(1) infinite; }}
    .eyes-blink {{ opacity: 0; animation: eyesClosed 4.2s steps(1) infinite; }}
  </style>

  <!-- Apple Dark Window -->
  <rect x="1" y="1" width="898" height="402" rx="18" fill="#111113" stroke="#2C2C2E" stroke-width="1.2"/>

  <!-- Top Window Bar -->
  <path d="M2 19 C2 9.6 9.6 2 19 2 H881 C890.4 2 898 9.6 898 19 V42 H2 Z" fill="#1C1C1E"/>
  <line x1="2" y1="42" x2="898" y2="42" stroke="#2C2C2E" stroke-width="1"/>

  <!-- Traffic Lights -->
  <circle cx="24" cy="22" r="5.5" fill="#FF5F57"/>
  <circle cx="42" cy="22" r="5.5" fill="#FEBC2E"/>
  <circle cx="60" cy="22" r="5.5" fill="#28C840"/>

  <!-- Dynamic-Island-style Title Pill -->
  <rect x="348" y="10" width="204" height="24" rx="12" fill="#0B0B0D" stroke="#2C2C2E" stroke-width="0.8"/>
  <text x="450" y="26" text-anchor="middle" class="bar">auvryy@arch — fastfetch</text>

  <!-- Right Status -->
  <text x="876" y="26" text-anchor="end" class="dim">synced {escape(stats['updated'])}</text>

  <!-- Left: Cute Evernight Chibi ASCII -->
  <rect x="18" y="54" width="376" height="332" rx="12" fill="#0B0B0D" stroke="#232326" stroke-width="1"/>
  {chibi_svg}

  <!-- Right: Fastfetch Header + Info -->
  <text x="416" y="76" class="prompt">auvryy<tspan class="prompt-acc">@</tspan>archlinux</text>
  <line x1="416" y1="86" x2="862" y2="86" stroke="#2C2C2E" stroke-width="1"/>

  {"".join(info_lines)}

  <!-- Color Swatches -->
  {swatch_rects}

  <!-- Prompt + Blinking Cursor -->
  <text x="416" y="382" class="dim">~ $ <tspan fill="#E5E5EA">nvim .</tspan></text>
  <rect x="490" y="371" width="7" height="13" rx="1" fill="#F0C4D1" class="cursor"/>
</svg>
"""


def main():
    stats = fetch_stats()
    svg = render_svg(stats)
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"Generated {OUT_PATH} ({len(svg) // 1024} KB) for {USERNAME}")


if __name__ == "__main__":
    main()
