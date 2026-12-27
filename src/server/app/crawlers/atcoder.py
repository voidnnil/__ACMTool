import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup

from ..models.activity import CONTEST_SERIES_KEYS
from .errors import ActivityCrawlError

ATCODER_HISTORY_URL = "https://atcoder.jp/users/{handle}/history?contestType=algo"
ATCODER_CONTESTS_URL = os.getenv("ATCODER_CONTESTS_URL") or "https://atcoder.jp/contests/"
ATCODER_REQUEST_TIMEOUT_SECONDS = 25
ATCODER_DATE_FORMAT = "%Y-%m-%d %H:%M:%S%z"
_CONCOURSE_HREF_PATTERN = re.compile(r"/contests/(abc|arc|agc)([0-9]+)/?")
_UPCOMING_CONTEST_HREF_PATTERN = re.compile(
    r"(?:https?://atcoder\.jp)?/contests/([^/?#]+)/?"
)
_UPCOMING_SERIES_PATTERN = re.compile(r"(abc|arc|agc|ahc)")
_DURATION_PATTERN = re.compile(r"([0-9]{1,3}):([0-9]{2})")
_NON_NEGATIVE_INTEGER_PATTERN = re.compile(r"[0-9]+")
_SIGNED_DIFF_PATTERN = re.compile(r"([+-])([0-9]+)")


@dataclass(frozen=True, slots=True)
class AtCoderContestRecord:
    contest_id: str
    contest_name: str
    series: str
    started_at: datetime
    rating_before: int | None
    rating_after: int | None


@dataclass(frozen=True, slots=True)
class AtCoderUpcomingContest:
    contest_id: str
    contest_name: str
    series: str
    starts_at_utc: datetime
    duration_minutes: int
    rated_range: str
    url: str


def _cell_text(cell) -> str:
    return cell.get_text(" ", strip=True)


