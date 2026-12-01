#!/usr/bin/env python3
"""Rebuild the project list in README.md from the owner's public GitHub repos.

Only the text between the PROJECTS markers is replaced; the rest of the
README is hand-written and left alone. Forks, archived and empty repos and
this profile repo are skipped. Standard library only.
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime

USER = os.environ.get("GH_USER", "Kemboi14")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
README = "README.md"
START, END = "<!-- PROJECTS:START -->", "<!-- PROJECTS:END -->"
SHOWN = 8  # most recently updated, always visible; the rest are folded


def get(url, accept="application/vnd.github+json"):
    req = urllib.request.Request(url, headers={"Accept": accept})
    if TOKEN:
        req.add_header("Authorization", f"Bearer {TOKEN}")
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def fetch_repos():
    repos, page = [], 1
    while True:
        url = f"https://api.github.com/users/{USER}/repos?type=owner&sort=pushed&per_page=100&page={page}"
        batch = json.loads(get(url))
        if not batch:
            return repos
        repos += batch
        page += 1


def has_commits(r):
    # GitHub computes `size` lazily, so a freshly pushed repo can still say 0.
    if r["size"] > 0:
        return True
    try:
        get(f"https://api.github.com/repos/{r['full_name']}/commits?per_page=1")
        return True
    except urllib.error.HTTPError as e:
        if e.code == 409:  # "Git Repository is empty"
            return False
        raise


def shorten(text):
    text = text.strip().strip("\"'“”‘’").strip().rstrip(":").strip()
    cut = re.search(r"^(.{40,160}?[.!?])(\s|$)", text)
    text = cut.group(1) if cut else text
    return text if len(text) <= 160 else text[:157].rsplit(" ", 1)[0] + "..."


def readme_summary(r):
    """First prose sentence of the README, for repos without a description."""
    try:
        text = get(f"https://api.github.com/repos/{r['full_name']}/readme", "application/vnd.github.raw").decode("utf-8", "replace")
    except urllib.error.HTTPError:
        return ""
    # Group into paragraphs so a README that wraps its lines isn't cut mid-sentence.
    paras, cur = [], []
    for line in text.splitlines() + [""]:
        line = line.strip()
        if line:
            cur.append(line)
        elif cur:
            paras.append(" ".join(cur))
            cur = []
    for para in paras:
        if para.startswith(("#", "<", "!", "[!", "---", "|", "```", ">", "-", "* ", "=")):
            continue
        if re.match(r"^\d+[.)]\s", para) or "badge" in para or "shields.io" in para:
            continue
        if para.count(" · ") >= 2:  # a stack line like "Django · Odoo · PostgreSQL"
            continue
        para = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", para)  # links -> text
        para = re.sub(r"[*_`]", "", para).strip()
        if len(para) < 25:  # skip short taglines
            continue
        return shorten(para)
    return ""


def cell(text):
    return (text or "").replace("|", "\\|").replace("\n", " ").strip()


def row(r):
    # GitHub descriptions shorter than a phrase ("updated") are treated as missing.
    gh = (r["description"] or "").strip()
    desc = cell(shorten(gh) if len(gh) >= 15 else readme_summary(r)) or "—"
    lang = cell(r["language"]) or "—"
    updated = datetime.strptime(r["pushed_at"], "%Y-%m-%dT%H:%M:%SZ").strftime("%b %Y")
    return f"| [**{cell(r['name'])}**]({r['html_url']}) | {desc} | {lang} | {updated} |"


def render(repos):
    head = "| Project | Description | Language | Updated |\n|---|---|---|---|"
    rows = [row(r) for r in repos]
    out = [head, *rows[:SHOWN]]
    if rows[SHOWN:]:
        out += ["", "<details>", f"<summary>All {len(rows)} projects</summary>", "", head, *rows[SHOWN:], "", "</details>"]
    out += ["", f"<sub>Updated automatically from my public repositories. {len(rows)} projects.</sub>"]
    return "\n".join(out)


def main():
    repos = [
        r for r in fetch_repos()
        if not (r["fork"] or r["archived"] or r["name"].lower() == USER.lower()) and has_commits(r)
    ]
    text = open(README, encoding="utf-8").read()
    pattern = re.compile(re.escape(START) + r".*?" + re.escape(END), re.S)
    if not pattern.search(text):
        sys.exit(f"{README} has no {START} ... {END} markers")
    new = pattern.sub(lambda _: f"{START}\n{render(repos)}\n{END}", text)
    if new != text:
        open(README, "w", encoding="utf-8").write(new)
        print(f"README updated: {len(repos)} projects")
    else:
        print("README already up to date")


if __name__ == "__main__":
    main()
