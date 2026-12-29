"""Loads pages with normal GET requests, and spots challenge/captcha pages."""

import time
from dataclasses import dataclass, field
from html.parser import HTMLParser

import requests

# A normal Chrome user-agent. This request is the comparison for all others.
BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# Stop downloading very large pages here (5 MB is plenty for a comparison).
MAX_BYTES = 5_000_000

# Text that appears in the HTML of well-known challenge pages.
CHALLENGE_MARKERS = {
    "_cf_chl_opt": "Cloudflare challenge",
    "<title>just a moment...</title>": "Cloudflare challenge",
    "<title>attention required! | cloudflare</title>": "Cloudflare block",
    "/.well-known/sgcaptcha/": "SiteGround captcha",
    "captcha-delivery.com": "DataDome captcha",
    "px-captcha": "HUMAN/PerimeterX captcha",
    "incapsula incident id": "Imperva block",
    "pardon our interruption": "Imperva challenge",
}

# Challenge pages contain very little text. A long page that happens to mention
# one of the markers (such as an article about captchas) is a real page.
CHALLENGE_MAX_TEXT = 3000


@dataclass
class Page:
    """What came back from one request."""

    url: str  # final address, after any redirects
    status: int | None = None  # None = we got no answer at all
    headers: dict = field(default_factory=dict)  # header names in lower case
    body: str = ""
    error: str = ""  # filled in when there was no usable answer

    @property
    def text_length(self) -> int:
        """Number of visible characters on the page."""
        if "html" not in self.headers.get("content-type", "html").lower():
            return len(self.body)  # for example a plain text file
        return len(visible_text(self.body))

    @property
    def challenge(self) -> str:
        """Name of the challenge page, or "" if this is not one."""
        if self.headers.get("cf-mitigated", "").lower() == "challenge":
            return "Cloudflare challenge"
        if self.headers.get("x-amzn-waf-action", "").lower() in ("challenge", "captcha"):
            return "AWS firewall challenge"
        html = self.body.lower()
        for marker, name in CHALLENGE_MARKERS.items():
            if marker in html and self.text_length < CHALLENGE_MAX_TEXT:
                return name
        return ""


class Fetcher:
    """Sends the requests, and waits `delay` seconds between them."""

    def __init__(self, timeout: float = 20, delay: float = 1):
        self.timeout = timeout
        self.delay = delay
        self._first_request = True

    def get(self, url: str, user_agent: str) -> Page:
        if not self._first_request:
            time.sleep(self.delay)
        self._first_request = False

        # Every request uses the same headers. Only the user-agent changes, so
        # a different answer must be caused by the user-agent (or by timing).
        headers = {
            "User-Agent": user_agent,
            "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }
        started = time.monotonic()
        try:
            with requests.get(
                url, headers=headers, timeout=self.timeout, stream=True
            ) as response:
                # Download in pieces, so a very slow or endless page can't
                # hold up the whole run.
                content = b""
                for piece in response.iter_content(65536):
                    content += piece
                    if len(content) >= MAX_BYTES:
                        break
                    if time.monotonic() - started > self.timeout:
                        raise requests.Timeout
                return Page(
                    url=response.url,
                    status=response.status_code,
                    headers={k.lower(): v for k, v in response.headers.items()},
                    body=content.decode("utf-8", errors="replace"),
                )
        except requests.RequestException as error:
            return Page(url=url, error=self._explain(error))

    def _explain(self, error: Exception) -> str:
        """Turn a technical error into a few plain words."""
        if isinstance(error, requests.Timeout) or "timed out" in str(error).lower():
            return f"timed out after {self.timeout:g} seconds"
        if isinstance(error, requests.exceptions.SSLError):
            return "failed because of an SSL certificate problem"
        if isinstance(error, requests.TooManyRedirects):
            return "failed because of too many redirects"
        if isinstance(error, requests.ConnectionError):
            return "could not connect to the website"
        return f"failed ({type(error).__name__})"


class _TextCollector(HTMLParser):
    """Collects the text of a page and skips code that visitors never see."""

    HIDDEN = ("script", "style", "noscript", "template")

    def __init__(self):
        super().__init__()
        self.pieces = []
        self.hidden_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.HIDDEN:
            self.hidden_depth += 1

    def handle_endtag(self, tag):
        if tag in self.HIDDEN and self.hidden_depth:
            self.hidden_depth -= 1

    def handle_data(self, data):
        if not self.hidden_depth:
            self.pieces.append(data)


def visible_text(html: str) -> str:
    collector = _TextCollector()
    collector.feed(html)
    # split + join turns line breaks and repeated spaces into single spaces.
    return " ".join(" ".join(collector.pieces).split())
