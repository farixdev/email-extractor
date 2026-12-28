"""Extraction and crawling engine. No GUI code lives here."""

from __future__ import annotations

import heapq
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from functools import lru_cache
from importlib import resources
from urllib.parse import unquote, urldefrag, urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import dns.exception
import dns.resolver
import requests
import urllib3
from bs4 import BeautifulSoup

from . import REPO_URL, __version__

BOT_NAME = "EmailExtractor"
USER_AGENT = f"Mozilla/5.0 (compatible; {BOT_NAME}/{__version__}; +{REPO_URL})"
MAX_BYTES = 3 * 1024 * 1024
MAX_REDIRECTS = 5

TLDS = frozenset(
    resources.files(__package__).joinpath("tlds.txt").read_text("utf-8").split()
)

# Things like logo@2x.png look like addresses. Some of these are also real TLDs.
FILE_EXTENSIONS = frozenset(
    "png jpg jpeg gif svg webp avif bmp ico css js mjs map json xml woff woff2 ttf "
    "eot mp3 mp4 webm mov pdf zip html htm php".split()
)
PLACEHOLDER_DOMAINS = (
    "example.com example.org example.net domain.com yourdomain.com yoursite.com "
    "yourcompany.com mysite.com website.com sentry.io sentry.wixpress.com "
    "sentry-next.wixpress.com"
).split()
PLACEHOLDER_EMAILS = frozenset(
    "name@email.com your@email.com you@email.com email@email.com user@email.com "
    "your@mail.com name@company.com you@company.com email@address.com "
    "youremail@gmail.com yourname@gmail.com".split()
)
ROLE_NAMES = frozenset(
    "info contact hello hi sales support help helpdesk office admin administrator "
    "enquiries enquiry inquiries inquiry service services customerservice care "
    "billing accounts accounting finance press media marketing pr partners "
    "partnerships careers jobs hr recruitment legal privacy dpo compliance security "
    "abuse webmaster postmaster team mail email reception booking bookings "
    "reservations orders order shop store feedback general kontakt contacto "
    "contato noreply no-reply donotreply newsletter news events".split()
)
CONTACT_WORDS = re.compile(
    r"contact|kontakt|contacto|contato|impressum|imprint|get-?in-?touch|reach-?us", re.I
)
SECONDARY_WORDS = re.compile(
    r"about|team|staff|people|support|help|legal|privacy|company|office|location|press", re.I
)

EMAIL_RE = re.compile(
    r"(?<![A-Za-z0-9._%+\-/=])"
    r"([A-Za-z0-9](?:[A-Za-z0-9._%+'\-]{0,62}[A-Za-z0-9_+\-])?)"
    r"@((?:[A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,24})"
    r"(?![A-Za-z0-9\-@])"
)
_DOT = r"(?:\s*[\[({<]\s*(?:dot|\.)\s*[\])}>]\s*|\s+dot\s+|\.)"
BRACKETED_RE = re.compile(
    r"\b([A-Za-z0-9][A-Za-z0-9._%+\-]{0,63})\s*[\[({<]\s*(?:at|@)\s*[\])}>]\s*"
    rf"([A-Za-z0-9\-]{{1,63}}(?:{_DOT}[A-Za-z0-9\-]{{1,63}}){{1,5}})", re.I
)
SPOKEN_RE = re.compile(
    r"\b([A-Za-z0-9][A-Za-z0-9._%+\-]{0,63})\s+at\s+"
    r"([A-Za-z0-9\-]{1,63}(?:\s+dot\s+[A-Za-z0-9\-]{1,63}){1,5})\b", re.I
)

SOURCE_RANK = {"Email link": 0, "Protected link": 1, "Structured data": 2,
               "Page text": 3, "Obfuscated text": 4}


