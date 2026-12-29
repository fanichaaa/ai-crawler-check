"""The command itself: options, URL lists and the CSV file."""

import csv

import pytest

from ai_crawler_check.cli import main
from ai_crawler_check.report import LIMIT_NOTE


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def test_one_bad_url_does_not_stop_the_run(site, tmp_path, capsys):
    url_file = tmp_path / "urls.txt"
    # Port 1 is closed, so the first URL can't connect.
    url_file.write_text(f"# my list\nhttp://127.0.0.1:1/\n\nnot a url\n{site.url}/\n")
    output = tmp_path / "out.csv"

    exit_code = main(["--file", str(url_file), "--delay", "0", "--timeout", "5",
                      "--output", str(output)])

    assert exit_code == 1  # 1 = at least one URL could not be checked
    rows = read_csv(output)
    assert len(rows) == 3 * 8
    assert [r["result"] for r in rows] == ["Unclear"] * 16 + ["Allowed"] * 8
    assert "could not connect" in rows[0]["reason"]
    assert "not a valid web address" in rows[8]["reason"]
    screen = " ".join(capsys.readouterr().out.split())
    assert "2 of 3 URLs could not be checked" in screen
    assert LIMIT_NOTE in screen
    assert LIMIT_NOTE == rows[0]["note"]


def test_never_overwrites_a_file(site, tmp_path):
    output = tmp_path / "keep.csv"
    output.write_text("important")
    with pytest.raises(SystemExit):
        main([site.url, "--output", str(output)])
    assert output.read_text() == "important"
    assert site.requests == []


@pytest.mark.parametrize("arguments", [
    [], ["https://example.com", "--file", "urls.txt"], ["--file", "missing.txt"],
    ["https://example.com", "--timeout", "0"], ["https://example.com", "--delay", "-1"],
])
def test_wrong_options_give_an_error(arguments, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as error:
        main(arguments)
    assert error.value.code == 2
