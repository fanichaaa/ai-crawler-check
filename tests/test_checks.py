"""The whole check, against the local test website."""

import pytest

from ai_crawler_check.cli import check_site
from ai_crawler_check.crawlers import CRAWLERS
from ai_crawler_check.decide import (
    ALLOWED, BLOCKED_BOTH, BLOCKED_ROBOTS, BLOCKED_SERVER, UNCLEAR,
)
from ai_crawler_check.fetch import BROWSER_USER_AGENT, Fetcher
from ai_crawler_check.report import summary_sentence

from conftest import NORMAL_PAGE


def run(site, path="/", timeout=5):
    """Check one page. Returns the site result and the results by crawler name."""
    checked = check_site(site.url + path, Fetcher(timeout=timeout, delay=0), {})
    return checked, {r.crawler.name: r for r in checked.results}


# --- The five main cases ----------------------------------------------------

def test_allowed(site):
    checked, results = run(site)
    assert [r.result for r in results.values()] == [ALLOWED] * 8
    assert summary_sentence(checked) == "All 8 AI crawlers can read this page."


def test_blocked_by_robots(site):
    site.robots = "User-agent: GPTBot\nDisallow: /\n"
    checked, results = run(site)
    assert results["GPTBot"].result == BLOCKED_ROBOTS
    assert '"Disallow: /" under "User-agent: GPTBot" (line 2)' in results["GPTBot"].reason
    assert results["ClaudeBot"].result == ALLOWED
    assert "GPTBot can't read this page, because robots.txt blocks it" in summary_sentence(checked)


def test_blocked_with_403(site):
    site.answers = {"Perplexity": (403, "Forbidden")}
    checked, results = run(site)
    assert results["PerplexityBot"].result == BLOCKED_SERVER
    assert results["Perplexity-User"].result == BLOCKED_SERVER
    assert "403" in results["PerplexityBot"].reason
    assert results["GPTBot"].result == ALLOWED
    assert summary_sentence(checked) == (
        "Perplexity can't read this page, because the server or firewall returns 403; "
        "OpenAI and Anthropic can read it."
    )


def test_blocked_by_both(site):
    site.robots = "User-agent: ClaudeBot\nDisallow: /\n"
    site.answers = {"ClaudeBot": (403, "Forbidden")}
    _, results = run(site)
    assert results["ClaudeBot"].result == BLOCKED_BOTH
    assert "Disallow: /" in results["ClaudeBot"].reason
    assert "403" in results["ClaudeBot"].reason


def test_failed_browser_request(site):
    site.robots = "User-agent: GPTBot\nDisallow: /\n"
    site.browser_answer = (403, "Forbidden")
    checked, results = run(site)
    assert [r.result for r in results.values()] == [UNCLEAR] * 8
    assert "browser request returned 403" in results["ClaudeBot"].reason
    # A known robots.txt block must still be visible in the reason.
    assert "robots.txt does block this crawler" in results["GPTBot"].reason
    # No crawler requests are sent if there is nothing to compare them with.
    assert {user_agent for _, user_agent in site.requests} == {BROWSER_USER_AGENT}


# --- Other kinds of server blocks -------------------------------------------

@pytest.mark.parametrize("status", [401, 403, 429, 503])
def test_block_statuses(site, status):
    site.answers = {"GPTBot": (status, "no")}
    _, results = run(site)
    assert results["GPTBot"].result == BLOCKED_SERVER
    assert ("--delay" in results["GPTBot"].reason) == (status == 429)


@pytest.mark.parametrize("status", [404, 500, 502, 504])
def test_other_errors_are_unclear(site, status):
    site.answers = {"GPTBot": (status, "error")}
    _, results = run(site)
    assert results["GPTBot"].result == UNCLEAR
    assert str(status) in results["GPTBot"].reason


@pytest.mark.parametrize("answer", [
    (200, "<title>Just a moment...</title>"),
    (200, NORMAL_PAGE, {"cf-mitigated": "challenge"}),
    (202, '<meta http-equiv="refresh" content="0;/.well-known/sgcaptcha/?r=1">'),
])
def test_challenge_pages(site, answer):
    site.answers = {"GPTBot": answer}
    _, results = run(site)
    assert results["GPTBot"].result == BLOCKED_SERVER
    assert "page (" in results["GPTBot"].reason


def test_challenge_for_browser_is_unclear(site):
    site.browser_answer = (200, "<title>Just a moment...</title>")
    _, results = run(site)
    assert results["GPTBot"].result == UNCLEAR


def test_long_article_about_captchas_is_not_a_challenge(site):
    article = NORMAL_PAGE * 4 + "<p>How px-captcha works</p>"
    site.browser_answer = (200, article)
    _, results = run(site)
    assert results["GPTBot"].result == ALLOWED


def test_much_smaller_page(site):
    site.answers = {"GPTBot": (200, "<p>Sorry, not for you.</p>")}
    checked, results = run(site)
    assert results["GPTBot"].result == BLOCKED_SERVER
    assert "much smaller" in results["GPTBot"].reason
    assert "GPTBot may be blocked" in summary_sentence(checked)


def test_crawler_timeout_is_unclear(site):
    site.slow_for = "GPTBot"
    _, results = run(site, timeout=0.5)
    assert results["GPTBot"].result == UNCLEAR
    assert "timed out" in results["GPTBot"].reason
    assert results["ClaudeBot"].result == ALLOWED


# --- robots.txt that can't be read ------------------------------------------

def test_robots_server_error_is_unclear(site):
    site.robots, site.robots_status = "error", 500
    site.answers = {"GPTBot": (403, "no")}
    _, results = run(site)
    assert results["ClaudeBot"].result == UNCLEAR
    assert results["GPTBot"].result == BLOCKED_SERVER  # this block is certain


# --- Redirects, user-request bots and what we send --------------------------

def test_robots_of_the_redirect_target_counts(site, make_site):
    other = make_site()
    other.robots = "User-agent: GPTBot\nDisallow: /new\n"
    site.redirects = {"/old": other.url + "/new"}
    _, results = run(site, "/old")
    assert results["GPTBot"].result == BLOCKED_ROBOTS
    assert other.url.removeprefix("http://") in results["GPTBot"].reason
    assert results["ClaudeBot"].result == ALLOWED


def test_note_for_bots_that_may_ignore_robots(site):
    site.robots = "User-agent: *\nDisallow: /\n"
    checked, results = run(site)
    assert "may ignore robots.txt" in results["Perplexity-User"].reason
    assert "may ignore robots.txt" not in results["PerplexityBot"].reason
    assert summary_sentence(checked) == (
        "GPTBot, OAI-SearchBot, Anthropic and PerplexityBot can't read this page, because "
        "robots.txt blocks it; robots.txt tells ChatGPT-User and Perplexity-User not to read "
        "this page, but these bots may ignore that."
    )


def test_each_page_request_is_sent_once(site):
    run(site)
    pages = [user_agent for path, user_agent in site.requests if path == "/"]
    assert pages == [BROWSER_USER_AGENT] + [c.user_agent for c in CRAWLERS]
