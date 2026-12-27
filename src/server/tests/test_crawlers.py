import json
from datetime import datetime

import pytest

from app.crawlers import (
    ActivityCrawlError,
    fetch_atcoder_history,
    fetch_luogu_passed_problems,
    parse_atcoder_history_html,
    parse_luogu_practice_html,
)


class _FakeResponse:
    def __init__(self, status_code: int, text: str):
        self.status_code = status_code
        self.text = text


class _FakeSession:
    def __init__(self, response: _FakeResponse):
        self.response = response
        self.calls: list[dict] = []
        self.closed = False

    def get(self, url, **kwargs):
        self.calls.append({"url": url, **kwargs})
        return self.response

    def close(self) -> None:
        self.closed = True


def _luogu_html(passed: list[dict]) -> str:
    payload = {
        "instance": "main",
        "template": "user.show",
        "status": 200,
        "data": {"passed": passed},
    }
    return f"<html><body><script>{json.dumps(payload, ensure_ascii=False)}</script></body></html>"


def _atcoder_row(
    *,
    ended_at: str,
    contest_id: str,
    duration: str = "01:40",
    new_rating: str = "-",
    diff: str = "-",
) -> str:
    return f"""
    <tr class="text-center">
      <td data-order="2024/01/01 00:00:00"><time class="fixtime fixtime-full">{ended_at}</time></td>
      <td class="text-left"><a href="/contests/{contest_id}">Contest {contest_id}</a>
        <a href="/contests/{contest_id}/submissions?f.User=voidname"><span></span></a></td>
      <td data-order="6000000">{duration}</td>
      <td data-order="100"><a href="#">100</a></td>
      <td>800</td>
      <td><img src="//img.atcoder.jp/assets/user/user-gray-1.png" class="user-rating-stage-m"><span>{new_rating}</span></td>
      <td data-search="[RATED]" data-order="55">{diff}</td>
      <td><a href="/users/voidname/history/share/{contest_id}"><span></span></a></td>
    </tr>
    """


def _atcoder_html(rows: list[str]) -> str:
    header = """
    <tr>
      <th>Date</th><th>Contest</th><th>Duration</th><th>Rank</th>
      <th>Performance</th><th>New Rating</th><th>Diff</th><th></th>
    </tr>
    """
    return (
        "<html><body><table id=\"history\" class=\"table\"><thead>"
        f"{header}</thead><tbody>{''.join(rows)}</tbody></table></body></html>"
    )


def test_parse_luogu_practice_maps_all_difficulties_and_types():
    passed = []
    types = ["P", "AT", "CF", "UVA", "B"]
    for difficulty in range(9):
        passed.append(
            {
                "type": types[difficulty % len(types)],
                "name": f"Problem {difficulty}",
                "difficulty": difficulty,
                "pid": f"P{difficulty}",
            }
        )
    passed.append(
        {
            "type": "P",
            "name": "duplicate",
            "difficulty": 8,
            "pid": "P0",
        }
    )

    problems = parse_luogu_practice_html(_luogu_html(passed))

    assert len(problems) == 9
    assert {
        problem.problem_id: problem.difficulty_key for problem in problems
    } == {
        "P0": "unknown",
        "P1": "red",
        "P2": "orange",
        "P3": "yellow",
        "P4": "green",
        "P5": "cyan",
        "P6": "blue",
        "P7": "purple",
        "P8": "black",
    }


@pytest.mark.parametrize(
    "passed",
    [
        [{"pid": "P1", "difficulty": 9}],
        [{"pid": "P1", "difficulty": True}],
        [{"pid": "P1", "difficulty": "1"}],
        [{"pid": "", "difficulty": 1}],
        [{"pid": "x" * 65, "difficulty": 1}],
    ],
)
def test_parse_luogu_practice_rejects_invalid_problem_data(passed):
    with pytest.raises(ActivityCrawlError):
        parse_luogu_practice_html(_luogu_html(passed))


def test_parse_luogu_practice_requires_embedded_payload():
    with pytest.raises(ActivityCrawlError, match="未找到用户练习数据"):
        parse_luogu_practice_html("<html><body>login</body></html>")

    with pytest.raises(ActivityCrawlError, match="缺少 data.passed"):
        parse_luogu_practice_html(
            '<script>{"instance":"main","template":"user.show","data":{}}</script>'
        )