@dataclass
class Settings:
    max_pages: int = 8            # pages read per website
    depth: int = 2                # link hops from the start page
    workers: int = 8              # websites processed at the same time
    delay: float = 0.5            # seconds between requests to one website
    timeout: float = 10.0         # seconds per request
    verify_domains: bool = True   # drop addresses whose domain cannot get mail
    role_only: bool = False       # keep only info@, sales@, support@ ...
    same_domain_only: bool = False
    allow_bad_certs: bool = False
    exclusions: frozenset[str] = frozenset()  # emails or domains never returned


@dataclass
class FoundEmail:
    email: str
    source: str
    page: str
    is_role: bool
    domain_status: str = "Not checked"

    @property
    def kind(self) -> str:
        return "Role" if self.is_role else "Personal"


@dataclass
class SiteResult:
    website: str
    status: str = "No emails"
    detail: str = ""
    pages: int = 0
    emails: list[FoundEmail] = field(default_factory=list)


class FetchError(Exception):
    def __init__(self, status: str, detail: str):
        super().__init__(detail)
        self.status, self.detail = status, detail


# --------------------------------------------------------------- extraction

def clean_email(local: str, domain: str) -> str | None:
    """Return a normalised address, or None if it is not a plausible one."""
    local, labels = local.strip(".'").lower(), domain.lower().strip(".").split(".")
    if not local or len(local) > 64 or ".." in local:
        return None
    if labels[-1] in FILE_EXTENSIONS or re.fullmatch(r"\d+(\.\d+)?x", labels[0]):
        return None
    # "info@acme.com.Call us" (a missing space) still contains a usable address.
    last = domain.rsplit(".", 1)[-1]
    if len(labels) > 2 and last.istitle() and domain[:-len(last)].islower() and labels[-2] in TLDS:
        labels.pop()
    while len(labels) > 2 and labels[-1] not in TLDS:
        labels.pop()
    if len(labels) < 2 or labels[-1] not in TLDS:
        return None
    if any(not x or x[0] == "-" or x[-1] == "-" for x in labels):
        return None
    domain = ".".join(labels)
    email = f"{local}@{domain}"
    if email in PLACEHOLDER_EMAILS or any(under(domain, d) for d in PLACEHOLDER_DOMAINS):
        return None
    if re.fullmatch(r"[0-9a-f]{24,}", local):  # tracking and error-reporting keys
        return None
    return email


def under(domain: str, parent: str) -> bool:
    return domain == parent or domain.endswith("." + parent)


def is_role(email: str) -> bool:
    local = email.split("@")[0]
    return local in ROLE_NAMES or re.split(r"[.+_\-]", local)[0] in ROLE_NAMES


def decode_cfemail(value: str) -> str:
    """Decode the address in Cloudflare's data-cfemail attribute."""
    try:
        raw = bytes.fromhex(value)
        return bytes(b ^ raw[0] for b in raw[1:]).decode("utf-8")
    except (ValueError, IndexError):
        return ""


def _strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for v in node.values():
            yield from _strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from _strings(v)


