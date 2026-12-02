#!/usr/bin/env python3
"""Generate Tokyo-Night themed GitHub profile SVG cards from live GitHub API data."""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

GITHUB_USER = os.environ.get("GITHUB_USER", "joshipriyanshu125")
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()

ROOT_DIR = Path(__file__).resolve().parents[2]
ASSETS_DIR = ROOT_DIR / "assets"

REPO_DESC_FALLBACKS = {
    "ACEout_Web": "Virtual Lab System: Mobile app, Web Admin & AI voice assistant",
    "ORBITGUARD-": "Autonomous Space Situational Awareness & Collision Avoidance AI",
    "TaskFlow": "Production-ready full-stack task management platform (MERN)",
    "Weather-Application": "MERN Weather Dashboard with forecasts, charts & AI insights",
}

LANG_COLORS = {
    "JavaScript": "#f1e05a",
    "Python": "#3572A5",
    "HTML": "#e34c26",
    "CSS": "#663399",
    "TypeScript": "#3178c6",
    "Shell": "#89e051",
    "PowerShell": "#012456",
    "Dockerfile": "#384d54",
    "Java": "#b07219",
    "C++": "#f34b7d",
    "Other": "#8b949e",
}


def http_get(url: str, accept: str = "application/vnd.github+json") -> tuple[bytes, dict[str, str]]:
    headers = {
        "User-Agent": "joshipriyanshu125-profile-stats-generator",
        "Accept": accept,
    }
    if GITHUB_TOKEN and "api.github.com" in url:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = resp.read()
        resp_headers = {k.lower(): v for k, v in resp.headers.items()}
        return data, resp_headers


def get_json(url: str) -> Any:
    raw, _ = http_get(url)
    return json.loads(raw.decode("utf-8"))


def fetch_all_repos(user: str) -> list[dict[str, Any]]:
    repos: list[dict[str, Any]] = []
    page = 1
    while True:
        url = f"https://api.github.com/users/{user}/repos?per_page=100&page={page}&sort=updated"
        batch = get_json(url)
        if not batch:
            break
        repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return repos


def fetch_repo_commit_count(user: str, repo_name: str, author: str | None = None) -> int:
    qs = f"per_page=1" + (f"&author={urllib.parse.quote(author)}" if author else "")
    url = f"https://api.github.com/repos/{user}/{repo_name}/commits?{qs}"
    try:
        raw, headers = http_get(url)
    except urllib.error.HTTPError as exc:
        if exc.code in (409, 404):  # Empty repository or inaccessible
            return 0
        raise
    link = headers.get("link", "")
    m = re.search(r"[?&]page=(\d+)>;\s*rel=\"last\"", link)
    if m:
        return int(m.group(1))
    data = json.loads(raw.decode("utf-8"))
    return len(data) if isinstance(data, list) else 0


def fetch_search_count(query: str) -> int:
    url = f"https://api.github.com/search/issues?q={urllib.parse.quote(query)}&per_page=1"
    data = get_json(url)
    return int(data.get("total_count", 0))


