from datetime import datetime

import pytest
import requests

from app.crawlers import (
    ActivityCrawlError,
    fetch_upcoming_atcoder_contests,
    parse_upcoming_atcoder_contests_html,
)

UPCOMING_URL = "https://atcoder.jp/contests/"


def _upcoming_row(
    *,
    start_time: str,
    contest_id: str,
    name: str,
    duration: str = "01:40",
    rated_range: str = "- 1999",
    href: str | None = None,
) -> str:
    href = href or f"/contests/{contest_id}"
    return f"""
    <tr>
      <td class="text-center"><a href="https://example.com/time"><time class="fixtime fixtime-full">{start_time}</time></a></td>
      <td><span>Ⓐ</span><span>◉</span> <a href="{href}">{name}</a></td>
      <td class="text-center">{duration}</td>
      <td class="text-center">{rated_range}</td>
    </tr>
    """


def _page(upcoming_rows: list[str], other_rows: list[str] = ()) -> str:
    other_table = "".join(other_rows)
    return f"""
    <html><body>
      <div id="contest-table-permanent">
        <h3>Permanent Contests</h3>
        <table><tbody>{other_table}</tbody></table>
      </div>
      <div id="contest-table-upcoming">
        <h3>Upcoming Contests</h3>
        <table class="table">
          <thead><tr><th>Time</th><th>Contest</th><th>Duration</th><th>Rated Range</th></tr></thead>
          <tbody>{''.join(upcoming_rows)}</tbody>
        </table>
      </div>
      <div id="contest-table-recent">
        <h3>Recent Contests</h3>
        <table><tbody>{other_table}</tbody></table>
      </div>
      <div id="contest-table-daily">
        <h3>Daily Contests</h3>
        <table><tbody>{other_table}</tbody></table>
      </div>
    </body></html>
    """


def _unrelated_row(contest_id: str) -> str:
    return _upcoming_row(
        start_time="2026-01-01 21:00:00+0900",
        contest_id=contest_id,
        name=f"Unrelated {contest_id}",
    )


def test_parse_upcoming_contests_maps_fields_converts_utc_and_sorts():
    html = _page(
        [
            _upcoming_row(
                start_time="2027-01-10 21:00:00+0900",
                contest_id="arc235",
                name="ALGO ARTIS Programming Contest 2027 January",
                duration="02:00",
                rated_range="800 - 2399",
            ),
            _upcoming_row(
                start_time="2027-01-02 21:00:00+0900",
                contest_id="abc491",
                name="AtCoder Beginner Contest 491",
                duration="01:40",
                rated_range=" - 1999 ",
            ),
            _upcoming_row(
                start_time="2027-01-09 15:00:00+0900",
                contest_id="ahc077",
                name="AtCoder Heuristic Contest 077",
                duration="04:00",
                rated_range="All",
            ),
            _upcoming_row(
                start_time="2027-02-28 13:00:00+0900",
                contest_id="masters2027-qual",
                name="The 4th Masters Championship-qual-",
                duration="06:00",
                rated_range="-",
                href="https://atcoder.jp/contests/masters2027-qual",
            ),
            _upcoming_row(
                start_time="2027-01-03 21:00:00+0900",
                contest_id="agc081",
                name="AtCoder Grand Contest 081",
                duration="03:00",
                rated_range="2400 - ",
            ),
        ],
        other_rows=[_unrelated_row("abc999")],
    )

    contests = parse_upcoming_atcoder_contests_html(html)

    assert [contest.contest_id for contest in contests] == [
        "abc491",
        "agc081",
        "ahc077",
        "arc235",
        "masters2027-qual",
    ]
    assert all(contest.starts_at_utc.tzinfo is None for contest in contests)

    abc = contests[0]
    assert abc.contest_name == "AtCoder Beginner Contest 491"
    assert abc.series == "abc"
    assert abc.starts_at_utc == datetime(2027, 1, 2, 12, 0)
    assert abc.duration_minutes == 100
    assert abc.rated_range == "- 1999"
    assert abc.url == "https://atcoder.jp/contests/abc491"

    assert contests[1].series == "agc"
    assert contests[1].starts_at_utc == datetime(2027, 1, 3, 12, 0)
    assert contests[1].duration_minutes == 180
    assert contests[1].rated_range == "2400 -"

    assert contests[2].series == "ahc"
    assert contests[2].starts_at_utc == datetime(2027, 1, 9, 6, 0)
    assert contests[2].duration_minutes == 240
    assert contests[2].rated_range == "All"

    assert contests[3].series == "arc"
    assert contests[3].starts_at_utc == datetime(2027, 1, 10, 12, 0)

    other = contests[4]
    assert other.series == "other"
    assert other.starts_at_utc == datetime(2027, 2, 28, 4, 0)
    assert other.duration_minutes == 360
    assert other.rated_range == "-"
    assert other.url == "https://atcoder.jp/contests/masters2027-qual"


def test_parse_upcoming_contests_ignores_other_contest_tables():
    html = _page(
        [
            _upcoming_row(
                start_time="2027-01-02 21:00:00+0900",
                contest_id="abc491",
                name="ABC 491",
            )
        ],
        other_rows=[_unrelated_row("abc999"), _unrelated_row("arc999")],
    )

    contests = parse_upcoming_atcoder_contests_html(html)

    assert [contest.contest_id for contest in contests] == ["abc491"]