def test_fetch_luogu_uses_supplied_session_and_encodes_uid():
    session = _FakeSession(
        _FakeResponse(200, _luogu_html([{"pid": "P1001", "difficulty": 1}]))
    )

    problems = fetch_luogu_passed_problems("898989", session=session)

    assert [problem.problem_id for problem in problems] == ["P1001"]
    assert session.calls[0]["url"] == (
        "https://www.luogu.com.cn/user/898989/practice"
    )
    assert session.calls[0]["timeout"]
    assert "User-Agent" in session.calls[0]["headers"]
    assert session.closed is False


def test_fetch_luogu_rejects_invalid_uid_before_request():
    session = _FakeSession(_FakeResponse(200, ""))

    with pytest.raises(ActivityCrawlError, match="UID 格式无效"):
        fetch_luogu_passed_problems("abc", session=session)

    assert session.calls == []


def test_parse_atcoder_history_filters_series_and_derives_fields():
    rows = [
        _atcoder_row(
            ended_at="2023-09-16 22:40:00+0900",
            contest_id="abc320",
            new_rating="54",
        ),
        _atcoder_row(
            ended_at="2024-01-27 22:40:00+0900",
            contest_id="abc338",
        ),
        _atcoder_row(
            ended_at="2024-03-02 22:40:00+0900",
            contest_id="abc343",
            new_rating="109",
            diff="+55",
        ),
        _atcoder_row(
            ended_at="2024-03-24 23:00:00+0900",
            contest_id="arc175",
            duration="02:00",
            new_rating="900",
            diff="-32",
        ),
        _atcoder_row(
            ended_at="2024-04-14 23:00:00+0900",
            contest_id="arc176",
            duration="02:00",
            new_rating="1200",
            diff="±0",
        ),
        _atcoder_row(
            ended_at="2024-05-01 22:40:00+0900",
            contest_id="ahc001",
            new_rating="1000",
        ),
    ]

    contests = parse_atcoder_history_html(_atcoder_html(rows))
    by_id = {contest.contest_id: contest for contest in contests}

    assert set(by_id) == {"abc320", "abc338", "abc343", "arc175", "arc176"}
    assert by_id["abc320"].series == "abc"
    assert by_id["abc320"].started_at == datetime(2023, 9, 16, 12, 0)
    assert by_id["abc320"].rating_before is None
    assert by_id["abc320"].rating_after == 54
    assert by_id["abc338"].rating_before is None
    assert by_id["abc338"].rating_after is None
    assert by_id["abc343"].rating_before == 54
    assert by_id["abc343"].rating_after == 109
    assert by_id["arc175"].started_at == datetime(2024, 3, 24, 12, 0)
    assert by_id["arc175"].rating_before == 932
    assert by_id["arc175"].rating_after == 900
    assert by_id["arc176"].rating_before == 1200
    assert by_id["arc176"].rating_after == 1200
    assert by_id["abc343"].contest_name == "Contest abc343"
    assert all(contest.contest_id != "ahc001" for contest in contests)


def test_parse_atcoder_history_requires_history_table():
    with pytest.raises(ActivityCrawlError, match="table#history"):
        parse_atcoder_history_html("<html><body>not found</body></html>")


def test_parse_atcoder_history_rejects_invalid_duration():
    rows = [
        _atcoder_row(
            ended_at="2024-03-02 22:40:00+0900",
            contest_id="abc343",
            duration="1h40",
        )
    ]

    with pytest.raises(ActivityCrawlError, match="时长格式无效"):
        parse_atcoder_history_html(_atcoder_html(rows))


def test_fetch_atcoder_history_uses_supplied_session():
    session = _FakeSession(
        _FakeResponse(
            200,
            _atcoder_html(
                [
                    _atcoder_row(
                        ended_at="2024-03-02 22:40:00+0900",
                        contest_id="abc343",
                        new_rating="109",
                        diff="+55",
                    )
                ]
            ),
        )
    )

    contests = fetch_atcoder_history("voidname", session=session)

    assert [contest.contest_id for contest in contests] == ["abc343"]
    assert session.calls[0]["url"] == (
        "https://atcoder.jp/users/voidname/history?contestType=algo"
    )
    assert session.closed is False

    error_session = _FakeSession(_FakeResponse(404, "not found"))
    with pytest.raises(ActivityCrawlError, match="返回状态码 404"):
        fetch_atcoder_history("missing", session=error_session)
