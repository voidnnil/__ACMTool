import json
import re
from dataclasses import dataclass

import requests
from bs4 import BeautifulSoup

from ..models.activity import DIFFICULTY_KEYS
from .errors import ActivityCrawlError

LUOGU_USER_PRACTICE_URL = "https://www.luogu.com.cn/user/{uid}/practice"
LUOGU_REQUEST_TIMEOUT_SECONDS = 25
LUOGU_DIFFICULTY_KEY_BY_INDEX = {
    index: difficulty_key for index, difficulty_key in enumerate(DIFFICULTY_KEYS)
}
_LUOGU_UID_PATTERN = re.compile(r"[0-9]{1,32}")


@dataclass(frozen=True, slots=True)
class LuoguPassedProblemData:
    problem_id: str
    difficulty_key: str


def _find_practice_payload(soup: BeautifulSoup) -> dict:
    for script in soup.find_all("script"):
        script_text = script.string if script.string is not None else script.get_text()
        stripped_text = script_text.strip()
        if not stripped_text.startswith("{"):
            continue
        try:
            embedded_data = json.loads(stripped_text)
        except (json.JSONDecodeError, TypeError):
            continue
        if (
            isinstance(embedded_data, dict)
            and embedded_data.get("instance") == "main"
            and embedded_data.get("template") == "user.show"
        ):
            return embedded_data
    raise ActivityCrawlError(
        "洛谷页面中未找到用户练习数据（instance=main、template=user.show）"
    )


def parse_luogu_practice_html(html: str) -> list[LuoguPassedProblemData]:
    if not isinstance(html, str) or not html.strip():
        raise ActivityCrawlError("洛谷练习页面内容为空")

    soup = BeautifulSoup(html, "html.parser")
    embedded_data = _find_practice_payload(soup)
    payload = embedded_data.get("data")
    if not isinstance(payload, dict):
        raise ActivityCrawlError("洛谷练习数据缺少 data 对象")
    if "passed" not in payload:
        raise ActivityCrawlError("洛谷练习数据缺少 data.passed 列表")
    raw_passed = payload["passed"]
    if not isinstance(raw_passed, list):
        raise ActivityCrawlError("洛谷练习数据的 data.passed 不是列表")

    problems_by_id: dict[str, LuoguPassedProblemData] = {}
    for index, raw_problem in enumerate(raw_passed, start=1):
        if not isinstance(raw_problem, dict):
            raise ActivityCrawlError(f"洛谷通过列表第 {index} 项不是对象")

        raw_problem_id = raw_problem.get("pid")
        if not isinstance(raw_problem_id, str) or not raw_problem_id.strip():
            raise ActivityCrawlError(f"洛谷通过列表第 {index} 项缺少有效 pid")
        problem_id = raw_problem_id.strip()
        if len(problem_id) > 64:
            raise ActivityCrawlError(f"洛谷通过列表第 {index} 项 pid 超过 64 个字符")

        raw_difficulty = raw_problem.get("difficulty")
        if isinstance(raw_difficulty, bool) or not isinstance(raw_difficulty, int):
            raise ActivityCrawlError(
                f"洛谷通过列表第 {index} 项 difficulty 不是整数编号"
            )
        difficulty_key = LUOGU_DIFFICULTY_KEY_BY_INDEX.get(raw_difficulty)
        if difficulty_key is None:
            raise ActivityCrawlError(
                f"洛谷通过列表第 {index} 项 difficulty 编号无效：{raw_difficulty!r}（应为 0-8）"
            )

        if problem_id not in problems_by_id:
            problems_by_id[problem_id] = LuoguPassedProblemData(
                problem_id=problem_id,
                difficulty_key=difficulty_key,
            )

    return list(problems_by_id.values())


def fetch_luogu_passed_problems(
    uid: str, *, session: requests.Session | None = None
) -> list[LuoguPassedProblemData]:
    if not isinstance(uid, str):
        raise ActivityCrawlError("洛谷 UID 必须为字符串")
    normalized_uid = uid.strip()
    if _LUOGU_UID_PATTERN.fullmatch(normalized_uid) is None:
        raise ActivityCrawlError("洛谷 UID 格式无效，应为 1-32 位数字")

    url = LUOGU_USER_PRACTICE_URL.format(uid=normalized_uid)
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }

    client = session if session is not None else requests.Session()
    owns_session = session is None
    try:
        try:
            response = client.get(
                url, headers=headers, timeout=LUOGU_REQUEST_TIMEOUT_SECONDS
            )
        except requests.RequestException as error:
            raise ActivityCrawlError(
                f"请求洛谷用户 {normalized_uid} 练习页面失败：{error}"
            ) from error

        if response.status_code != 200:
            raise ActivityCrawlError(
                f"洛谷用户 {normalized_uid} 练习页面返回状态码 {response.status_code}"
            )
        html = response.text
        if not isinstance(html, str) or not html.strip():
            raise ActivityCrawlError("洛谷用户练习页面返回了空内容")
        return parse_luogu_practice_html(html)
    finally:
        if owns_session:
            client.close()
