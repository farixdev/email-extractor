import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from email_extractor import cli, core
from email_extractor.core import Settings, extract_emails, normalise_url, run_batch
from email_extractor.files import read_csv, read_exclusions, save_merged


def cf(email, key=0x42):
    return bytes([key, *(b ^ key for b in email.encode())]).hex()


@pytest.mark.parametrize("html, expected", [
    ('<a href="mailto:Sales%40Acme.com?subject=Hi">x</a>', {"sales@acme.com"}),
    ('<a href="mailto:a1@acme.com,b1@acme.com">x</a>', {"a1@acme.com", "b1@acme.com"}),
    (f'<span data-cfemail="{cf("info@acme.com")}">[email&#160;protected]</span>', {"info@acme.com"}),
    (f'<a href="/cdn-cgi/l/email-protection#{cf("info@acme.com")}">x</a>', {"info@acme.com"}),
    ("<p>info&#64;acme.com</p>", {"info@acme.com"}),
    ("<p>info [at] acme [dot] co [dot] uk</p>", {"info@acme.co.uk"}),
    ("<p>info(at)acme.com</p>", {"info@acme.com"}),
    ("<p>write to jane at acme dot com today</p>", {"jane@acme.com"}),
    ("<p>info<span>@</span>acme.com</p>", {"info@acme.com"}),
    ("<p>info@<wbr>acme.com</p>", {"info@acme.com"}),
    ("<b>info@acme.com</b><b>Phone</b>", {"info@acme.com"}),
    ("<p>Mail info@acme.com. Thanks</p>", {"info@acme.com"}),
    ("<p>info@acme.com.Call us</p>", {"info@acme.com"}),
    ('<script type="application/ld+json">{"a":[{"email":"mailto:hi\\u0040acme.com"}]}</script>', {"hi@acme.com"}),
    # Not addresses
    ('<img src="logo@2x.png"><p>logo@2x.png hero@3x.final.webp</p>', set()),
    ("<script>var x='track@acme.com'</script>", set()),
    ("<p>you@example.com name@email.com x@acme.notatld</p>", set()),
    ("<p>0123456789abcdef0123456789abcdef@acme.com</p>", set()),
    ("<p>We met at noon and left at ten.</p>", set()),
    ("<p>https://medium.com/@acme.com</p>", set()),
])
def test_extract(html, expected):
    assert set(extract_emails(html)) == expected


def test_best_source_wins():
    html = '<p>info@acme.com</p><a href="mailto:info@acme.com">x</a>'
    assert extract_emails(html) == {"info@acme.com": "Email link"}


@pytest.mark.parametrize("value, expected", [
    ("acme.com", "https://acme.com"), (" http://acme.com/a#b ", "http://acme.com/a"),
    ("", None), ("n/a", None), ("not a site", None), ("ftp://acme.com", None),
    ("info@acme.com", None), ("https://[bad", None), ("acme.com:abc", None),
])
def test_normalise(value, expected):
    assert normalise_url(value) == expected


PAGES = {
    "/": '<a href="/blog">Blog</a><a href="/contact">Contact</a><a href="/private">Team</a>'
         '<a href="http://elsewhere.invalid/">Out</a>',
    "/contact": '<a href="mailto:info@acme.com">Mail</a> jane@acme.com partner@other.org',
    "/blog": "writer@acme.com",
    "/private": "secret@acme.com",
    "/robots.txt": "User-agent: *\nDisallow: /private",
}


@pytest.fixture
def server():
    hits = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            if self.path == "/moved":
                self.send_response(302)
                self.send_header("Location", "/contact")
                self.end_headers()
                return
            body = PAGES.get(self.path)
            self.send_response(200 if body else 404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write((body or "gone@acme.com").encode())

        def log_message(self, *args):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    httpd.hits, httpd.url = hits, f"http://127.0.0.1:{httpd.server_port}"
    yield httpd
    httpd.shutdown()
    httpd.server_close()


def crawl(server, path="/", **options):
    cfg = Settings(**{"delay": 0, "verify_domains": False, **options})
    result, = run_batch([server.url + path], cfg).values()
    return result, {e.email for e in result.emails}


def test_crawl_obeys_robots(server):
    result, emails = crawl(server)
    assert emails == {"info@acme.com", "jane@acme.com", "partner@other.org", "writer@acme.com"}
    assert result.status == "Found" and "/private" not in server.hits


def test_contact_page_comes_first(server):
    result, emails = crawl(server, max_pages=2)
    assert "info@acme.com" in emails and "/blog" not in server.hits and result.pages == 2


def test_blocked_start_page_and_redirect_and_404(server):
    assert crawl(server, "/private")[0].status == "Blocked"
    assert "info@acme.com" in crawl(server, "/moved")[1]
    result, emails = crawl(server, "/nope")
    assert result.detail == "HTTP 404" and not emails


def test_filters(server):
    assert crawl(server, role_only=True)[1] == {"info@acme.com"}
    assert crawl(server, exclusions=frozenset({"acme.com"}))[1] == {"partner@other.org"}


def test_invalid_mail_domains_are_dropped(server, monkeypatch):
    monkeypatch.setattr(core, "mail_domain_status", lambda d: "Valid" if d == "acme.com" else "Invalid")
    assert "partner@other.org" not in crawl(server, verify_domains=True)[1]


def test_stop(server):
    stop = threading.Event()
    stop.set()
    result, = run_batch([server.url], Settings(), stop).values()
    assert result.status == "Stopped" and not server.hits


def test_csv_merge_keeps_input(tmp_path, server):
    src, out = tmp_path / "in.csv", tmp_path / "out.csv"
    src.write_text(f'Name;Company Website\n"A; B";{server.url}\nNone;\n', "utf-8")
    before = src.read_bytes()
    table = read_csv(src)
    assert table.guess_column() == "Company Website"
    results = run_batch([server.url], Settings(delay=0, verify_domains=False, role_only=True))
    save_merged(out, table, "Company Website", results)
    merged = read_csv(out)
    assert merged.rows[0] == ["A; B", server.url, "info@acme.com", "Found"]
    assert merged.rows[1] == ["None", "", "", ""] and src.read_bytes() == before


def test_exclusions_file(tmp_path):
    path = tmp_path / "x.txt"
    path.write_text("# note\n@Acme.com\nJane@other.org\n", "utf-8")
    assert read_exclusions(path) == {"acme.com", "jane@other.org"}


def test_cli(tmp_path, server, capsys):
    out = tmp_path / "out.json"
    assert cli.main([server.url, "-o", str(out), "--no-verify", "--delay", "0.2"]) == 0
    assert "info@acme.com" in out.read_text("utf-8")
    src = tmp_path / "in.csv"
    src.write_text(f"website\n{server.url}\n", "utf-8")
    with pytest.raises(SystemExit):
        cli.main([str(src), "-o", str(src)])
