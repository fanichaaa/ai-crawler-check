"""The AI crawlers this tool checks.

Everything here comes from each company's own documentation (see `source`).
When you re-check the documentation, update the facts AND DATE_CHECKED.
"""

from dataclasses import dataclass

DATE_CHECKED = "2026-12-29"

OPENAI_DOCS = "https://developers.openai.com/api/docs/bots"
ANTHROPIC_DOCS = (
    "https://support.claude.com/en/articles/8896518-does-anthropic-crawl-data-"
    "from-the-web-and-how-can-site-owners-block-the-crawler"
)
PERPLEXITY_DOCS = "https://docs.perplexity.ai/docs/resources/perplexity-crawlers"


@dataclass(frozen=True)
class Crawler:
    name: str  # the name used in robots.txt
    company: str
    purpose: str  # "Training", "Search" or "User request"
    user_agent: str  # what we send to the website
    source: str  # official page these facts come from
    # False = the company does not publish a full user-agent string, so we send
    # only the confirmed name instead of guessing the rest.
    full_string_published: bool = True
    # True = the company says this bot may not follow robots.txt, because a
    # person asked for the page.
    may_ignore_robots: bool = False


CRAWLERS = [
    # --- OpenAI -----------------------------------------------------------
    Crawler(
        name="GPTBot",
        company="OpenAI",
        purpose="Training",
        user_agent=(
            "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; "
            "GPTBot/1.4; +https://openai.com/gptbot"
        ),
        source=OPENAI_DOCS,
    ),
    Crawler(
        name="OAI-SearchBot",
        company="OpenAI",
        purpose="Search",
        user_agent=(
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36; compatible; "
            "OAI-SearchBot/1.4; +https://openai.com/searchbot"
        ),
        source=OPENAI_DOCS,
    ),
    Crawler(
        name="ChatGPT-User",
        company="OpenAI",
        purpose="User request",
        user_agent=(
            "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; "
            "ChatGPT-User/1.0; +https://openai.com/bot"
        ),
        source=OPENAI_DOCS,
        may_ignore_robots=True,  # docs: "robots.txt rules may not apply"
    ),
    # --- Anthropic --------------------------------------------------------
    # Anthropic confirms these three names, but publishes no full strings.
    Crawler(
        name="ClaudeBot",
        company="Anthropic",
        purpose="Training",
        user_agent="ClaudeBot",
        source=ANTHROPIC_DOCS,
        full_string_published=False,
    ),
    Crawler(
        name="Claude-SearchBot",
        company="Anthropic",
        purpose="Search",
        user_agent="Claude-SearchBot",
        source=ANTHROPIC_DOCS,
        full_string_published=False,
    ),
    Crawler(
        name="Claude-User",
        company="Anthropic",
        purpose="User request",
        user_agent="Claude-User",
        source=ANTHROPIC_DOCS,
        full_string_published=False,
    ),
    # --- Perplexity -------------------------------------------------------
    Crawler(
        name="PerplexityBot",
        company="Perplexity",
        purpose="Search",
        user_agent=(
            "Mozilla/5.0 (compatible; PerplexityBot/1.0; "
            "+https://perplexity.ai/perplexitybot)"
        ),
        source=PERPLEXITY_DOCS,
    ),
    Crawler(
        name="Perplexity-User",
        company="Perplexity",
        purpose="User request",
        user_agent=(
            "Mozilla/5.0 (compatible; Perplexity-User/1.0; "
            "+https://perplexity.ai/perplexity-user)"
        ),
        source=PERPLEXITY_DOCS,
        may_ignore_robots=True,  # docs: "generally ignores robots.txt rules"
    ),
]