def extract_emails(html: str | bytes | BeautifulSoup) -> dict[str, str]:
    """Return {email: source}, keeping the most reliable source for each."""
    soup = html if isinstance(html, BeautifulSoup) else BeautifulSoup(html, "html.parser")
    found: dict[str, str] = {}

    def add(text: str, source: str, pattern=EMAIL_RE):
        for local, domain in pattern.findall(text):
            if pattern is not EMAIL_RE:
                domain = re.sub(_DOT, ".", domain, flags=re.I)
            email = clean_email(local, domain)
            if email and SOURCE_RANK[source] < SOURCE_RANK.get(found.get(email, ""), 9):
                found[email] = source

    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href.lower().startswith("mailto:"):
            add(unquote(href[7:].split("?")[0]), "Email link")
        elif "/cdn-cgi/l/email-protection#" in href:
            add(decode_cfemail(href.split("#", 1)[1].split("?")[0]), "Protected link")
    for tag in soup.select("[data-cfemail]"):
        add(decode_cfemail(tag["data-cfemail"]), "Protected link")
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            for value in _strings(json.loads(tag.string or "")):
                add(value.removeprefix("mailto:"), "Structured data")
        except (ValueError, RecursionError):
            pass

    for tag in soup.find_all(["script", "style", "template"]):
        tag.extract()
    for tag in soup.find_all("wbr"):
        tag.unwrap()
    soup.smooth()

    text = re.sub(r"[\u200b\u200c\u200d\u2060\ufeff\u00ad]", "", soup.get_text(" "))
    add(text, "Page text")
    add(text, "Obfuscated text", BRACKETED_RE)
    add(text, "Obfuscated text", SPOKEN_RE)

    # Addresses split over tags: info<span>@</span>acme.com
    for node in soup.find_all(string=lambda s: s and "@" in s):
        parent = node.parent
        for _ in range(3):
            if parent is None:
                break
            joined = parent.get_text("").strip()
            if len(joined) > 120:
                break
            if EMAIL_RE.fullmatch(joined):
                add(joined, "Page text")
                break
            parent = parent.parent
    return found


@lru_cache(maxsize=20000)
def mail_domain_status(domain: str) -> str:
    """Ask DNS if a domain can receive mail: Valid, Invalid or Unknown."""
    try:
        answer = dns.resolver.resolve(domain, "MX", lifetime=5)
        # A single "." record is the domain saying it accepts no mail (RFC 7505).
        return "Valid" if any(str(r.exchange) != "." for r in answer) else "Invalid"
    except dns.resolver.NXDOMAIN:
        return "Invalid"
    except dns.resolver.NoAnswer:
        for kind in ("A", "AAAA"):  # mail falls back to the address record
            try:
                dns.resolver.resolve(domain, kind, lifetime=5)
                return "Valid"
            except dns.resolver.NoAnswer:
                continue
            except dns.exception.DNSException:
                return "Unknown"
        return "Invalid"
    except dns.exception.DNSException:
        return "Unknown"


# ----------------------------------------------------------------- crawling

def normalise_url(value: str) -> str | None:
    """Turn 'acme.com' or 'https://acme.com/x' into a URL, or None."""
    value = (value or "").strip().strip("<>\"'")
    if not value or re.search(r"\s", value):
        return None
    if "://" not in value:
        value = "https://" + value.lstrip("/")
    try:
        parts = urlsplit(value)
        host, _ = parts.hostname or "", parts.port
    except ValueError:
        return None
    if parts.scheme.lower() not in ("http", "https") or "@" in parts.netloc:
        return None
    if "." not in host and host != "localhost":
        return None
    return urldefrag(value).url


def bare_host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")


