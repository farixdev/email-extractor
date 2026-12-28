"""Command line interface."""

from __future__ import annotations

import argparse
import sys
import threading
from pathlib import Path

from . import APP_NAME, AUTHOR, AUTHOR_URL, __version__
from .core import Settings, run_batch
from .files import parse_list, read_csv, read_exclusions, save_emails, save_merged


def _number(kind, low, high):
    def check(value):
        number = kind(value)
        if not low <= number <= high:
            raise argparse.ArgumentTypeError(f"must be between {low} and {high}")
        return number
    return check


def build_parser() -> argparse.ArgumentParser:
    d = Settings()
    p = argparse.ArgumentParser(
        prog="email-extractor",
        description="Find publicly listed contact emails on websites.",
        epilog=f"Made for you by {AUTHOR} {AUTHOR_URL}. Use it lawfully: see ACCEPTABLE_USE.md.")
    p.add_argument("input", help="CSV file, or websites separated by commas")
    p.add_argument("-o", "--output", default="emails.csv", help="result file, .csv or .json (default: emails.csv)")
    p.add_argument("-c", "--column", help="CSV column with the websites (default: detected)")
    p.add_argument("--merge", action="store_true", help="write your original CSV with an emails column added")
    p.add_argument("--max-pages", type=_number(int, 1, 100), default=d.max_pages, help="pages per website (default: %(default)s)")
    p.add_argument("--depth", type=_number(int, 0, 5), default=d.depth, help="link hops from the start page (default: %(default)s)")
    p.add_argument("--workers", type=_number(int, 1, 32), default=d.workers, help="websites at the same time (default: %(default)s)")
    p.add_argument("--delay", type=_number(float, 0.2, 60), default=d.delay, help="seconds between requests to one website (default: %(default)s)")
    p.add_argument("--timeout", type=_number(float, 2, 120), default=d.timeout, help="seconds per request (default: %(default)s)")
    p.add_argument("--exclude", metavar="FILE", help="text file of emails and domains to leave out")
    p.add_argument("--role-only", action="store_true", help="keep only shared addresses such as info@ and sales@")
    p.add_argument("--same-domain", action="store_true", help="keep only addresses on the website's own domain")
    p.add_argument("--no-verify", action="store_true", help="skip the DNS check of mail domains")
    p.add_argument("--allow-bad-certs", action="store_true", help="read websites with invalid certificates (less safe)")
    p.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    return p


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    parser = build_parser()
    args = parser.parse_args(argv)
    table = column = None
    try:
        if Path(args.input).is_file():
            table = read_csv(args.input)
            column = args.column or table.guess_column()
            if column not in table.headers:
                parser.error("website column not found. Pass one with --column: " + ", ".join(table.headers))
            sites = [s for s in table.column(column) if s]
        elif args.input.lower().endswith((".csv", ".txt", ".tsv")):
            parser.error(f"file not found: {args.input}")
        else:
            sites = parse_list(args.input)
        exclusions = read_exclusions(args.exclude) if args.exclude else frozenset()
    except (OSError, ValueError) as err:
        parser.error(str(err))
    if args.merge and (table is None or args.output.lower().endswith(".json")):
        parser.error("--merge needs a CSV file as input and a .csv output")
    if table and Path(args.output).resolve() == Path(args.input).resolve():
        parser.error("choose an output file other than the input file")
    if not sites:
        parser.error("no websites found in the input")

    cfg = Settings(args.max_pages, args.depth, args.workers, args.delay, args.timeout,
                   not args.no_verify, args.role_only, args.same_domain,
                   args.allow_bad_certs, exclusions)
    stop, results, total = threading.Event(), {}, len(set(sites))

    def show(result):
        results[result.website] = result
        note = ", ".join(e.email for e in result.emails) or result.detail or result.status
        print(f"[{len(results)}/{total}] {result.website}: {note}", flush=True)

    worker = threading.Thread(target=run_batch, args=(sites, cfg, stop, show))
    worker.start()
    while worker.is_alive():
        try:
            worker.join(0.2)
        except KeyboardInterrupt:
            print("Stopping. Results so far will be saved.")
            stop.set()

    try:
        if args.merge:
            save_merged(args.output, table, column, results)
        else:
            save_emails(args.output, [results[s] for s in dict.fromkeys(sites) if s in results])
    except OSError as err:
        print(f"Could not save {args.output}: {err}", file=sys.stderr)
        return 1
    unique = {e.email for r in results.values() for e in r.emails}
    print(f"{len(unique)} unique emails from {total} websites. Saved to {args.output}")
    return 130 if stop.is_set() else 0