def _atcoder_request_headers() -> dict[str, str]:
    return {
        "User-Agent": (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9,ja;q=0.8",
    }


def _match_contest_href(row) -> re.Match[str] | None:
    for anchor in row.find_all("a", href=True):
        match = _CONCOURSE_HREF_PATTERN.fullmatch(anchor.get("href", ""))
        if match is not None and match.group(1) in CONTEST_SERIES_KEYS:
            return match
    return None


def _parse_ended_at(raw_ended_at: str) -> datetime:
    try:
        return datetime.strptime(raw_ended_at, ATCODER_DATE_FORMAT)
    except (TypeError, ValueError) as error:
        raise ActivityCrawlError(
            f"AtCoder 历史记录日期格式无效：{raw_ended_at!r}"
        ) from error


def _parse_duration(raw_duration: str) -> timedelta:
    match = _DURATION_PATTERN.fullmatch(raw_duration)
    if match is None:
        raise ActivityCrawlError(
            f"AtCoder 历史记录比赛时长格式无效：{raw_duration!r}"
        )
    hours = int(match.group(1))
    minutes = int(match.group(2))
    if minutes >= 60:
        raise ActivityCrawlError(
            f"AtCoder 历史记录比赛时长分钟无效：{raw_duration!r}"
        )
    return timedelta(hours=hours, minutes=minutes)


def _parse_rating_after(raw_rating: str) -> int | None:
    if raw_rating in ("", "-"):
        return None
    if _NON_NEGATIVE_INTEGER_PATTERN.fullmatch(raw_rating) is None:
        raise ActivityCrawlError(
            f"AtCoder 历史记录 New Rating 格式无效：{raw_rating!r}"
        )
    return int(raw_rating)


def _parse_rating_diff(raw_diff: str) -> int | None:
    if raw_diff in ("", "-"):
        return None
    if raw_diff == "±0":
        return 0
    match = _SIGNED_DIFF_PATTERN.fullmatch(raw_diff)
    if match is None:
        raise ActivityCrawlError(
            f"AtCoder 历史记录 Diff 格式无效：{raw_diff!r}"
        )
    amount = int(match.group(2))
    return amount if match.group(1) == "+" else -amount


def _parse_upcoming_start_time(raw_start_time: str) -> datetime:
    try:
        start_time = datetime.strptime(raw_start_time, ATCODER_DATE_FORMAT)
    except (TypeError, ValueError) as error:
        raise ActivityCrawlError(
            f"AtCoder 未来比赛开始时间格式无效：{raw_start_time!r}"
        ) from error
    if start_time.tzinfo is None:
        raise ActivityCrawlError(
            f"AtCoder 未来比赛开始时间缺少时区：{raw_start_time!r}"
        )
    return start_time.astimezone(timezone.utc).replace(tzinfo=None)


def _parse_upcoming_duration_minutes(raw_duration: str) -> int:
    match = _DURATION_PATTERN.fullmatch(raw_duration)
    if match is None:
        raise ActivityCrawlError(
            f"AtCoder 未来比赛时长格式无效：{raw_duration!r}"
        )
    hours = int(match.group(1))
    minutes = int(match.group(2))
    if minutes >= 60:
        raise ActivityCrawlError(
            f"AtCoder 未来比赛时长分钟无效：{raw_duration!r}"
        )
    return hours * 60 + minutes


def parse_upcoming_atcoder_contests_html(
    html: str,
) -> list[AtCoderUpcomingContest]:
    if not isinstance(html, str) or not html.strip():
        raise ActivityCrawlError("AtCoder 比赛页面内容为空")

    soup = BeautifulSoup(html, "html.parser")
    container = soup.find("div", id="contest-table-upcoming")
    if container is None:
        raise ActivityCrawlError(
            "AtCoder 比赛页面中未找到 div#contest-table-upcoming"
        )
    table = container.find("table")
    if table is None:
        raise ActivityCrawlError("AtCoder 未来比赛区域中未找到表格")
    tbody = table.find("tbody")
    if tbody is None:
        raise ActivityCrawlError("AtCoder 未来比赛表格缺少 tbody")

    contests: list[AtCoderUpcomingContest] = []
    for row in tbody.find_all("tr", recursive=False):
        cells = row.find_all("td", recursive=False)
        if not cells:
            continue
        if len(cells) < 4:
            raise ActivityCrawlError(
                "AtCoder 未来比赛行字段不足，需要包含开始时间、比赛名称、"
                "时长、 Rated Range 四列"
            )

        start_time_element = cells[0].find("time")
        if start_time_element is None:
            raise ActivityCrawlError("AtCoder 未来比赛缺少开始时间")
        starts_at_utc = _parse_upcoming_start_time(
            start_time_element.get_text(" ", strip=True)
        )

        contest_link = None
        for anchor in cells[1].find_all("a", href=True):
            match = _UPCOMING_CONTEST_HREF_PATTERN.fullmatch(
                anchor.get("href", "")
            )
            if match is not None:
                contest_link = (match.group(1), anchor)
                break
        if contest_link is None:
            raise ActivityCrawlError("AtCoder 未来比赛缺少比赛链接")
        contest_id, anchor = contest_link
        contest_name = _cell_text(anchor)
        if not contest_name:
            raise ActivityCrawlError(
                f"AtCoder 未来比赛 {contest_id} 缺少比赛名称"
            )

        duration_minutes = _parse_upcoming_duration_minutes(
            _cell_text(cells[2])
        )
        series_match = _UPCOMING_SERIES_PATTERN.match(contest_id)
        series = series_match.group(1) if series_match else "other"
        contests.append(
            AtCoderUpcomingContest(
                contest_id=contest_id,
                contest_name=contest_name,
                series=series,
                starts_at_utc=starts_at_utc,
                duration_minutes=duration_minutes,
                rated_range=_cell_text(cells[3]),
                url=f"https://atcoder.jp/contests/{contest_id}",
            )
        )

    contests.sort(key=lambda contest: contest.starts_at_utc)
    return contests


def parse_atcoder_history_html(html: str) -> list[AtCoderContestRecord]:
    if not isinstance(html, str) or not html.strip():
        raise ActivityCrawlError("AtCoder 历史页面内容为空")

    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table", id="history")
    if table is None:
        raise ActivityCrawlError("AtCoder 历史页面中未找到 table#history")

    contests: list[AtCoderContestRecord] = []
    for row in table.find_all("tr"):
        cells = row.find_all(["td", "th"], recursive=False)
        if not cells or all(cell.name == "th" for cell in cells):
            continue

        contest_href_match = _match_contest_href(row)
        if contest_href_match is None:
            continue
        series, contest_number = contest_href_match.groups()
        if series not in CONTEST_SERIES_KEYS:
            continue
        if len(cells) < 7:
            raise ActivityCrawlError(
                f"AtCoder 历史记录 {series}{contest_number} 字段不足，"
                "需要包含 Date、Contest、Duration、Rank、Performance、"
                "New Rating、Diff 七列"
            )

        contest_name = _cell_text(cells[1])
        if not contest_name:
            raise ActivityCrawlError(
                f"AtCoder 历史记录 {series}{contest_number} 缺少比赛名称"
            )
        ended_at = _parse_ended_at(_cell_text(cells[0]))
        duration = _parse_duration(_cell_text(cells[2]))
        rating_after = _parse_rating_after(_cell_text(cells[5]))
        rating_diff = _parse_rating_diff(_cell_text(cells[6]))

        started_at = (
            (ended_at - duration)
            .astimezone(timezone.utc)
            .replace(tzinfo=None)
        )
        rating_before = (
            rating_after - rating_diff
            if rating_after is not None and rating_diff is not None
            else None
        )
        contests.append(
            AtCoderContestRecord(
                contest_id=f"{series}{contest_number}",
                contest_name=contest_name,
                series=series,
                started_at=started_at,
                rating_before=rating_before,
                rating_after=rating_after,
            )
        )

    return contests


def fetch_atcoder_history(
    handle: str, *, session: requests.Session | None = None
) -> list[AtCoderContestRecord]:
    if not isinstance(handle, str) or not handle.strip():
        raise ActivityCrawlError("AtCoder handle 不能为空")
    normalized_handle = handle.strip()
    encoded_handle = quote(normalized_handle, safe="")
    url = ATCODER_HISTORY_URL.format(handle=encoded_handle)
    headers = _atcoder_request_headers()

    client = session if session is not None else requests.Session()
    owns_session = session is None
    try:
        try:
            response = client.get(
                url, headers=headers, timeout=ATCODER_REQUEST_TIMEOUT_SECONDS
            )
        except requests.RequestException as error:
            raise ActivityCrawlError(
                f"请求 AtCoder 用户 {normalized_handle} 历史页面失败：{error}"
            ) from error

        if response.status_code != 200:
            raise ActivityCrawlError(
                f"AtCoder 用户 {normalized_handle} 历史页面返回状态码 "
                f"{response.status_code}"
            )
        html = response.text
        if not isinstance(html, str) or not html.strip():
            raise ActivityCrawlError("AtCoder 用户历史页面返回了空内容")
        return parse_atcoder_history_html(html)
    finally:
        if owns_session:
            client.close()


def fetch_upcoming_atcoder_contests(
    *, session: requests.Session | None = None
) -> list[AtCoderUpcomingContest]:
    client = session if session is not None else requests.Session()
    owns_session = session is None
    try:
        try:
            response = client.get(
                ATCODER_CONTESTS_URL,
                headers=_atcoder_request_headers(),
                timeout=ATCODER_REQUEST_TIMEOUT_SECONDS,
            )
        except requests.RequestException as error:
            raise ActivityCrawlError(
                f"请求 AtCoder 比赛列表页面失败：{error}"
            ) from error

        if response.status_code != 200:
            raise ActivityCrawlError(
                f"AtCoder 比赛列表页面返回状态码 {response.status_code}"
            )
        html = response.text
        if not isinstance(html, str) or not html.strip():
            raise ActivityCrawlError("AtCoder 比赛列表页面返回了空内容")
        return parse_upcoming_atcoder_contests_html(html)
    finally:
        if owns_session:
            client.close()
