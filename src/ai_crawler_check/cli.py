"""The command line: reads the options and checks each URL."""

import argparse
import csv
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from rich.console import Console

from .crawlers import CRAWLERS
from .decide import browser_problem, decide
from .fetch import BROWSER_USER_AGENT, Fetcher, Page
from .report import CSV_COLUMNS, SiteResult, print_notes, print_site, write_csv_rows
from .robots import RobotsFile, RobotsResult, check_robots, read_robots, robots_url_for


class BadAddress(Exception):
    """The text we got is not a web address."""


def clean_url(text: str) -> str:
    """Add https:// if it is missing, and refuse things that are not URLs."""
    url = text.strip()
    if "://" not in url:
        url = "https://" + url
    try:
        parts = urlsplit(url)
    except ValueError:
        raise BadAddress("this is not a valid web address") from None
    if parts.scheme not in ("http", "https") or not parts.hostname or " " in url:
        raise BadAddress("this is not a valid web address")
    return url


def check_site(url: str, fetcher: Fetcher, robots_cache: dict[str, RobotsFile]) -> SiteResult:
    """Run all steps for one URL."""
    url = clean_url(url)
    checked_at = datetime.now().isoformat(timespec="seconds")

    def get_robots(page_url: str) -> RobotsFile:
        # Pages on the same website share one robots.txt, so load it only once.
        robots_url = robots_url_for(page_url)
        if robots_url not in robots_cache:
            answer = fetcher.get(robots_url, BROWSER_USER_AGENT)
            robots_cache[robots_url] = read_robots(answer, robots_url)
        return robots_cache[robots_url]

    # Step 1: robots.txt.
    addresses = [(url, get_robots(url))]

    # Step 2: the normal browser request.
    browser = fetcher.get(url, BROWSER_USER_AGENT)
    problem = browser_problem(browser)
    # If the page redirects (for example to www), check the new address too.
    if not problem and browser.url != url:
        addresses.append((browser.url, get_robots(browser.url)))

    site = SiteResult(url, checked_at, browser, problem=problem)
    for crawler in CRAWLERS:
        checks = [check_robots(robots, address, crawler.name) for address, robots in addresses]
        robots_result = _strictest(checks)
        # Step 3: the crawler request. Skipped if there is nothing to compare.
        page = None if problem else fetcher.get(url, crawler.user_agent)
        # Step 4: decide.
        site.results.append(decide(crawler, robots_result, browser, page))
    return site


def _strictest(checks: list[RobotsResult]) -> RobotsResult:
    """A block on any address counts first, then "unknown", then "allowed"."""
    order = {"blocked": 0, "unknown": 1, "allowed": 2}
    return min(checks, key=lambda check: order[check.state])


def failed_site(url: str, message: str) -> SiteResult:
    """An "Unclear" result for a URL that could not be checked at all."""
    browser = Page(url=url, error=message)
    site = SiteResult(url, datetime.now().isoformat(timespec="seconds"), browser, problem=message)
    unknown = RobotsResult("unknown", "robots.txt was not checked")
    for crawler in CRAWLERS:
        result = decide(crawler, unknown, browser, None)
        result.reason = message[0].upper() + message[1:] + "."
        site.results.append(result)
    return site


def read_url_file(path: str) -> list[str]:
    """One URL per line. Empty lines and lines starting with # are skipped."""
    lines = Path(path).read_text(encoding="utf-8-sig").splitlines()
    urls = [line.strip() for line in lines if line.strip() and not line.strip().startswith("#")]
    return list(dict.fromkeys(urls))  # removes duplicates, keeps the order


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai-crawler-check",
        description="Check if a website blocks AI crawlers, and if robots.txt or "
        "the server/firewall does it.",
    )
    parser.add_argument("url", nargs="?", help="one URL, for example https://example.com")
    parser.add_argument("--file", help="a text file with one URL per line")
    parser.add_argument("--timeout", type=float, default=20,
                        help="seconds to wait for each request (default: 20)")
    parser.add_argument("--delay", type=float, default=1,
                        help="seconds to wait between requests (default: 1)")
    parser.add_argument("--output", help="CSV file to create (default: results/<date and time>.csv)")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if bool(args.url) == bool(args.file):
        parser.error("give one URL, or a list with --file")
    if not args.timeout > 0:
        parser.error("--timeout must be more than 0")
    if not args.delay >= 0:
        parser.error("--delay can't be negative")

    try:
        urls = read_url_file(args.file) if args.file else [args.url]
    except (OSError, UnicodeDecodeError) as error:
        parser.error(f"can't read {args.file}: {error}")
    if not urls:
        parser.error(f"{args.file} contains no URLs")

    stamp = datetime.now().strftime("%Y-%m-%d-%H%M%S")
    output = Path(args.output or f"results/ai-crawler-check-{stamp}.csv")
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        # "x" creates a new file and refuses to overwrite an existing one.
        csv_file = output.open("x", newline="", encoding="utf-8-sig")
    except FileExistsError:
        parser.error(f"{output} already exists; choose another --output name")
    except OSError as error:
        parser.error(f"can't create {output}: {error}")

    console = Console()
    fetcher = Fetcher(timeout=args.timeout, delay=args.delay)
    robots_cache: dict[str, RobotsFile] = {}
    failed = 0

    with csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for number, url in enumerate(urls, start=1):
            console.print(f"Checking {number} of {len(urls)}...", style="dim")
            try:
                site = check_site(url, fetcher, robots_cache)
            except BadAddress as error:
                site = failed_site(url, str(error))
            except Exception as error:  # one bad URL must not stop the run
                site = failed_site(url, f"the tool hit an unexpected error: {error!r}")
            failed += bool(site.problem)
            print_site(console, site)
            write_csv_rows(writer, site)
            csv_file.flush()  # save now, so a stopped run keeps its results

    print_notes(console)
    console.print(f"\nCSV saved to: {output}", markup=False, highlight=False, soft_wrap=True)
    if failed:
        console.print(f"{failed} of {len(urls)} URLs could not be checked. See the reasons above.",
                      style="yellow")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
