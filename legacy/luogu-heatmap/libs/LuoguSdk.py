import json
import urllib
import urllib.parse
from typing import Union, Tuple

import requests
from lxml import etree

from libs.lgtypes import NameColorStr, ProblemsDict, TimestampInt

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/103.0.0.0 Safari/537.36"


class LuoguSdkError(Exception):
    """洛谷bot错误类"""
    def __init__(self, etype: str, info: str, details: str):
       self.etype = etype
       self.info = info
       self.details = details
    def __str__(self):
        return f"{self.etype}-{self.details}"

def fetch_luogu_api(url: str, data: dict = None, more_headers: dict = None, csrf: str = None) -> dict:
    """处理洛谷API"""

    headers = {
        'user-agent': USER_AGENT,
        'x-requested-with': 'XMLHttpRequest'
    }
    if csrf is not None:
         headers.update({'x-csrf-token': csrf})
    if more_headers is not None: # 添加请求头信息
        headers.update(more_headers)
    
    cookies = {}

    # 获取API，进行一些错误处理
    try:
        if data is None:
            method = "GET"
            result = requests.get(
                url, 
                headers=headers, cookies=cookies
            )
        else:
            method = "POST"
            result = requests.post(
                url, 
                headers=headers, cookies=cookies, data=json.dumps(data)
            )
    except requests.exceptions.RequestException as err:
        raise RequestException()
        raise LuoguSdkError(
            etype = "NetworkError", info = f"请求API {urllib.parse.urlparse(url).path} 时发生错误",
            details = f"进行 GET {urllib.parse.urlparse(url).path} 时发生错误, {repr(err)}"
        )
    if result.status_code != 200:
        raise LuoguSdkError(
            etype = "HTTPError", info = f"请求API {urllib.parse.urlparse(url).path} 时发生错误",
            details = f"进行 {method} {urllib.parse.urlparse(url).path} 时发生错误, 错误的HTTP状态码 {result.status_code}"
        )

    return dict(json.loads(result.content.decode()))

def get_userinfo(uid: str) -> tuple[str, NameColorStr, ProblemsDict]:
    userdata = fetch_luogu_api("https://www.luogu.com.cn/user/898989?_contentOnly").get('currentData')
    # 所有通过的题目
    if userdata.get("passedProblems") is not None:
        passed_problems: ProblemsDict = dict([
            (
                i["pid"], {
                    'title': i.get("title"),
                    'difficulty': i.get("difficulty"),
                    'type': i.get("type"),
                }
            )
            for i in inj_data.get("passedProblems")
        ])
        return (userdata.get("user").get("name"), userdata.get("user").get("color"), passed_problems)
    else:
        raise LuoguSdkError(etype = "UserError",  info = "用户开启了“完全隐私保护”, 获取失败", details = "用户开启了“完全隐私保护”, 获取失败")