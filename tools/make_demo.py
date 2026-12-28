"""Record the demo video, GIF and screenshot from the real app.

The app crawls fictional businesses on a local test server, so no real person's
address appears. Needs: pip install imageio-ffmpeg
Run: python tools/make_demo.py
"""

import random
import socket
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))

import imageio_ffmpeg
from PySide6.QtCore import QPoint, QPointF, QRectF, QSettings, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPixmap, QPolygonF


from email_extractor import core, files
from email_extractor.gui import ASSETS, MainWindow, make_app

W, H, FPS = 1920, 1080, 30
YELLOW, BLACK, WHITE, GREY = (QColor(c) for c in ("#FFD400", "#111111", "#FFFFFF", "#63635E"))
WIN_W, WIN_H, SCALE = 1200, 660, 1.36
WIN_X, WIN_Y = (W - WIN_W * SCALE) / 2, 150

NAMES = ("Northwind Bakery,Harbor Tools,Juniper Textiles,Copperline Electric,Bluefern Farms,"
         "Oakridge Timber,Lumen Glassworks,Saltbox Foods,Redwood Print,Granite Freight,"
         "Willow Ceramics,Ironbark Metals,Cedar Packaging,Maple Dairy,Foxglove Soap,"
         "Tidewater Boats,Sunfield Solar,Pinecrest Paper,Amber Roasters,Stonebridge Tiles,"
         "Hazel Linen,Riverbend Cycles,Kestrel Optics,Meadow Honey,Birchwood Toys,"
         "Slate Roofing,Clover Seeds,Falcon Couriers,Orchard Cider,Beacon Lighting,"
         "Marlow Leather,Pebble Audio,Thistle Knits,Anchor Rope,Dune Candles,"
         "Larkspur Paint,Quarry Stone,Summit Gear,Velvet Upholstery,Wren Stationery").split(",")
HOSTS = [n.lower().replace(" ", "-") + ".example" for n in NAMES]


class Demo(BaseHTTPRequestHandler):
    def do_GET(self):
        host = self.headers["Host"].split(":")[0]
        i = HOSTS.index(host)
        time.sleep(random.Random(host + self.path).uniform(0.05, 0.4))
        body, kind = None, "text/html"
        if self.path == "/robots.txt":
            body, kind = ("User-agent: *\nDisallow: /" if i in (9, 27) else ""), "text/plain"
        elif self.path == "/" and i != 33:
            body = '<a href="/contact">Contact</a> <a href="/about">About us</a>'
        elif self.path == "/contact" and i not in (5, 18):
            body = (f'<a href="mailto:info@{host}">Email us</a>' if i % 3 else f"hello [at] {host.replace('.', ' [dot] ')}")
        elif self.path == "/about" and i not in (5, 18):
            person = ("maya", "leo", "ines", "omar", "nora", "theo")[i % 6]
            body = f"<p>Orders: sales@{host}</p>" + (f"<p>{person}@{host}</p>" if i % 2 else "")
        self.send_response(404 if body is None else 200)
        self.send_header("Content-Type", kind)
        self.end_headers()
        self.wfile.write((body or "").encode())

    def log_message(self, *args):
        pass


def start_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Demo)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    real = socket.getaddrinfo

    def lookup(host, port, *args, **kwargs):
        if str(host).endswith(".example"):
            host, port = "127.0.0.1", server.server_port
        return real(host, port, *args, **kwargs)

    socket.getaddrinfo = lookup
    core.TLDS = core.TLDS | {"example"}
    core.mail_domain_status = lambda domain: "Valid"


def font(size, bold=False):
    f = QFont("Segoe UI")
    f.setPixelSize(size)
    f.setWeight(QFont.DemiBold if bold else QFont.Normal)
    return f


class Film:
    def __init__(self, path):
        self.frames = 0
        self.log = tempfile.TemporaryFile()
        self.pipe = subprocess.Popen(
            [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo",
             "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264",
             "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
             str(path)], stdin=subprocess.PIPE, stderr=self.log)

    def add(self, image, seconds=1 / FPS):
        data = bytes(image.constBits())
        for _ in range(max(1, round(seconds * FPS))):
            self.pipe.stdin.write(data)
            self.frames += 1

    def close(self):
        self.pipe.stdin.close()
        if self.pipe.wait():
            self.log.seek(0)
            raise SystemExit(self.log.read().decode())


