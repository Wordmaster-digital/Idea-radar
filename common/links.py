"""Bounded public-page retrieval and link checks. Secrets are never sent to discovered sites."""
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
import ipaddress
import json
import re
import socket
import unicodedata
import urllib.error
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.request import Request, HTTPRedirectHandler, build_opener
from urllib.robotparser import RobotFileParser

AGENT = "IdeaRadarBot/2.0 (+https://github.com/Wordmaster-digital/Idea-radar)"
MAX_BYTES = 700_000
BLOCK_MARKERS = ("verify you are human", "access denied", "just a moment")


def public_url(url):
    try:
        p = urlsplit(url)
        if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password:
            return False
        if p.port not in (None, 80, 443):
            return False
        addresses = socket.getaddrinfo(p.hostname, p.port or (443 if p.scheme == "https" else 80))
        return bool(addresses) and all(ipaddress.ip_address(a[4][0]).is_global for a in addresses)
    except (ValueError, OSError):
        return False


def canonical(url):
    p = urlsplit(url.strip())
    query = "&".join(x for x in p.query.split("&") if x and not
                     x.split("=", 1)[0].lower().startswith(("utm_", "fbclid", "gclid")))
    return urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path or "/", query, ""))


class PublicRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not public_url(newurl):
            raise ValueError("비공개 주소로 이동")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def get(url, headers=None):
    if not public_url(url):
        raise ValueError("공개 웹 주소 아님")
    request = Request(url, headers={"User-Agent": AGENT, **(headers or {})})
    with build_opener(PublicRedirect()).open(request, timeout=12) as response:
        data = response.read(MAX_BYTES + 1)[:MAX_BYTES]
        charset = response.headers.get_content_charset()
        if not charset:
            match = re.search(rb'charset\s*=\s*["\x27]?([\w-]+)', data[:5000], re.I)
            charset = match[1].decode("ascii") if match else "utf-8"
        try:
            body = data.decode(charset, errors="replace")
        except LookupError:
            body = data.decode("utf-8", errors="replace")
        return {"url": canonical(response.url), "body": body, "type": response.headers.get_content_type()}


class PageText(HTMLParser):
    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base, self.parts, self.links, self.hidden, self.anchor = base, [], [], 0, None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ("head", "script", "style", "noscript"):
            self.hidden += 1
        if tag == "a" and attrs.get("href") and not self.hidden:
            self.anchor = [urljoin(self.base, attrs["href"]), []]

    def handle_endtag(self, tag):
        if tag in ("head", "script", "style", "noscript") and self.hidden:
            self.hidden -= 1
        if tag == "a" and self.anchor:
            self.links.append({"url": self.anchor[0], "title": " ".join(self.anchor[1]).strip()})
            self.anchor = None

    def handle_data(self, text):
        if not self.hidden and text.strip():
            self.parts.append(text.strip())
            if self.anchor:
                self.anchor[1].append(text.strip())


def _result(status, reason, url, text="", found=()):
    return {"ok": status == "ok", "status": status, "reason": reason, "url": url, "text": text, "links": list(found)}


def page(url, *, robots=True):
    """Honor crawler exclusion; never bypass login or captcha, never render scripts."""
    if not public_url(url):
        return _result("missing", "열 수 없는 주소", url)
    try:
        if robots:
            p = urlsplit(url)
            try:
                policy = RobotFileParser()
                policy.parse(get(urlunsplit((p.scheme, p.netloc, "/robots.txt", "", "")))["body"].splitlines())
                if not policy.can_fetch(AGENT, url):
                    return _result("blocked", "자동 수집 제한", url)
            except Exception:
                pass  # An unavailable robots.txt does not override a site's own access controls.
        response = get(url)
    except urllib.error.HTTPError as error:
        return _result("missing" if error.code in (404, 410) else "error", f"HTTP {error.code}", url)
    except Exception:
        return _result("error", "접속 확인 불가", url)
    if response["type"] not in ("text/html", "text/plain", "application/xhtml+xml"):
        return _result("blocked", "첨부·본문 별도 확인 필요", response["url"])
    parser = PageText(response["url"])
    parser.feed(response["body"])
    text = " ".join(parser.parts)
    if len(text) < 40 or any(marker in text[:1200].lower() for marker in BLOCK_MARKERS):
        return _result("blocked", "본문 접근 제한", response["url"])
    return _result("ok", "본문 조회됨", response["url"], text, parser.links)


def pages(urls):
    urls = list(dict.fromkeys(urls))[:60]
    with ThreadPoolExecutor(max_workers=5) as pool:
        return dict(zip(urls, pool.map(page, urls)))


def norm(text):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text or "").casefold())


def mentions(text, terms, minimum=2):
    usable = [norm(t) for t in terms if len(norm(t)) >= 2]
    if not usable:
        return False
    body = norm(text)
    return sum(term in body for term in usable) >= min(minimum, len(usable))


def verify(url, terms):
    """verified: page names the posting. unverified: we may not read it. invalid: it is not there."""
    result = page(url)
    if result["status"] == "ok":
        if mentions(result["text"], terms):
            return "verified", "확인됨", result["url"]
        return "invalid", "본문에 공고명 없음", result["url"]
    if result["status"] == "missing":
        return "invalid", result["reason"], result["url"]
    return "unverified", result["reason"], result["url"]
