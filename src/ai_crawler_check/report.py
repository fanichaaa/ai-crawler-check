"""Shows the results: terminal table, plain-English sentence and CSV file."""

import csv
from dataclasses import dataclass, field

from rich import box
from rich.console import Console
from rich.table import Table
from rich.text import Text

from .crawlers import CRAWLERS, DATE_CHECKED
from .decide import (
    ALLOWED, BLOCKED_BOTH, BLOCKED_ROBOTS, BLOCKED_SERVER, UNCLEAR, CrawlerResult,
)
from .fetch import Page

LIMIT_NOTE = (
    "This tool only sends the crawler's name (user-agent) from your own internet "
    "connection. Websites that check the real IP address may treat the real "
    "crawler differently."
)

COLOURS = {
    ALLOWED: "green",
    BLOCKED_ROBOTS: "red",
    BLOCKED_SERVER: "red",
    BLOCKED_BOTH: "red",
    UNCLEAR: "yellow",
}

CSV_COLUMNS = [
    "checked_at", "url", "crawler", "company", "purpose", "result", "reason",
    "robots_state", "robots_rule", "browser_status", "browser_text_length",
    "crawler_status", "crawler_text_length", "user_agent_sent",
    "full_user_agent_published", "source", "source_checked", "note",
]


@dataclass
class SiteResult:
    """Everything we found out about one URL."""

    url: str
    checked_at: str
    browser: Page
    results: list[CrawlerResult] = field(default_factory=list)
    problem: str = ""  # why the whole URL could not be checked


# --- Plain-English sentence -------------------------------------------------

def _join(words: list[str]) -> str:
    """['a', 'b', 'c'] -> 'a, b and c'"""
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def _names(results: list[CrawlerResult]) -> str:
    """Use the company name if all its crawlers are in the list."""
    names = []
    for company in dict.fromkeys(r.crawler.company for r in results):
        found = [r.crawler.name for r in results if r.crawler.company == company]
        total = sum(c.company == company for c in CRAWLERS)
        names += [company] if len(found) == total else found
    return _join(names)


def summary_sentence(site: SiteResult) -> str:
    """One sentence about the whole website."""
    if site.problem:
        return f"We can't tell if AI crawlers can read this page, because {site.problem}."
    if all(r.result == ALLOWED for r in site.results):
        return f"All {len(site.results)} AI crawlers can read this page."

    # Put crawlers with the same result and the same cause together.
    groups: dict[tuple, list[CrawlerResult]] = {}
    for r in site.results:
        cause = r.cause
        if r.server_state == "possible block":
            # Page sizes differ a little per crawler, so leave the numbers out.
            cause = "their version of the page is much smaller than normal"
        # robots.txt is only a request to some bots, so they get their own part.
        ignores = r.result == BLOCKED_ROBOTS and r.crawler.may_ignore_robots
        groups.setdefault((r.result, cause, ignores), []).append(r)

    parts, allowed = [], ""
    for (result, cause, ignores), members in groups.items():
        names = _names(members)
        if result == ALLOWED:
            allowed = f"{names} can read it"
            continue
        if ignores:
            part = f"robots.txt tells {names} not to read this page, but this bot may ignore that"
            if len(members) > 1:
                part = part.replace("this bot", "these bots")
        elif result == BLOCKED_ROBOTS:
            part = f"{names} can't read this page, because robots.txt blocks it"
        elif result == BLOCKED_BOTH:
            part = f"{names} can't read this page, because robots.txt blocks it and {cause}"
        elif result == BLOCKED_SERVER and members[0].server_state == "possible block":
            part = f"{names} may be blocked, because {cause}"
        elif result == BLOCKED_SERVER:
            part = f"{names} can't read this page, because {cause}"
        else:
            part = f"the result for {names} is unclear, because {cause}"
        parts.append(part)

    if allowed:
        parts.append(allowed)
    sentence = "; ".join(parts)
    if not sentence.startswith("robots.txt"):  # a file name stays in lower case
        sentence = sentence[0].upper() + sentence[1:]
    return sentence + "."


# --- Terminal ---------------------------------------------------------------

def print_site(console: Console, site: SiteResult) -> None:
    # Text(...) makes rich print website text as it is, without reading any
    # [brackets] in it as colour codes.
    table = Table(title=Text(site.url), box=box.ROUNDED, show_lines=True, title_justify="left")
    for heading in ("Crawler", "Company", "Purpose", "Result", "Reason"):
        table.add_column(heading, overflow="fold")
    for r in site.results:
        name = r.crawler.name
        if not r.crawler.full_string_published:
            name += "\n(name only)"
        table.add_row(
            Text(name), r.crawler.company, r.crawler.purpose,
            Text(r.result, style=COLOURS[r.result]), Text(r.reason),
        )
    console.print(table)
    console.print(Text("In short: " + summary_sentence(site), style="bold"))
    console.print()


def print_notes(console: Console) -> None:
    console.print(Text("Please note: " + LIMIT_NOTE))
    console.print(Text(
        '"Name only": the company does not publish a full user-agent string, so '
        "the tool sends only the confirmed crawler name."
    ))
    console.print(Text(f"Crawler details last checked in the official docs: {DATE_CHECKED}."))


# --- CSV --------------------------------------------------------------------

def write_csv_rows(writer: csv.DictWriter, site: SiteResult) -> None:
    def status(page):
        return "" if page is None else page.status or page.error

    def length(page):
        return "" if page is None or page.status is None else page.text_length

    for r in site.results:
        writer.writerow({
            "checked_at": site.checked_at,
            "url": site.url,
            "crawler": r.crawler.name,
            "company": r.crawler.company,
            "purpose": r.crawler.purpose,
            "result": r.result,
            "reason": r.reason,
            "robots_state": r.robots.state,
            "robots_rule": r.robots.rule,
            "browser_status": status(site.browser),
            "browser_text_length": length(site.browser),
            "crawler_status": status(r.page),
            "crawler_text_length": length(r.page),
            "user_agent_sent": r.crawler.user_agent if r.page else "",
            "full_user_agent_published": "yes" if r.crawler.full_string_published else "no",
            "source": r.crawler.source,
            "source_checked": DATE_CHECKED,
            "note": LIMIT_NOTE,
        })
