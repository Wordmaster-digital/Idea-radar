"""Small text helpers shared by the radars: trimming, links, dates and posting identity."""
import hashlib
import re
from datetime import date

from . import links


def cut(value, limit):
    value = " ".join(str(value).split())
    return value if len(value) <= limit else value[: limit - 1] + "…"


def link(label, url):
    """Markdown link. Brackets in a title or address would otherwise break Discord and the PDF."""
    label = label.replace("[", "(").replace("]", ")")
    return f"[{label}]({url.replace('(', '%28').replace(')', '%29')})"


def fit_content(lines, limit=1900):
    lines, trimmed = list(lines), False
    while len("\n".join(lines)) > limit - 40:
        index = max((i for i, line in enumerate(lines) if line.startswith("· ")), default=None)
        if index is None:
            return "\n".join(lines)[:limit]
        lines.pop(index)
        trimmed = True
    if trimmed:
        lines.append("· 나머지 목록은 첨부 PDF에 있습니다")
    return "\n".join(lines)


def card_value(lines, tail, limit=450):
    """Embed field text. The body is trimmed to make room, so the closing link is never cut in half."""
    if len(tail) > limit - 100:
        tail = "링크는 첨부 PDF에 있습니다"
    body, room = "\n".join(lines), limit - len(tail) - 1
    return (body if len(body) <= room else body[: room - 1] + "…") + "\n" + tail


def iso_date(value):
    try:
        return date.fromisoformat(value) if value else None
    except (TypeError, ValueError):
        return None


def identity(*parts):
    return hashlib.sha256("|".join(links.norm(part) for part in parts).encode()).hexdigest()[:24]


def title_terms(organization, title, generic):
    words = [w for w in re.split(r"[\s·,/()\[\]]+", title)
             if len(links.norm(w)) >= 2 and links.norm(w) not in generic and not w.isdigit()]
    return [organization] + words[:4]