class SiteCrawler:
    """Reads one website, a page at a time, within the limits in Settings."""

    def __init__(self, settings: Settings, stop: threading.Event):
        self.cfg, self.stop = settings, stop
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
        })
        self.session.verify = not settings.allow_bad_certs
        self.robots: dict[str, RobotFileParser] = {}
        self.last_request = 0.0
        self.delay = settings.delay

    def _request(self, url: str) -> requests.Response:
        wait = self.last_request + self.delay - time.monotonic()
        if (wait > 0 and self.stop.wait(wait)) or self.stop.is_set():
            raise FetchError("Stopped", "Stopped by user")
        try:
            return self.session.get(url, timeout=self.cfg.timeout, stream=True,
                                    allow_redirects=False)
        except requests.exceptions.SSLError:
            raise FetchError("Failed", "Security certificate problem") from None
        except requests.exceptions.Timeout:
            raise FetchError("Failed", "Timed out") from None
        except requests.exceptions.ConnectionError:
            raise FetchError("Failed", "Could not connect") from None
        except (requests.exceptions.RequestException, ValueError):
            raise FetchError("Failed", "Request failed") from None
        finally:
            self.last_request = time.monotonic()

    def _body(self, resp: requests.Response) -> bytes:
        data, deadline = bytearray(), time.monotonic() + self.cfg.timeout * 3
        try:
            for chunk in resp.iter_content(32768):
                data += chunk
                if len(data) >= MAX_BYTES or time.monotonic() > deadline or self.stop.is_set():
                    break
        except requests.exceptions.RequestException:
            if not data:
                raise FetchError("Failed", "Connection dropped") from None
        finally:
            resp.close()
        return bytes(data)

    def _rules(self, url: str) -> RobotFileParser:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin in self.robots:
            return self.robots[origin]
        rules, target = RobotFileParser(), origin + "/robots.txt"
        for _ in range(MAX_REDIRECTS):
            resp = self._request(target)
            if resp.is_redirect:
                target = urljoin(target, resp.headers["location"])
                resp.close()
                continue
            break
        if resp.status_code == 200:
            text = self._body(resp).decode("utf-8-sig", "replace")
            rules.parse(text.splitlines())
        else:
            resp.close()
            if resp.status_code >= 500:
                raise FetchError("Failed", f"robots.txt unavailable (HTTP {resp.status_code})")
            rules.parse([])  # no robots.txt: nothing is off limits
        self.delay = max(self.delay, float(rules.crawl_delay(BOT_NAME) or 0))
        self.robots[origin] = rules
        return rules

    def fetch(self, url: str, host: str | None = None) -> tuple[str, BeautifulSoup]:
        """Get a page. With host set, redirects may not leave that host."""
        retried = False
        for _ in range(MAX_REDIRECTS + 2):
            if not self._rules(url).can_fetch(BOT_NAME, url):
                raise FetchError("Blocked", "Disallowed by robots.txt")
            resp = self._request(url)
            if resp.is_redirect:
                url = normalise_url(urljoin(url, resp.headers["location"])) or ""
                resp.close()
                if not url or (host and bare_host(url) != host):
                    raise FetchError("Failed", "Redirected away from the website")
                continue
            if resp.status_code in (429, 503) and not retried:
                retried = True
                after = resp.headers.get("retry-after", "")
                resp.close()
                self.stop.wait(min(int(after) if after.isdecimal() else 3, 15))
                continue
            if resp.status_code != 200:
                resp.close()
                raise FetchError("Failed", f"HTTP {resp.status_code}")
            kind = resp.headers.get("content-type", "text/html").lower()
            if "html" not in kind and "text/plain" not in kind:
                resp.close()
                raise FetchError("Failed", "Not a web page")
            charset = re.search(r"charset=[\"']?([\w\-]+)", kind)
            body = self._body(resp)
            return url, BeautifulSoup(body, "html.parser",
                                      from_encoding=charset.group(1) if charset else None)
        raise FetchError("Failed", "Too many redirects")

    def crawl(self, website: str) -> SiteResult:
        result = SiteResult(website)
        start = normalise_url(website)
        if not start:
            result.status, result.detail = "Failed", "Not a valid web address"
            return result
        try:
            try:
                first = self.fetch(start)
            except FetchError as err:
                if "://" in website or err.detail != "Could not connect":
                    raise
                first = self.fetch("http://" + start.removeprefix("https://"))
            self._walk(first, result)
        except FetchError as err:
            result.status, result.detail = err.status, err.detail
        finally:
            self.session.close()
        return result

    def _walk(self, first: tuple[str, BeautifulSoup], result: SiteResult) -> None:
        cfg, host = self.cfg, bare_host(first[0])
        found: dict[str, tuple[str, str]] = {}
        seen = {self._key(first[0])}
        queue: list[tuple[int, int, int, str]] = []  # priority, depth, order, url
        order, page, depth = 0, first, 0

        while True:
            url, soup = page
            result.pages += 1
            base = soup.find("base", href=True)
            root = urljoin(url, base["href"]) if base else url
            links = [(a["href"], a.get_text(" ", strip=True)[:80])
                     for a in soup.find_all("a", href=True)]
            for email, source in extract_emails(soup).items():
                old = found.get(email)
                if not old or SOURCE_RANK[source] < SOURCE_RANK[old[0]]:
                    found[email] = (source, url)

            if depth < cfg.depth:
                contact = False
                for href, label in links:
                    try:
                        link = urldefrag(urljoin(root, href.strip())).url
                        if urlsplit(link).scheme not in ("http", "https") or bare_host(link) != host:
                            continue
                    except ValueError:
                        continue
                    path = urlsplit(link).path
                    if path.rsplit(".", 1)[-1].lower() in FILE_EXTENSIONS - {"html", "htm", "php"}:
                        continue
                    if path.startswith("/cdn-cgi/"):
                        continue
                    hint = f"{path} {label}"
                    rank = 0 if CONTACT_WORDS.search(hint) else 1 if SECONDARY_WORDS.search(hint) else 2
                    contact |= rank == 0
                    if self._key(link) not in seen:
                        seen.add(self._key(link))
                        order += 1
                        heapq.heappush(queue, (rank, depth + 1, order, link))
                if depth == 0 and not contact:  # menus built by scripts hide the link
                    guess = urljoin(url, "/contact")
                    if self._key(guess) not in seen:
                        seen.add(self._key(guess))
                        heapq.heappush(queue, (0, 1, 0, guess))

            page = None
            while queue and result.pages < cfg.max_pages and page is None:
                _, depth, _, link = heapq.heappop(queue)
                try:
                    page = self.fetch(link, host)
                except FetchError as err:
                    if err.status == "Stopped":
                        result.status, result.detail = err.status, err.detail
                        queue.clear()
            if page is None:
                break

        result.emails = self._filter(found, host)
        if result.status != "Stopped":
            result.status = "Found" if result.emails else "No emails"

    @staticmethod
    def _key(url: str) -> str:
        p = urlsplit(url)
        return f"{bare_host(url)}:{p.port or ''}{p.path.rstrip('/')}?{p.query}"

    def _filter(self, found: dict[str, tuple[str, str]], host: str) -> list[FoundEmail]:
        cfg, kept = self.cfg, []
        for email, (source, page) in found.items():
            domain = email.split("@")[1]
            own = under(domain, host) or under(host, domain)
            if (cfg.role_only and not is_role(email)) or (cfg.same_domain_only and not own):
                continue
            if email in cfg.exclusions or any(under(domain, x) for x in cfg.exclusions):
                continue
            status = "Not checked"
            if cfg.verify_domains and not self.stop.is_set():
                status = mail_domain_status(domain)
                if status == "Invalid":
                    continue
            kept.append((not own, SOURCE_RANK[source], email,
                         FoundEmail(email, source, page, is_role(email), status)))
        return [item[3] for item in sorted(kept, key=lambda k: k[:3])]


def run_batch(websites, settings: Settings, stop: threading.Event | None = None, on_result=None):
    """Crawl websites in parallel. Returns {website: SiteResult}."""
    stop = stop or threading.Event()
    if settings.allow_bad_certs:
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    unique = list(dict.fromkeys(websites))
    results: dict[str, SiteResult] = {}

    def work(site: str) -> SiteResult:
        if stop.is_set():
            return SiteResult(site, "Stopped", "Stopped by user")
        try:
            return SiteCrawler(settings, stop).crawl(site)
        except Exception as err:  # one odd page must not end the whole run
            return SiteResult(site, "Failed", f"Unexpected error: {type(err).__name__}")

    with ThreadPoolExecutor(max_workers=max(1, settings.workers)) as pool:
        for future in as_completed([pool.submit(work, s) for s in unique]):
            result = future.result()
            results[result.website] = result
            if on_result:
                on_result(result)
    return results
