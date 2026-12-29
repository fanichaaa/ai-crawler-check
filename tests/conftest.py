"""A tiny website that runs on this computer only, so tests need no internet."""

import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

# A normal page with plenty of text (about 1,000 characters).
NORMAL_PAGE = "<html><body><h1>Hello</h1><p>" + "This is a normal page. " * 45 + "</p></body></html>"


class TestSite:
    """One test website. Change its settings to imitate different websites."""

    __test__ = False  # tells pytest that this class is not a test

    def __init__(self):
        self.robots = None  # text of robots.txt, or None for "not found"
        self.robots_status = 200
        # Answers per crawler name: (status, html) or (status, html, headers).
        self.answers = {}
        self.browser_answer = (200, NORMAL_PAGE)
        self.redirects = {}  # path -> new address
        self.slow_for = None  # this crawler has to wait 2 seconds
        self.requests = []  # list of (path, user-agent) that we received

        site = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                site._answer(self)

            def log_message(self, *args):
                pass  # keep the test output quiet

        # Port 0 means "pick any free port".
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        # 0.01 = look for the "stop" signal often, so each test ends quickly.
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()

    def _answer(self, request):
        user_agent = request.headers["User-Agent"]
        self.requests.append((request.path, user_agent))

        headers = {}
        if request.path == "/robots.txt":
            found = self.robots is not None
            status, body = (self.robots_status, self.robots) if found else (404, "")
        elif request.path in self.redirects:
            status, body, headers = 302, "", {"Location": self.redirects[request.path]}
        else:
            answer = self.browser_answer
            for name, special_answer in self.answers.items():
                if name in user_agent:
                    answer = special_answer
            status, body, *extra = answer
            headers = extra[0] if extra else {}
            if self.slow_for and self.slow_for in user_agent:
                time.sleep(2)

        try:
            request.send_response(status)
            request.send_header("Content-Type", "text/html; charset=utf-8")
            for name, value in headers.items():
                request.send_header(name, value)
            request.end_headers()
            request.wfile.write(body.encode())
        except (BrokenPipeError, ConnectionResetError):
            pass  # the tool stopped waiting (timeout test)


@pytest.fixture
def make_site():
    """Gives a test a function that starts test websites."""
    sites = []

    def start():
        sites.append(TestSite())
        return sites[-1]

    yield start
    for site in sites:
        site.server.shutdown()
        site.server.server_close()


@pytest.fixture
def site(make_site):
    return make_site()
