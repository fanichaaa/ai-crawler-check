"""Reads robots.txt and finds the rule that blocks a crawler.

protego decides if a URL is blocked (wildcards and longest match). It can't tell
us WHICH rule did it, so we pick the right group of rules ourselves and then ask
protego about each rule on its own.
"""

import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from protego import Protego

from .fetch import Page

# Common misspellings that robots.txt parsers accept too.
DISALLOW_SPELLINGS = {"disallow", "dissallow", "dissalow", "disalow", "diasllow", "disallaw"}
USER_AGENT_SPELLINGS = {"user-agent", "useragent", "user agent"}


@dataclass
class Rule:
    kind: str  # "Allow" or "Disallow"
    path: str
    line: int  # line number in robots.txt
    group: str = ""  # the user-agent this rule was written for


@dataclass
class Group:
    """One block of robots.txt: some user-agents and the rules for them."""

    agents: list[str] = field(default_factory=list)
    rules: list[Rule] = field(default_factory=list)


@dataclass
class RobotsFile:
    url: str
    groups: list[Group] = field(default_factory=list)
    note: str = ""  # for example "no robots.txt found (404)"
    unknown: bool = False  # True = we could not find out what the rules are


@dataclass
class RobotsResult:
    state: str  # "allowed", "blocked" or "unknown"
    detail: str
    rule: str = ""


def robots_url_for(page_url: str) -> str:
    """robots.txt always lives at the root of the website."""
    parts = urlsplit(page_url)
    return f"{parts.scheme}://{parts.netloc}/robots.txt"


def read_robots(page: Page, url: str) -> RobotsFile:
    """Turn the answer to the robots.txt request into a RobotsFile."""
    if page.error:
        return RobotsFile(url, unknown=True, note=f"robots.txt request {page.error}")
    if page.challenge:
        return RobotsFile(url, unknown=True, note=f"robots.txt shows a {page.challenge} page")
    if 200 <= page.status < 300:
        return RobotsFile(url, groups=parse_groups(page.body))
    if page.status in (404, 410):
        return RobotsFile(url, note=f"no robots.txt found ({page.status})")
    # The robots.txt standard (RFC 9309) says 4xx means "no rules" and 5xx means
    # "unknown". 429 only means "too many requests", so that is unknown too.
    if 400 <= page.status < 500 and page.status != 429:
        return RobotsFile(url, note=f"robots.txt returned {page.status}, which counts as no rules")
    return RobotsFile(url, unknown=True, note=f"robots.txt returned {page.status}")


def parse_groups(text: str) -> list[Group]:
    """Split robots.txt into groups of user-agents and rules."""
    groups: list[Group] = []
    previous_was_agent = False

    for number, line in enumerate(text.removeprefix("\ufeff").splitlines(), start=1):
        line = line.split("#")[0].strip()  # remove comments
        name, colon, value = line.partition(":")
        if not colon:
            continue
        name, value = name.strip().lower(), value.strip()

        if name in USER_AGENT_SPELLINGS:
            # User-agent lines directly below each other share one group.
            if not previous_was_agent:
                groups.append(Group())
            groups[-1].agents.append(_agent_name(value))
            previous_was_agent = True
        elif name in ("sitemap", "host"):
            continue  # these belong to the whole website, not to a group
        elif name:
            previous_was_agent = False
            # An empty "Disallow:" means "nothing is blocked", so skip it.
            if value and groups:
                if name == "allow":
                    groups[-1].rules.append(Rule("Allow", value, number))
                elif name in DISALLOW_SPELLINGS:
                    groups[-1].rules.append(Rule("Disallow", value, number))
    return groups


def _agent_name(value: str) -> str:
    """'GPTBot/1.0' -> 'gptbot'. Upper and lower case don't matter."""
    if value.startswith("*"):
        return "*"
    match = re.match(r"[A-Za-z_-]+", value)
    return match.group().lower() if match else ""


def rules_for(robots: RobotsFile, crawler_name: str) -> list[Rule]:
    """The rules this crawler must follow.

    If any group names the crawler, only those groups count. If not, the
    crawler follows the "User-agent: *" groups.
    """
    for wanted, label in ((crawler_name.lower(), crawler_name), ("*", "*")):
        matching = [group for group in robots.groups if wanted in group.agents]
        if matching:
            return [
                Rule(rule.kind, rule.path, rule.line, label)
                for group in matching
                for rule in group.rules
            ]
    return []


def _protego_blocks(rules: list[Rule], url: str) -> bool:
    lines = ["User-agent: *"] + [f"{rule.kind}: {rule.path}" for rule in rules]
    return not Protego.parse("\n".join(lines)).can_fetch(url, "any")


def check_robots(robots: RobotsFile, page_url: str, crawler_name: str) -> RobotsResult:
    """Is this crawler allowed to load this exact URL?"""
    if robots.unknown:
        return RobotsResult("unknown", robots.note)

    rules = rules_for(robots, crawler_name)
    if not _protego_blocks(rules, page_url):
        return RobotsResult("allowed", robots.note or "robots.txt allows this URL")

    # Blocked. Test each Disallow rule alone; the longest match is the winner.
    matches = [r for r in rules if r.kind == "Disallow" and _protego_blocks([r], page_url)]
    winner = max(matches, key=lambda rule: len(rule.path))
    # Remove strange characters, because this text comes from a website.
    path = "".join(c for c in winner.path if c.isprintable())[:200]
    rule = f'"{winner.kind}: {path}" under "User-agent: {winner.group}" (line {winner.line})'
    return RobotsResult("blocked", f"robots.txt on {urlsplit(robots.url).netloc} has {rule}", rule)
