# ai-crawler-check

A small command-line tool that shows whether a website blocks AI crawlers, and **where the block comes from**: `robots.txt`, or the server/firewall.

## What it does

For each URL, the tool:

1. Reads `robots.txt` and checks the rules for this exact URL.
2. Loads the page once as a normal browser. This is the comparison.
3. Loads the page once with the name (user-agent) of each AI crawler.
4. Compares the answers and gives one result per crawler.

| Result | Meaning |
|---|---|
| Allowed | robots.txt allows it and the page loads normally |
| Blocked by robots.txt | A rule in robots.txt says no. The tool shows the rule |
| Blocked by server or firewall | The page returns 401, 403, 429 or 503, shows a challenge or captcha page, or is much smaller than normal |
| Blocked by both | Both of the above |
| Unclear | The tool can't be sure, for example after a timeout. The reason is shown |

### Crawlers

| Company | Training | Search | User request |
|---|---|---|---|
| OpenAI | GPTBot | OAI-SearchBot | ChatGPT-User |
| Anthropic | ClaudeBot | Claude-SearchBot | Claude-User |
| Perplexity | - | PerplexityBot | Perplexity-User |

The names, user-agent strings, official source links and the date they were checked are all in [`crawlers.py`](src/ai_crawler_check/crawlers.py).

## Why it matters for AI search

AI search tools need to read your page before they can use it as a source. A website can block them without knowing it: robots.txt may look fine while the firewall quietly returns "403 Forbidden".

The purpose of each crawler matters too. Blocking a **training** crawler is often a choice. Blocking a **search** or **user request** crawler can make a page less visible in AI answers.

## Setup

You need Python 3.10 or newer. In the project folder, run:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

## How to use it

```bash
ai-crawler-check https://example.com
ai-crawler-check --file urls.txt
```

`urls.txt` has one URL per line. Empty lines and lines that start with `#` are skipped.

| Option | Meaning | Default |
|---|---|---|
| `--file` | A text file with one URL per line | |
| `--timeout` | Seconds to wait for each request | 20 |
| `--delay` | Seconds to wait between requests | 1 |
| `--output` | Name of the CSV file. Existing files are never overwritten | `results/ai-crawler-check-<date and time>.csv` |

The command ends with exit code 0 if every URL was checked, 1 if at least one could not be checked, and 2 if an option is wrong.

## Example

Part of the real output for `https://example.com` on 29 December 2026:

```text
│ GPTBot           │ OpenAI     │ Training     │ Allowed │ No robots.txt found (404), and the page loads     │
│                  │            │              │         │ normally (200).                                   │
...
In short: All 8 AI crawlers can read this page.
```

When a firewall blocks one company, the sentence looks like this (from the local test website):

```text
In short: Perplexity can't read this page, because the server or firewall returns 403; OpenAI and Anthropic can read it.
```

## Limits

- **The tool only sends the crawler's name from your own internet connection.** Websites that check the real IP address may treat the real crawler differently. A firewall may block this tool as a fake bot and still allow the real one, or the other way round. To be sure, check the server or firewall logs.
- **Anthropic does not publish full user-agent strings.** For its three crawlers the tool sends only the confirmed name, for example `ClaudeBot`. These rows are marked "name only".
- **Some bots may ignore robots.txt.** OpenAI and Perplexity say this about ChatGPT-User and Perplexity-User, because a person asked for the page. The tool adds a note.
- **"Much smaller" is an estimate.** It means less than 30% of the browser version's visible text. The 30% is my own starting value, not a standard. You can change it in [`decide.py`](src/ai_crawler_check/decide.py). Pages with less than 200 characters of text are not compared.
- **429 can mean the tool was too fast.** Try a longer `--delay`.
- **It does not run JavaScript**, so it can't see content that only appears after scripts run.
- **It checks access only.** It does not check "no AI training" preference signals, and "Allowed" does not mean that an AI tool will use or cite the page.
- **It never tries to get around a block or captcha.** It makes normal GET requests and reports what it sees.

## Tests

The tests use a small website that runs on your own computer, so they don't need the internet.

```bash
pip install -e ".[dev]"
pytest
```

## How I built it

I built this tool with Claude Code. I wrote the requirements and approved the plan. Claude Code checked the official crawler documentation, wrote the code and the tests, and ran them.