def canvas(color=WHITE):
    image = QImage(W, H, QImage.Format_RGB32)
    image.fill(color)
    p = QPainter(image)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
    return image, p


def text(p, x, y, value, size, color=BLACK, bold=False, width=1700, align=Qt.AlignLeft):
    p.setFont(font(size, bold))
    p.setPen(color)
    p.drawText(QRectF(x, y, width, size * 1.5), align | Qt.AlignVCenter, value)


def card(lines, sub="", icon=False):
    image, p = canvas(YELLOW)
    y = 540 - (len(lines) * 110 + (70 if sub else 0) + (270 if icon else 0)) / 2
    if icon:
        p.drawPixmap(140, int(y), 220, 220, QPixmap(str(ASSETS / "icon.png")))
        y += 270
    for line in lines:
        text(p, 140, y, line, 84, bold=True)
        y += 110
    if sub:
        text(p, 140, y + 14, sub, 40)
    p.end()
    return image


def sheet(title, headers, rows, widths):
    """A plain spreadsheet view of a CSV file."""
    image, p = canvas()
    text(p, 140, 60, title, 48, bold=True)
    x0, y = 140, 180
    p.fillRect(QRectF(x0, y, sum(widths), 64), YELLOW)
    for row_no, row in enumerate([headers, *rows]):
        x = x0
        for value, width in zip(row, widths):
            text(p, x + 20, y + 11, value, 28, bold=row_no == 0, width=width - 30)
            x += width
        y += 64
        p.fillRect(QRectF(x0, y - 1, sum(widths), 1), QColor("#E4E4E0"))
    p.end()
    return image


