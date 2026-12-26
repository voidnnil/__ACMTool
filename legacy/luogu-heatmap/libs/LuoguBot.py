import json
import urllib
import urllib.parse
from typing import Union, Tuple

import requests
from lxml import etree

class LuoguBotError(Exception):
    """洛谷bot错误类"""
    def __init__(self, etype: str, info: str, details: str):
       self.etype = etype
       self.info = info
       self.details = details
    def __str__(self):
        return f"LuoguBotError.{self.etype}: {self.details}"

class LuoguBot:
    """洛谷消息机器人

    洛谷消息机器人，提供获取/发送私信，获取犇犇(todo)等方法

    参数:
        uid(str): bot的用户id
        client_id(str): bot登录cookies里的__client_id
        user_agent(str): 浏览器请求头UserAgent
    """

    def __init__(self, uid: str = None, client_id: str = None, user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/103.0.0.0 Safari/537.36"):
        self.uid = uid
        self.client_id = client_id
        self.user_agent = user_agent
    
    def _handle_luogu_page(self, url: str) -> Tuple[str, dict, requests.Response]:
        """对luogu页面进行预处理
        
        参数:
            url(str): 页面地址
        返回值:
            返回一个包含csrf(str), 洛谷injection(dict)和请求结果(requests.Response)的元组
        """

        headers = {
            'user-agent': self.user_agent
        }
        cookies = {
            '__client_id': self.client_id,
            '_uid': self.uid
        }

        # 获取页面，进行一些错误处理
        try:
            result = requests.get(url, headers = headers, cookies = cookies)
        except requests.exceptions.RequestException as err:
            raise LuoguBotError(
                etype = "NetworkError", info = f"获取页面 {urllib.parse.urlparse(url).path} 时发生错误",
                details = f"进行 GET {urllib.parse.urlparse(url).path} 时发生错误, {repr(err)}"
            )
        if result.status_code != 200:
            raise LuoguBotError(
                etype = "HTTPError", info = f"获取页面 {urllib.parse.urlparse(url).path} 时发生错误",
                details = f"进行 GET {urllib.parse.urlparse(url).path} 时发生错误, 错误的HTTP状态码 {result.status_code}"
            )

        # 尝试获取到洛谷的 csrf-token
        raw_csrf = etree.HTML(result.text).xpath('/html/head/meta[@name="csrf-token"]/@content')
        if len(raw_csrf) != 1:
            raise LuoguBotError(
                etype = "CSRFError", info = f"在页面 {urllib.parse.urlparse(url).path} 获取 csrf-token 时发生错误",
                details = f"获取 csrf-token 时错误, 错误的 csrf-token 数量: {len(raw_csrf)}"
            )
        csrf = str(raw_csrf[0])

        # 尝试获取页面信息
        raw_inj  = etree.HTML(result.text).xpath('/html/head/script[1]/text()')
        if len(raw_inj) != 1:
            raise LuoguBotError(
                etype = "InjectionError", info = f"在页面 {urllib.parse.urlparse(url).path} 获取 injection 时发生错误",
                details = f"获取 injection 时错误, 错误的 injection 数量: {len(raw_csrf)}"
            )
        raw_inj_with_js = str(raw_inj[0])
        try:
            inj_str = raw_inj_with_js.split('decodeURIComponent("')[1].split('")')[0]
            inj = json.loads(urllib.parse.unquote(inj_str))
        except (json.decoder.JSONDecodeError, IndexError) as err:
            raise LuoguBotError(
                etype = "InjectionDecodeError", info = f"在页面 {urllib.parse.urlparse(url).path} 解码 injection 时发生错误",
                details = f"解码 injection 时发生错误: {err}"
            )
        if inj.get("currentTemplate") is None:
            raise LuoguBotError(
                etype = "InjectionDecodeError", info = f"在页面 {urllib.parse.urlparse(url).path} 解码 injection 时发生错误",
                details = "解码 injection 时发生错误, injection 格式与预期不符"
            )
        elif inj.get("currentTemplate") == "AuthLogin":
            raise LuoguBotError(
                etype = "LoginError", info = f"在页面 {urllib.parse.urlparse(url).path} 发生错误",
                details = "检测到 injection 模板为\"AuthLogin\", 提供的 uid 或 client_id 无效或 client_id 已过期"
            )

        return (csrf, inj, result)

    def _handle_luogu_api(self, url: str, csrf: str, data: dict = None, more_headers: dict = None) -> dict:
        """对luogu页面进行预处理
        
        参数:
            url(str): API地址
            csrf(str): 页面csrf
            data(dict): 如不为None，则使用POST请求并携带此body
            more_headers(dict): 为请求添加更多请求头
        返回值:
            返回一个字典，包含API的json数据
        """

        headers = {
            'user-agent': self.user_agent,
            'x-csrf-token': csrf,
            'x-requested-with': 'XMLHttpRequest'
        }
        if more_headers is not None: # 添加请求头信息
            headers.update(more_headers)
        
        cookies = {
            '__client_id': self.client_id,
            '_uid': self.uid
        }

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
            raise LuoguBotError(
                etype = "NetworkError", info = f"请求API {urllib.parse.urlparse(url).path} 时发生错误",
                details = f"进行 GET {urllib.parse.urlparse(url).path} 时发生错误, {repr(err)}"
            )
        if result.status_code != 200:
            print(dict(json.loads(result.content.decode())))
            raise LuoguBotError(
                etype = "HTTPError", info = f"请求API {urllib.parse.urlparse(url).path} 时发生错误",
                details = f"进行 {method} {urllib.parse.urlparse(url).path} 时发生错误, 错误的HTTP状态码 {result.status_code}"
            )

        return dict(json.loads(result.content.decode()))

    def get_message_status(self) -> dict:
        """获取私聊消息状态

        返回值:
            一个包含消息未读条数和最新消息的字典
        """

        _, inj, _ = self._handle_luogu_page("https://www.luogu.com.cn/chat")

        try:
            latest_messages = list(inj['currentData']['latestMessages']['result'])
            unread_message_count = dict(inj['currentData']['unreadMessageCount'])
        except IndexError as err:
            raise LuoguBotError(
                etype = "GetMessageStatusError", info = f"获取消息状态时发生错误",
                details = f"解码 injection 时发生错误, injection 格式与预期不符, {repr(err)}"
            )
        
        return {
                'unread': unread_message_count,
                'messages': latest_messages
            }

    def get_newest_msg(self, from_user: str) -> Union[dict, None]:
        """根据uid获取最新的私聊消息

        参数:
            from_user(str): 用户的uid
        返回值:
            如获取到消息，则返回此消息API样式的字典，否则返回None
        """

        csrf, _, _ = self._handle_luogu_page("https://www.luogu.com.cn/chat")
        
        r_messages = self._handle_luogu_api(f"https://www.luogu.com.cn/api/chat/record?user={from_user}", csrf)

        if len(r_messages["messages"]["result"]) != 0:
            message = r_messages["messages"]["result"][-1]
            return message
        else:
            return None

    def get_msg_full_page(self, from_user: str) -> Union[dict, None]:
        """根据uid获取一页私聊消息

        参数:
            from_user(str): 用户的uid
        返回值:
            如获取到消息，则返回此消息API样式的字典，否则返回None
        """

        csrf, _, _ = self._handle_luogu_page("https://www.luogu.com.cn/chat")
        
        r_messages = self._handle_luogu_api(f"https://www.luogu.com.cn/api/chat/record?user={from_user}", csrf)

        if len(r_messages["messages"]["result"]) != 0:
            message = r_messages["messages"]["result"]
            return message
        else:
            return None

    def send_msg(self, message: str, to_user: str, clear_unread: bool = True) -> dict:
        """发送私聊消息

        参数:
            message(str): 要发送的消息
            to_user(str): 要发送用户的uid
            clear_unread(bool): 是否清除未读消息，默认为是
        返回值:
            返回API请求的原始json
        """

        csrf, _, _ = self._handle_luogu_page("https://www.luogu.com.cn/chat")
        
        body = {
            "content": message,
            "user": to_user
        }
        sendmsg = self._handle_luogu_api("https://www.luogu.com.cn/api/chat/new", csrf, body, 
            {"content-type": "application/json", 'referer': 'https://www.luogu.com.cn/chat'})

        if clear_unread:
            self._handle_luogu_api("https://www.luogu.com.cn/api/chat/clearUnread", csrf, {"user": to_user}, 
                {"content-type": "application/json", 'referer': 'https://www.luogu.com.cn/chat'})

        return sendmsg