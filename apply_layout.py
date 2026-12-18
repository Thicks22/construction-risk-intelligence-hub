#!/usr/bin/env python3
"""Apply the shared navigation and footer to every page in site/.

The navigation lives in layout/nav.html and the shared footer links live in
layout/footer.html. Each page holds the markers

    <!-- NAV:START -->  ...  <!-- NAV:END -->
    <!-- FOOTER:START -->  ...  <!-- FOOTER:END -->

and this script rewrites only what is between them, so it is safe to run
repeatedly. It also marks the current page with aria-current="page".

    python3 apply_layout.py           rewrite pages in place
    python3 apply_layout.py --check   change nothing, exit 1 if any page is stale

Standard library only. It never touches data.js, generated feeds or the
<!-- traffic:begin --> block that refresh.py rewrites in traffic.html.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent
SITE = ROOT / "site"
NAV = (ROOT / "layout" / "nav.html").read_text().strip()
FOOTER = (ROOT / "layout" / "footer.html").read_text().strip()


def block(name):
    return re.compile(rf"(<!-- {name}:START -->)(.*?)(<!-- {name}:END -->)", re.S)


def page_path(href):
    """Reduce an href to the page file it points at (no query, no hash)."""
    path = href.split("#")[0].split("?")[0]
    return "index.html" if path in ("", "./") else path


def nav_for(page, text):
    """Return the nav markup with aria-current set for `page`."""
    # A link without a hash wins; otherwise the first link to the page.
    # The homepage only matches its bare "./" link, never its #anchors.
    hrefs = re.findall(r'<a href="([^"]+)"', NAV)
    candidates = [h for h in hrefs if page_path(h) == page]
    if page == "index.html":
        candidates = [h for h in candidates if h == "./"]
    elif any("#" not in h for h in candidates):
        candidates = [h for h in candidates if "#" not in h]
    current = candidates[0] if candidates else None
    out = NAV
    if current:
        out = out.replace(f'<a href="{current}">', f'<a href="{current}" aria-current="page">', 1)
        # Flag the dropdown that contains the current page.
        out = re.sub(
            r'<details class="nav-group">((?:(?!</details>).)*aria-current="page".*?)</details>',
            r'<details class="nav-group is-current">\1</details>', out, count=1, flags=re.S)
    if page != "index.html":
        title = re.search(r"<title>(.*?)</title>", text, re.S).group(1).split(" | ")[0]
        out += f'\n<p class="wrap meta breadcrumb"><a href="./">Home</a> &gt; {title}</p>'
    return out


def render(page, text):
    problems = []
    for name, content in (("NAV", nav_for(page, text)), ("FOOTER", FOOTER)):
        pattern = block(name)
        if not pattern.search(text):
            problems.append(f"{name} markers missing")
            continue
        text = pattern.sub(lambda m: f"{m.group(1)}\n{content}\n{m.group(3)}", text, count=1)
    return text, problems


def main():
    check = "--check" in sys.argv
    stale, failed = [], []
    for path in sorted(SITE.glob("*.html")):
        original = path.read_text()
        updated, problems = render(path.name, original)
        if problems:
            failed.append(f"{path.name}: {', '.join(problems)}")
        if updated != original:
            stale.append(path.name)
            if not check:
                path.write_text(updated)
    verb = "Out of date" if check else "Updated"
    print(f"{verb}: {', '.join(stale) if stale else 'none'}")
    for line in failed:
        print("PROBLEM:", line)
    return 1 if failed or (check and stale) else 0


if __name__ == "__main__":
    sys.exit(main())