def main():
    random.seed(1)
    start_server()
    app = make_app()
    tmp = Path(tempfile.mkdtemp())
    source, merged = tmp / "suppliers.csv", tmp / "websites-with-emails.csv"
    source.write_text("company,website\n" + "".join(
        f"{n},http://{h}\n" for n, h in zip(NAMES, HOSTS)), "utf-8")

    window = MainWindow(QSettings(str(tmp / "demo.ini"), QSettings.IniFormat))
    window.setAttribute(Qt.WA_DontShowOnScreen)
    window.setMinimumSize(0, 0)
    window.resize(WIN_W, WIN_H)
    window.spins["workers"].setValue(4)
    window.show()
    (ROOT / "marketing").mkdir(exist_ok=True)
    video = ROOT / "marketing" / "demo.mp4"
    film = Film(video)
    cursor = [QPointF(1500, 900)]

    def app_frame(caption, click=False):
        app.processEvents()
        image, p = canvas(QColor("#F5F5F1"))
        text(p, WIN_X, 44, caption, 46, bold=True)
        p.fillRect(QRectF(WIN_X - 1, WIN_Y - 1, WIN_W * SCALE + 2, WIN_H * SCALE + 2), QColor("#C9C9C3"))
        p.save()
        p.translate(WIN_X, WIN_Y)
        p.scale(SCALE, SCALE)
        window.render(p, QPoint(0, 0))
        p.restore()
        text(p, WIN_X, H - 30, "Demo: fictional businesses on a local test server", 18, GREY)
        c = cursor[0]
        if click:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 212, 0, 150))
            p.drawEllipse(c, 34, 34)
        p.setPen(QPen(WHITE, 2.5))
        p.setBrush(BLACK)
        p.drawPolygon(QPolygonF([c + QPointF(*d) for d in (
            (0, 0), (0, 32), (8, 25), (14, 38), (20, 35), (14, 23), (25, 23))]))
        p.end()
        return image

    def point_at(widget, caption, action=None, seconds=0.6):
        spot = widget.mapTo(window, QPoint(widget.width() // 2, widget.height() // 2))
        start, end = cursor[0], QPointF(WIN_X + spot.x() * SCALE, WIN_Y + spot.y() * SCALE)
        steps = round(seconds * FPS)
        for i in range(1, steps + 1):
            t = i / steps
            cursor[0] = start + (end - start) * (t * t * (3 - 2 * t))
            film.add(app_frame(caption))
        if action:
            film.add(app_frame(caption, True), 0.2)
            action()

    film.add(card(["Email Extractor"], "Find the contact emails that websites publish.", icon=True), 2.8)
    film.add(card(["You have 40 supplier websites.", "You need their contact emails."]), 2.8)
    film.add(sheet("suppliers.csv", ["company", "website"],
                   [[n, h] for n, h in list(zip(NAMES, HOSTS))[:12]], [640, 900]), 2.6)

    note = "1. Open your CSV. The website column is detected."
    film.add(app_frame(note), 0.6)
    point_at(window.open_btn, note, lambda: window.load_csv(source))
    film.add(app_frame(note), 1.8)

    note = "2. Set the pages, depth, speed and filters."
    for widget in (window.spins["max_pages"], window.spins["delay"], window.checks["verify_domains"]):
        point_at(widget, note, seconds=0.5)
        film.add(app_frame(note), 0.6)

    note = "3. Press Find emails. Contact pages are read first."
    point_at(window.start_btn, note, window.toggle_run)
    begun, next_frame = time.monotonic(), 0
    while window.worker:
        app.processEvents()
        if time.monotonic() - begun > 90:
            raise SystemExit("The demo crawl did not finish")
        # Recorded at double speed.
        if (time.monotonic() - begun) * FPS / 2 >= next_frame:
            film.add(app_frame(note + "  (2x speed)"))
            next_frame += 1
        time.sleep(0.004)
    film.add(app_frame("Every email, with the page it came from."), 2.6)
    shot = QImage(WIN_W * 2, WIN_H * 2, QImage.Format_RGB32)
    shot.setDevicePixelRatio(2)
    window.render(shot)
    (ROOT / "docs").mkdir(exist_ok=True)
    shot.save(str(ROOT / "docs" / "screenshot.png"))

    note = "4. Page, search and filter the results."
    table = window.emails
    point_at(table.buttons[2], note, table.buttons[2].click)
    film.add(app_frame(note), 0.9)
    point_at(table.search, note)
    for letter in "sales":
        table.search.setText(table.search.text() + letter)
        film.add(app_frame(note), 0.12)
    film.add(app_frame(note), 1.4)
    table.search.clear()

    note = "Sites that say no in robots.txt are skipped."
    point_at(window.tabs.tabBar(), note, lambda: window.tabs.setCurrentIndex(1))
    window.websites.filter.setCurrentText("Blocked")
    film.add(app_frame(note), 2.4)

    note = "5. Export. Your original file is never changed."
    point_at(window.merge_btn, note, lambda: files.save_merged(merged, *window.run_source, window.results))
    film.add(app_frame(note), 0.5)
    result = files.read_csv(merged)
    film.add(sheet("websites-with-emails.csv", ["company", "website", "emails"],
                   [[r[0], r[1].removeprefix("http://"), r[2].split(", ")[0]
                     + (f"  +{r[2].count(',')} more" if "," in r[2] else "")] for r in result.rows[:12]],
                   [420, 520, 700]), 3)
    film.add(card(["Runs on your computer.", "No account. No tracking."],
                  "Use it lawfully. Respect privacy laws and opt-outs."), 3)
    film.add(card(["Free and open source"],
                  "Made for you by @farisdev   github.com/farixdev", icon=True), 3.4)
    film.close()
    window.unsaved = False
    window.close()

    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-ss", "8.2",
                    "-t", "19", "-i", str(video), "-vf",
                    "fps=8,scale=960:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=64[p];"
                    "[b][p]paletteuse=dither=none", str(ROOT / "docs" / "demo.gif")], check=True)
    print(f"{film.frames / FPS:.1f}s video, {len(window.unique)} emails from {len(window.results)} websites")


if __name__ == "__main__":
    main()
