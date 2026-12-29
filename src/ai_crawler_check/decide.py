"""Turns the evidence into one of the five results."""

from dataclasses import dataclass

from .crawlers import Crawler
from .fetch import Page
from .robots import RobotsResult

ALLOWED = "Allowed"
BLOCKED_ROBOTS = "Blocked by robots.txt"
BLOCKED_SERVER = "Blocked by server or firewall"
BLOCKED_BOTH = "Blocked by both"
UNCLEAR = "Unclear"

# These answers mean "no" when the normal browser did get the page.
BLOCK_STATUSES = (401, 403, 429, 503)

# A crawler page with less than 30% of the browser's visible text counts as a
# possible block. This is our own starting value, not an official standard.
SMALL_PAGE_LIMIT = 0.30
# Below this many characters, comparing two page sizes says nothing useful.
MIN_TEXT_TO_COMPARE = 200


@dataclass
class ServerResult:
    state: str  # "allowed", "blocked", "possible block" or "unknown"
    detail: str


@dataclass
class CrawlerResult:
    crawler: Crawler
    result: str  # one of the five results above
    reason: str  # the full explanation
    cause: str  # short version, used in the plain-English sentence
    robots: RobotsResult
    server_state: str = ""
    page: Page | None = None  # None = no crawler request was sent


def browser_problem(browser: Page) -> str:
    """Why the browser request can't be used as a comparison ("" = it can)."""
    if browser.error:
        return f"the normal browser request {browser.error}"
    if browser.challenge:
        return f"the normal browser request got a {browser.challenge} page ({browser.status})"
    if not 200 <= browser.status < 300:
        return f"the normal browser request returned {browser.status}"
    return ""


def check_server(browser: Page, page: Page) -> ServerResult:
    """Compare the crawler's answer with the browser's answer."""
    if page.error:
        return ServerResult("unknown", f"the crawler request {page.error}")
    if page.challenge:
        return ServerResult(
            "blocked", f"the firewall shows a {page.challenge} page ({page.status})"
        )
    if page.status in BLOCK_STATUSES:
        return ServerResult("blocked", f"the server or firewall returns {page.status}")
    if not 200 <= page.status < 300:
        return ServerResult("unknown", f"the crawler request returned {page.status}")

    normal, crawler = browser.text_length, page.text_length
    if normal >= MIN_TEXT_TO_COMPARE and crawler < normal * SMALL_PAGE_LIMIT:
        return ServerResult(
            "possible block",
            f"the page is much smaller than the browser version "
            f"({crawler} instead of {normal} characters of text)",
        )
    return ServerResult("allowed", f"the page loads normally ({page.status})")


def decide(
    crawler: Crawler, robots: RobotsResult, browser: Page, page: Page | None
) -> CrawlerResult:
    """Combine the robots.txt check and the server check."""
    problem = browser_problem(browser)
    if problem or page is None:
        # Without a working comparison we can't judge the server's answer.
        server = ServerResult("unknown", problem or "no crawler request was sent")
    else:
        server = check_server(browser, page)

    robots_blocks = robots.state == "blocked"
    server_blocks = server.state in ("blocked", "possible block")

    if server.state == "unknown":
        result, cause = UNCLEAR, server.detail
        reason = server.detail
        if robots_blocks:
            reason += f". robots.txt does block this crawler: {robots.detail}"
    elif robots_blocks and server_blocks:
        result, cause = BLOCKED_BOTH, server.detail
        reason = f"{robots.detail}, and {server.detail}"
    elif robots_blocks:
        result, cause = BLOCKED_ROBOTS, "robots.txt blocks it"
        reason = robots.detail
    elif server_blocks:
        result, cause = BLOCKED_SERVER, server.detail
        reason = server.detail
        if robots.state == "unknown":
            reason += f". robots.txt is unclear: {robots.detail}"
    elif robots.state == "unknown":
        result, cause = UNCLEAR, robots.detail
        reason = f"{robots.detail}, but {server.detail}"
    else:
        result, cause = ALLOWED, server.detail
        reason = f"{robots.detail}, and {server.detail}"

    # Extra notes that help to read the result correctly.
    if server.state == "possible block":
        reason += ". This is a possible block, so check it by hand"
    if page and page.status == 429 and server_blocks:
        reason += ". 429 can also mean this tool was too fast, so try a longer --delay"
    if robots_blocks and crawler.may_ignore_robots:
        reason += f". {crawler.company} says {crawler.name} may ignore robots.txt"
    if page and page.url != browser.url and not page.error:
        reason += f". The crawler ended on a different address: {page.url}"

    if not reason.startswith("robots.txt"):  # a file name stays in lower case
        reason = reason[0].upper() + reason[1:]
    return CrawlerResult(crawler, result, reason + ".", cause, robots, server.state, page)