def fetch_contributions(user: str) -> dict[str, int]:
    """Fetch contribution count, active days, and streak from GitHub contributions page."""
    raw, _ = http_get(f"https://github.com/users/{user}/contributions", accept="text/html")
    page_html = raw.decode("utf-8", errors="replace")

    total_match = re.search(r"([\d,]+)\s+contributions\s+in\s+the\s+last\s+year", page_html)
    total_contribs = int(total_match.group(1).replace(",", "")) if total_match else 0

    day_matches = re.findall(r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*data-level="(\d+)"', page_html)
    days = sorted((d, int(lvl)) for d, lvl in day_matches)
    active_days = sum(1 for _, lvl in days if lvl > 0)

    longest_streak = 0
    running = 0
    for _, lvl in days:
        if lvl > 0:
            running += 1
            longest_streak = max(longest_streak, running)
        else:
            running = 0

    # Current streak: walk backwards from the latest day (allow today to be 0 if day isn't over yet)
    current_streak = 0
    if days:
        idx = len(days) - 1
        if days[idx][1] == 0 and idx > 0:
            idx -= 1
        while idx >= 0 and days[idx][1] > 0:
            current_streak += 1
            idx -= 1

    return {
        "total_contributions": total_contribs,
        "active_days": active_days,
        "current_streak": current_streak,
        "longest_streak": longest_streak,
    }


def compute_rank(commits: int, contribs: int, stars: int, repos: int) -> tuple[str, float]:
    """Compute a clean developer activity grade and ring progress (0..1)."""
    score = min(100.0, commits * 0.06 + contribs * 0.04 + stars * 3.0 + repos * 1.5)
    if score >= 85:
        return "S", 0.92
    if score >= 70:
        return "A+", 0.85
    if score >= 55:
        return "A", 0.76
    if score >= 40:
        return "B+", 0.65
    return "B", 0.52


def format_num(n: int) -> str:
    return f"{n:,}"


def render_stats_svg(stats: dict[str, Any]) -> str:
    grade, progress = compute_rank(
        stats["total_commits"],
        stats["total_contributions"],
        stats["total_stars"],
        stats["public_repos"],
    )
    radius = 36
    circumference = 2 * 3.14159265 * radius
    dash_offset = circumference * (1.0 - progress)

    rows = [
        ("Total Stars Earned:", format_num(stats["total_stars"]), "#facc15"),
        ("Total Commits:", format_num(stats["total_commits"]), "#38bdf8"),
        ("Contributions (1Y):", format_num(stats["total_contributions"]), "#a78bfa"),
        ("Public Repositories:", format_num(stats["public_repos"]), "#34d399"),
        ("Active Days (1Y):", f"{stats['active_days']} days", "#fb923c"),
        ("PRs / Forks:", f"{stats['total_prs']} PRs · {stats['total_forks']} Forks", "#f472b6"),
    ]

    rows_svg = []
    start_y = 68
    step_y = 22
    for i, (label, value, color) in enumerate(rows):
        y = start_y + i * step_y
        rows_svg.append(
            f'  <circle cx="30" cy="{y - 4}" r="3.5" fill="{color}" />\n'
            f'  <text x="44" y="{y}" class="label">{html.escape(label)}</text>\n'
            f'  <text x="295" y="{y}" text-anchor="end" class="value">{html.escape(value)}</text>'
        )

    title = html.escape(f"{stats['name']}'s GitHub Stats")
    updated = html.escape(stats["updated_label"])

    return f"""<svg width="495" height="215" viewBox="0 0 495 215" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{title}">
  <defs>
    <linearGradient id="bgGrad" x1="0" y1="0" x2="495" y2="215" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#0f172a" />
      <stop offset="100%" stop-color="#1a1b27" />
    </linearGradient>
    <linearGradient id="ringGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#38bdf8" />
      <stop offset="100%" stop-color="#a78bfa" />
    </linearGradient>
  </defs>
  <style>
    .title {{ font: 700 17px 'Segoe UI', Ubuntu, Sans-Serif; fill: #70a5fd; }}
    .sub {{ font: 500 11px 'Segoe UI', Ubuntu, Sans-Serif; fill: #64748b; }}
    .label {{ font: 600 13px 'Segoe UI', Ubuntu, Sans-Serif; fill: #cbd5e1; }}
    .value {{ font: 700 13px 'Segoe UI', Ubuntu, Sans-Serif; fill: #38bdf8; }}
    .grade {{ font: 800 24px 'Segoe UI', Ubuntu, Sans-Serif; fill: #f8fafc; }}
    .rank-lbl {{ font: 600 10px 'Segoe UI', Ubuntu, Sans-Serif; fill: #94a3b8; letter-spacing: 0.5px; }}
  </style>
  <rect x="0.5" y="0.5" width="494" height="214" rx="10" fill="url(#bgGrad)" stroke="#1e293b" />
  <text x="25" y="34" class="title">{title}</text>
  <text x="470" y="34" text-anchor="end" class="sub">Updated {updated}</text>
  <line x1="25" y1="46" x2="470" y2="46" stroke="#1e293b" stroke-width="1" />
{chr(10).join(rows_svg)}
  <g transform="translate(405, 118)">
    <circle cx="0" cy="0" r="{radius}" stroke="#1e293b" stroke-width="7" fill="none" />
    <circle cx="0" cy="0" r="{radius}" stroke="url(#ringGrad)" stroke-width="7" fill="none"
            stroke-linecap="round" stroke-dasharray="{circumference:.2f}" stroke-dashoffset="{dash_offset:.2f}"
            transform="rotate(-90)" />
    <text x="0" y="8" text-anchor="middle" class="grade">{html.escape(grade)}</text>
    <text x="0" y="54" text-anchor="middle" class="rank-lbl">PROFILE RANK</text>
  </g>
</svg>
"""


def render_languages_svg(lang_bytes: dict[str, int], updated_label: str) -> str:
    total = sum(lang_bytes.values()) or 1
    sorted_langs = sorted(lang_bytes.items(), key=lambda x: x[1], reverse=True)

    top = sorted_langs[:5]
    other_bytes = sum(v for _, v in sorted_langs[5:])
    if other_bytes > 0:
        top.append(("Other", other_bytes))

    bar_width = 445.0
    bar_x = 25.0
    bar_segments = []
    cur_x = bar_x
    for idx, (lang, b) in enumerate(top):
        seg_w = (b / total) * bar_width
        color = LANG_COLORS.get(lang, LANG_COLORS["Other"])
        if idx == len(top) - 1:
            seg_w = (bar_x + bar_width) - cur_x
        bar_segments.append(
            f'    <rect x="{cur_x:.2f}" y="62" width="{max(seg_w, 0.5):.2f}" height="10" fill="{color}" />'
        )
        cur_x += seg_w

    legend_items = []
    for i, (lang, b) in enumerate(top):
        pct = (b / total) * 100.0
        col = i % 2
        row = i // 2
        x = 25 + col * 230
        y = 104 + row * 34
        color = LANG_COLORS.get(lang, LANG_COLORS["Other"])
        kb = b / 1024.0
        size_str = f"{kb / 1024.0:.1f} MB" if kb >= 1024 else f"{kb:.0f} KB"
        legend_items.append(
            f'  <circle cx="{x + 6}" cy="{y - 4}" r="5" fill="{color}" />\n'
            f'  <text x="{x + 20}" y="{y}" class="lang">{html.escape(lang)}</text>\n'
            f'  <text x="{x + 20}" y="{y + 14}" class="meta">{pct:.1f}% · {size_str}</text>'
        )

    return f"""<svg width="495" height="215" viewBox="0 0 495 215" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Most Used Languages">
  <defs>
    <linearGradient id="bgLang" x1="0" y1="0" x2="495" y2="215" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#0f172a" />
      <stop offset="100%" stop-color="#1a1b27" />
    </linearGradient>
    <clipPath id="barClip">
      <rect x="25" y="62" width="445" height="10" rx="5" />
    </clipPath>
  </defs>
  <style>
    .title {{ font: 700 17px 'Segoe UI', Ubuntu, Sans-Serif; fill: #70a5fd; }}
    .sub {{ font: 500 11px 'Segoe UI', Ubuntu, Sans-Serif; fill: #64748b; }}
    .lang {{ font: 700 13px 'Segoe UI', Ubuntu, Sans-Serif; fill: #e2e8f0; }}
    .meta {{ font: 500 11px 'Segoe UI', Ubuntu, Sans-Serif; fill: #94a3b8; }}
  </style>
  <rect x="0.5" y="0.5" width="494" height="214" rx="10" fill="url(#bgLang)" stroke="#1e293b" />
  <text x="25" y="34" class="title">Most Used Languages</text>
  <text x="470" y="34" text-anchor="end" class="sub">Across All Repos · {html.escape(updated_label)}</text>
  <g clip-path="url(#barClip)">
{chr(10).join(bar_segments)}
  </g>
{chr(10).join(legend_items)}
</svg>
"""


def select_top_repos(repos: list[dict[str, Any]], commit_map: dict[str, int], user: str) -> list[dict[str, Any]]:
    """Rank repositories by community traction, commits, live deployments, and code size."""
    candidates = [r for r in repos if r["name"].lower() != user.lower() and not r.get("fork")]

    def score(r: dict[str, Any]) -> float:
        name = r["name"]
        stars = r.get("stargazers_count", 0)
        forks = r.get("forks_count", 0)
        commits = commit_map.get(name, 0)
        has_live = 1 if r.get("homepage") else 0
        size_kb = r.get("size", 0)
        is_multi_lang = 1 if r.get("language") in ("Python", "TypeScript") else 0
        return (
            stars * 500
            + forks * 200
            + commits * 3
            + has_live * 120
            + is_multi_lang * 220
            + min(size_kb, 5000) * 0.05
        )

    return sorted(candidates, key=score, reverse=True)[:6]


def render_top_repos_svg(top_repos: list[dict[str, Any]], commit_map: dict[str, int], updated_label: str) -> str:
    repos_to_show = top_repos[:6]
    rows = max(1, (len(repos_to_show) + 1) // 2)
    svg_height = 68 + rows * 98
    cards = []
    for i, r in enumerate(repos_to_show):
        col = i % 2
        row = i // 2
        x = 20 + col * 425
        y = 58 + row * 98
        name = r["name"]
        lang = r.get("language") or "Multi"
        color = LANG_COLORS.get(lang, LANG_COLORS["Other"])
        stars = r.get("stargazers_count", 0)
        forks = r.get("forks_count", 0)
        commits = commit_map.get(name, 0)
        desc = (r.get("description") or "").strip()
        if not desc or desc == "...":
            desc = REPO_DESC_FALLBACKS.get(name, "Production full-stack & AI engineering project")
        if len(desc) > 58:
            desc = desc[:55].rstrip() + "..."
        live_badge = "LIVE" if r.get("homepage") else "REPO"
        badge_fill = "#064e3b" if r.get("homepage") else "#1e293b"
        badge_text = "#34d399" if r.get("homepage") else "#94a3b8"

        cards.append(
            f'  <g transform="translate({x}, {y})">\n'
            f'    <rect x="0" y="0" width="405" height="84" rx="8" fill="#131c31" stroke="#24324d" />\n'
            f'    <text x="16" y="25" class="repo-name">{html.escape(name)}</text>\n'
            f'    <rect x="342" y="11" width="48" height="19" rx="9.5" fill="{badge_fill}" />\n'
            f'    <text x="366" y="24" text-anchor="middle" style="font: 700 10px \'Segoe UI\', Ubuntu, Sans-Serif; fill: {badge_text};">{live_badge}</text>\n'
            f'    <text x="16" y="46" class="repo-desc">{html.escape(desc)}</text>\n'
            f'    <circle cx="22" cy="65" r="4.5" fill="{color}" />\n'
            f'    <text x="33" y="69" class="repo-meta">{html.escape(lang)}</text>\n'
            f'    <text x="140" y="69" class="repo-meta">★ {stars}   ⑂ {forks}   ● {commits} commits</text>\n'
            f'  </g>'
        )

    return f"""<svg width="870" height="{svg_height}" viewBox="0 0 870 {svg_height}" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Top Repositories Snapshot">
  <defs>
    <linearGradient id="bgTop" x1="0" y1="0" x2="870" y2="{svg_height}" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#0f172a" />
      <stop offset="100%" stop-color="#1a1b27" />
    </linearGradient>
  </defs>
  <style>
    .title {{ font: 700 17px 'Segoe UI', Ubuntu, Sans-Serif; fill: #70a5fd; }}
    .sub {{ font: 500 11px 'Segoe UI', Ubuntu, Sans-Serif; fill: #64748b; }}
    .repo-name {{ font: 700 14px 'Segoe UI', Ubuntu, Sans-Serif; fill: #38bdf8; }}
    .repo-desc {{ font: 400 11.5px 'Segoe UI', Ubuntu, Sans-Serif; fill: #cbd5e1; }}
    .repo-meta {{ font: 600 11px 'Segoe UI', Ubuntu, Sans-Serif; fill: #94a3b8; }}
  </style>
  <rect x="0.5" y="0.5" width="869" height="{svg_height - 1}" rx="10" fill="url(#bgTop)" stroke="#1e293b" />
  <text x="20" y="34" class="title">Top &amp; Best Repositories Snapshot</text>
  <text x="850" y="34" text-anchor="end" class="sub">Ranked by Stars, Commits &amp; Live Deployments · {html.escape(updated_label)}</text>
{chr(10).join(cards)}
</svg>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate GitHub profile stats SVGs.")
    parser.add_argument("--from-json", type=Path, help="Optional JSON snapshot to render from without API calls.")
    args = parser.parse_args()

    if args.from_json:
        snapshot = json.loads(args.from_json.read_text(encoding="utf-8"))
        stats = snapshot["stats"]
        lang_totals = snapshot["languages"]
        commit_map = snapshot["commits_by_repo"]
        repos = snapshot["repos"]
        updated_label = stats["updated_label"]
    else:
        user_data = get_json(f"https://api.github.com/users/{GITHUB_USER}")
        repos = fetch_all_repos(GITHUB_USER)

        lang_totals = {}
        commit_map = {}
        total_stars = 0
        total_forks = 0

        for repo in repos:
            name = repo["name"]
            total_stars += int(repo.get("stargazers_count", 0))
            total_forks += int(repo.get("forks_count", 0))

            langs = get_json(repo["languages_url"])
            for lang, byte_count in langs.items():
                lang_totals[lang] = lang_totals.get(lang, 0) + int(byte_count)

            commit_map[name] = fetch_repo_commit_count(GITHUB_USER, name, author=GITHUB_USER)

        contribs = fetch_contributions(GITHUB_USER)
        total_prs = fetch_search_count(f"author:{GITHUB_USER} type:pr")
        updated_label = dt.datetime.now(dt.timezone.utc).strftime("%b %d, %Y")

        stats = {
            "name": user_data.get("name") or GITHUB_USER,
            "public_repos": int(user_data.get("public_repos", len(repos))),
            "total_stars": total_stars,
            "total_forks": total_forks,
            "total_commits": sum(commit_map.values()),
            "total_contributions": contribs["total_contributions"],
            "active_days": contribs["active_days"],
            "current_streak": contribs["current_streak"],
            "total_prs": total_prs,
            "updated_label": updated_label,
        }

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    (ASSETS_DIR / "github-stats.svg").write_text(render_stats_svg(stats), encoding="utf-8")
    (ASSETS_DIR / "top-languages.svg").write_text(
        render_languages_svg(lang_totals, updated_label), encoding="utf-8"
    )
    top_repos = select_top_repos(repos, commit_map, GITHUB_USER)
    (ASSETS_DIR / "top-repos.svg").write_text(
        render_top_repos_svg(top_repos, commit_map, updated_label), encoding="utf-8"
    )

    summary = {
        "stats": stats,
        "languages": dict(sorted(lang_totals.items(), key=lambda x: x[1], reverse=True)),
        "commits_by_repo": dict(sorted(commit_map.items(), key=lambda x: x[1], reverse=True)),
        "top_repos": [r["name"] for r in top_repos],
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