def test_parse_upcoming_contests_allows_empty_table():
    assert parse_upcoming_atcoder_contests_html(_page([])) == []


def test_parse_upcoming_contests_allows_empty_rated_range():
    html = _page(
        [
            _upcoming_row(
                start_time="2027-01-02 21:00:00+0900",
                contest_id="aalc002",
                name="AAL Contest 002",
                rated_range="",
            )
        ]
    )

    contests = parse_upcoming_atcoder_contests_html(html)

    assert contests[0].series == "other"
    assert contests[0].rated_range == ""


@pytest.mark.parametrize(
    ("html", "message"),
    [
        ("<html><body>no table</body></html>", "contest-table-upcoming"),
        (
            '<div id="contest-table-upcoming"><h3>Upcoming</h3></div>',
            "未找到表格",
        ),
        (
            '<div id="contest-table-upcoming"><table></table></div>',
            "tbody",
        ),
        (
            _page(
                [
                    """
                    <tr>
                      <td><time>2027-01-02 21:00:00+0900</time></td>
                      <td><a href="/contests/abc491">ABC 491</a></td>
                      <td>01:40</td>
                    </tr>
                    """
                ]
            ),
            "字段不足",
        ),
        (
            _page(
                [
                    """
                    <tr>
                      <td>2027-01-02 21:00:00+0900</td>
                      <td><a href="/contests/abc491">ABC 491</a></td>
                      <td>01:40</td>
                      <td>- 1999</td>
                    </tr>
                    """
                ]
            ),
            "缺少开始时间",
        ),
        (
            _page(
                [
                    _upcoming_row(
                        start_time="2027-01-02 21:00:00",
                        contest_id="abc491",
                        name="ABC 491",
                    )
                ]
            ),
            "开始时间格式无效",
        ),
        (
            _page(
                [
                    """
                    <tr>
                      <td><time>2027-01-02 21:00:00+0900</time></td>
                      <td>ABC 491</td>
                      <td>01:40</td>
                      <td>- 1999</td>
                    </tr>
                    """
                ]
            ),
            "缺少比赛链接",
        ),
        (
            _page(
                [
                    _upcoming_row(
                        start_time="2027-01-02 21:00:00+0900",
                        contest_id="abc491",
                        name="   ",
                    )
                ]
            ),
            "缺少比赛名称",
        ),
        (
            _page(
                [
                    _upcoming_row(
                        start_time="2027-01-02 21:00:00+0900",
                        contest_id="abc491",
                        name="ABC 491",
                        duration="1h40",
                    )
                ]
            ),
            "时长格式无效",
        ),
        (
            _page(
                [
                    _upcoming_row(
                        start_time="2027-01-02 21:00:00+0900",
                        contest_id="abc491",
                        name="ABC 491",
                        duration="01:60",
                    )
                ]
            ),
            "时长分钟无效",
        ),
    ],
)
def test_parse_upcoming_contests_rejects_malformed_page(html, message):
    with pytest.raises(ActivityCrawlError, match=message):
        parse_upcoming_atcoder_contests_html(html)


def test_parse_upcoming_contests_rejects_empty_content():
    for html in ("", "   "):
        with pytest.raises(ActivityCrawlError, match="内容为空"):
            parse_upcoming_atcoder_contests_html(html)


class _FakeResponse:
    def __init__(self, status_code: int, text: str):
        self.status_code = status_code
        self.text = text


class _FakeSession:
    def __init__(self, response: _FakeResponse | None = None, error=None):
        self.response = response
        self.error = error
        self.calls: list[dict] = []
        self.closed = False

    def get(self, url, **kwargs):
        self.calls.append({"url": url, **kwargs})
        if self.error is not None:
            raise self.error
        return self.response

    def close(self) -> None:
        self.closed = True


def test_fetch_upcoming_contests_uses_supplied_session_and_headers():
    html = _page(
        [
            _upcoming_row(
                start_time="2027-01-02 21:00:00+0900",
                contest_id="abc491",
                name="ABC 491",
            )
        ]
    )
    session = _FakeSession(_FakeResponse(200, html))

    contests = fetch_upcoming_atcoder_contests(session=session)

    assert [contest.contest_id for contest in contests] == ["abc491"]
    assert session.calls[0]["url"] == UPCOMING_URL
    assert session.calls[0]["timeout"]
    assert "User-Agent" in session.calls[0]["headers"]
    assert session.closed is False


def test_fetch_upcoming_contests_rejects_non_200_and_empty_response():
    error_session = _FakeSession(_FakeResponse(404, "not found"))
    with pytest.raises(ActivityCrawlError, match="返回状态码 404"):
        fetch_upcoming_atcoder_contests(session=error_session)

    empty_session = _FakeSession(_FakeResponse(200, "   "))
    with pytest.raises(ActivityCrawlError, match="空内容"):
        fetch_upcoming_atcoder_contests(session=empty_session)


def test_fetch_upcoming_contests_wraps_request_errors():
    session = _FakeSession(error=requests.ConnectionError("boom"))

    with pytest.raises(ActivityCrawlError, match="请求 AtCoder 比赛列表页面失败"):
        fetch_upcoming_atcoder_contests(session=session)
