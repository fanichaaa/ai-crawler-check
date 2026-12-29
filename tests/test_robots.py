"""robots.txt rules: groups, wildcards and longest match."""

import pytest

from ai_crawler_check.robots import RobotsFile, check_robots, parse_groups

SITE = "https://example.com"


def check(text, path="/page", name="GPTBot"):
    robots = RobotsFile(SITE + "/robots.txt", groups=parse_groups(text))
    return check_robots(robots, SITE + path, name)


@pytest.mark.parametrize("text, path, expected", [
    # wildcards
    ("User-agent: *\nDisallow: /*.pdf$", "/a/file.pdf", "blocked"),
    ("User-agent: *\nDisallow: /*.pdf$", "/a/file.pdf?x=1", "allowed"),
    ("User-agent: *\nDisallow: /*?sort=", "/shop?sort=price", "blocked"),
    # the longest matching rule wins, in any order
    ("User-agent: *\nDisallow: /shop\nAllow: /shop/open", "/shop/open/1", "allowed"),
    ("User-agent: *\nAllow: /shop\nDisallow: /shop/secret", "/shop/secret/1", "blocked"),
    # an empty Disallow blocks nothing
    ("User-agent: GPTBot\nDisallow:\n\nUser-agent: *\nDisallow: /", "/page", "allowed"),
    # a group with the crawler's name beats the * group
    ("User-agent: *\nDisallow: /\n\nUser-agent: gptbot\nAllow: /", "/page", "allowed"),
    # several user-agents can share one group
    ("User-agent: ClaudeBot\nUser-agent: GPTBot\nDisallow: /", "/page", "blocked"),
    # part of a name is not the same crawler
    ("User-agent: GPT\nDisallow: /", "/page", "allowed"),
    ("", "/page", "allowed"),
])
def test_rules(text, path, expected):
    assert check(text, path).state == expected


def test_shows_the_longest_blocking_rule():
    text = "# comment\nUser-agent: *\nDisallow: /shop\nDisallow: /shop/*/secret\n"
    result = check(text, "/shop/1/secret")
    assert result.rule == '"Disallow: /shop/*/secret" under "User-agent: *" (line 4)'
