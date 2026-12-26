import subprocess
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
import re
import http.client
import urllib
import urllib.parse as urlparse

import pytz
import requests
import html2text
from lxml import etree
from seleniumbase import SB
from html2text.elements import AnchorElement, ListElement
from html2text.utils import (
    dumb_css_parser,
    element_style,
    escape_md,
    escape_md_section,
    google_fixed_width_font,
    google_has_height,
    google_list_style,
    google_text_emphasis,
    hn,
    list_numbering_start,
    pad_tables_in_text,
    skipwrap,
    unifiable_n,
)

from libs.logger import logger

def get_res_from_chatgpt(prompt: str):
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/111.0',
        'Accept': 'application/json, text/plain, */*',
        'Accept-Language': 'zh-CN,zh;q=0.8,zh-TW;q=0.7,zh-HK;q=0.5,en-US;q=0.3,en;q=0.2',
        'Content-Type': 'application/json',
        'Referer': 'https://chat19.aichatos.xyz/',
        'Origin': 'https://chat19.aichatos.xyz',
        'Sec-Fetch-Dest': 'empty',
        'Sec-Fetch-Mode': 'cors',
        'Sec-Fetch-Site': 'cross-site',
        'Connection': 'keep-alive',
    }

    uuid = int(datetime.now().timestamp()*1000)

    data = {
        "prompt": prompt,
        "userId": f"#/chat/{uuid}",
        "network": False,
        "system": "",
        "withoutContext": False,
        "stream": False
    }
    response = requests.post(
        # 'http://api.aichatos.cloud/api/generateStream',
        'http://api.binjie.fun/api/generateStream',
        headers=headers,
        data=json.dumps(data),
        
    )
    if response.status_code != 200:
        raise requests.HTTPError
    return response.content.decode("utf-8")

def  get_res_from_chatgpt2(prompt: str, system_p: str):
    conn = http.client.HTTPSConnection("cn2us02.opapi.win")
    payload = json.dumps({
    "model": "gpt-3.5-turbo",
    "messages": [
        {
            "role": "system",
            "content": system_p
        },
        {
            "role": "user",
            "content": prompt
        }
    ]
    })
    headers = {
    "Authorization": "[密钥]",
    'Content-Type': 'application/json'
    }
    conn.request("POST", "/v1/chat/completions", payload, headers)
    res = conn.getresponse()
    data = res.read()
    rep = dict(json.loads(data.decode("utf-8")))
    return rep["choices"][0]["message"]["content"]

def new_post(title, filename, body, tag):
    front_matter = f'''---\ntitle: "{title}"\ntags:\n    - {tag}\n---'''

    with open("/root/docker/blog-abc++/hexo/source/_posts/" + filename, 'w', encoding='utf-8') as f:
        f.write(front_matter + '\n\n' + body)
    res = subprocess.check_output(f'docker exec hexo hexo d -g', shell=True)
    print(str(res))

def get_atcoder_cookie():
	headers = {
		'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/111.0',
		'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
		'Accept-Language': 'zh-CN,zh;q=0.8,zh-TW;q=0.7,zh-HK;q=0.5,en-US;q=0.3,en;q=0.2',
		'Referer': 'https://atcoder.jp/login?continue=https%3A%2F%2Fatcoder.jp%2F',
		'Content-Type': 'application/x-www-form-urlencoded',
		'Origin': 'https://atcoder.jp',
		'Connection': 'keep-alive',
		'Upgrade-Insecure-Requests': '1',
		'Sec-Fetch-Dest': 'document',
		'Sec-Fetch-Mode': 'navigate',
		'Sec-Fetch-Site': 'same-origin',
		'Sec-Fetch-User': '?1',
	}

	res = requests.get("https://atcoder.jp/login?continue=https://atcoder.jp/", headers=headers)
	raw_csrf = etree.HTML(res.text).xpath('/html/body/div[1]/form/input/@value')

	assert len(raw_csrf) == 1
	csrf = str(raw_csrf[0])

	data = {
		'username': 'voidname',
		'password': 'Cky20080204!',
		'csrf_token': csrf,
	}
	data = urllib.parse.urlencode(data)
	cookies = res.cookies.get_dict()
	res = requests.post(
		"https://atcoder.jp/login",
		cookies=cookies,
		headers=headers,
		data=data,
		params = {'continue': 'https://atcoder.jp/',}
	)

	return res.cookies.get_dict()


@dataclass
class Problem:
    title: str = None
    limits: str = None
    statement_raw: str = None
    statement: str = None
    imgsrc: list[str] = None

def hn(tag: str) -> int:
    if tag[0] == "h" and len(tag) == 2:
        n = tag[1]
        if "0" < n <= "9":
            return int(n)
    return 0


class STATEMENT2MD(html2text.HTML2Text):
    var = False
    mark_code = True
    in_mathml = False
    mathml_depth = 0

    def handle_tag(
        self, tag: str, attrs, start: bool
    ) -> None:
        self.current_tag = tag

        # ----- 新增：过滤 KaTeX 的 MathML 层 -----
        # 只保留视觉 HTML 层，去除冗余的 MathML 内容
        if self.mathml_depth > 0:
            if start:
                self.mathml_depth += 1
            else:
                self.mathml_depth -= 1
            return

        if tag == 'span' and attrs.get('class') == 'katex-mathml':
            if start:
                self.mathml_depth += 1
            return   # 阻止进一步处理该标签及其子标签
            

        if self.tag_callback is not None:
            if self.tag_callback(self, tag, attrs, start) is True:
                return

        # first thing inside the anchor tag is another tag
        # that produces some output
        if (
            start
            and self.maybe_automatic_link is not None
            and tag not in ["p", "div", "style", "dl", "dt"]
            and (tag != "img" or self.ignore_images)
        ):
            self.o("[")
            self.maybe_automatic_link = None
            self.empty_link = False

        if self.google_doc:
            # the attrs parameter is empty for a closing tag. in addition, we
            # need the attributes of the parent nodes in order to get a
            # complete style description for the current element. we assume
            # that google docs export well formed html.
            parent_style: Dict[str, str] = {}
            if start:
                if self.tag_stack:
                    parent_style = self.tag_stack[-1][2]
                tag_style = element_style(attrs, self.style_def, parent_style)
                self.tag_stack.append((tag, attrs, tag_style))
            else:
                dummy, attrs, tag_style = (
                    self.tag_stack.pop() if self.tag_stack else (None, {}, {})
                )
                if self.tag_stack:
                    parent_style = self.tag_stack[-1][2]

        if hn(tag):
            # check if nh is inside of an 'a' tag (incorrect but found in the wild)
            if self.astack:
                if start:
                    self.inheader = True
                    # are inside link name, so only add '#' if it can appear before '['
                    if self.outtextlist and self.outtextlist[-1] == "[":
                        self.outtextlist.pop()
                        self.space = False
                        self.o(hn(tag) * "#" + " ")
                        self.o("[")
                else:
                    self.p_p = 0  # don't break up link name
                    self.inheader = False
                    return  # prevent redundant emphasis marks on headers
            else:
                self.p()
                if start:
                    self.inheader = True
                    self.o(hn(tag) * "#" + " ")
                else:
                    self.inheader = False
                    return  # prevent redundant emphasis marks on headers

        if tag in ["p", "div"]:
            if self.google_doc:
                if start and google_has_height(tag_style):
                    self.p()
                else:
                    self.soft_br()
            elif self.astack:
                pass
            elif self.split_next_td:
                pass
            else:
                self.p()

        if tag == "br" and start:
            if self.blockquote > 0:
                self.o("  \n> ")
            else:
                self.o("  \n")

        if tag == "hr" and start:
            self.p()
            self.o("* * *")
            self.p()

        if tag in ["head", "style", "script"]:
            if start:
                self.quiet += 1
            else:
                self.quiet -= 1
                

        if tag == "style":
            if start:
                self.style += 1
            else:
                self.style -= 1

        if tag in ["body"]:
            self.quiet = 0  # sites like 9rules.com never close <head>

        if tag == "blockquote":
            if start:
                self.p()
                self.o("> ", force=True)
                self.start = True
                self.blockquote += 1
            else:
                self.blockquote -= 1
                self.p()

        if tag in ["em", "i", "u"] and not self.ignore_emphasis:
            # Separate with a space if we immediately follow an alphanumeric
            # character, since otherwise Markdown won't render the emphasis
            # marks, and we'll be left with eg 'foo_bar_' visible.
            # (Don't add a space otherwise, though, since there isn't one in the
            # original HTML.)
            if (
                start
                and self.preceding_data
                and self.preceding_data[-1] not in string.whitespace
                and self.preceding_data[-1] not in string.punctuation
            ):
                emphasis = " " + self.emphasis_mark
                self.preceding_data += " "
            else:
                emphasis = self.emphasis_mark

            self.o(emphasis)
            if start:
                self.stressed = True

        if tag in ["strong", "b"] and not self.ignore_emphasis:
            # Separate with space if we immediately follow an * character, since
            # without it, Markdown won't render the resulting *** correctly.
            # (Don't add a space otherwise, though, since there isn't one in the
            # original HTML.)
            if (
                start
                and self.preceding_data
                # When `self.strong_mark` is set to empty, the next condition
                # will cause IndexError since it's trying to match the data
                # with the first character of the `self.strong_mark`.
                and len(self.strong_mark) > 0
                and self.preceding_data[-1] == self.strong_mark[0]
            ):
                strong = " " + self.strong_mark
                self.preceding_data += " "
            else:
                strong = self.strong_mark

            self.o(strong)
            if start:
                self.stressed = True

        if tag in ["del", "strike", "s"]:
            if start and self.preceding_data and self.preceding_data[-1] == "~":
                strike = " ~~"
                self.preceding_data += " "
            else:
                strike = "~~"

            self.o(strike)
            if start:
                self.stressed = True

        if self.google_doc:
            if not self.inheader:
                # handle some font attributes, but leave headers clean
                self.handle_emphasis(start, tag_style, parent_style)

        if tag in ["kbd", "code", "tt"] and not self.pre:
            self.o("`")  # TODO: `` `this` ``
            self.code = not self.code

        if tag == "abbr":
            if start:
                self.abbr_title = None
                self.abbr_data = ""
                if "title" in attrs:
                    self.abbr_title = attrs["title"]
            else:
                if self.abbr_title is not None:
                    assert self.abbr_data is not None
                    self.abbr_list[self.abbr_data] = self.abbr_title
                    self.abbr_title = None
                self.abbr_data = None

        if tag == "q":
            if not self.quote:
                self.o(self.open_quote)
            else:
                self.o(self.close_quote)
            self.quote = not self.quote

        def link_url(self, link: str, title: str = "") -> None:
            url = urlparse.urljoin(self.baseurl, link)
            title = ' "{}"'.format(title) if title.strip() else ""
            self.o("]({url}{title})".format(url=escape_md(url), title=title))

        if tag == "a" and not self.ignore_links:
            if start:
                if (
                    "href" in attrs
                    and attrs["href"] is not None
                    and not (self.skip_internal_links and attrs["href"].startswith("#"))
                    and not (
                        self.ignore_mailto_links and attrs["href"].startswith("mailto:")
                    )
                ):
                    self.astack.append(attrs)
                    self.maybe_automatic_link = attrs["href"]
                    self.empty_link = True
                    if self.protect_links:
                        attrs["href"] = "<" + attrs["href"] + ">"
                else:
                    self.astack.append(None)
            else:
                if self.astack:
                    a = self.astack.pop()
                    if self.maybe_automatic_link and not self.empty_link:
                        self.maybe_automatic_link = None
                    elif a:
                        assert a["href"] is not None
                        if self.empty_link:
                            self.o("[")
                            self.empty_link = False
                            self.maybe_automatic_link = None
                        if self.inline_links:
                            self.p_p = 0
                            title = a.get("title") or ""
                            title = escape_md(title)
                            link_url(self, a["href"], title)
                        else:
                            i = self.previousIndex(a)
                            if i is not None:
                                a_props = self.a[i]
                            else:
                                self.acount += 1
                                a_props = AnchorElement(a, self.acount, self.outcount)
                                self.a.append(a_props)
                            self.o("][" + str(a_props.count) + "]")

        if tag == "img" and start and not self.ignore_images:
            if "src" in attrs and attrs["src"] is not None:
                if not self.images_to_alt:
                    attrs["href"] = attrs["src"]
                alt = attrs.get("alt") or self.default_image_alt

                # If we have images_with_size, write raw html including width,
                # height, and alt attributes
                if self.images_as_html or (
                    self.images_with_size and ("width" in attrs or "height" in attrs)
                ):
                    self.o("<img src='" + attrs["src"] + "' ")
                    if "width" in attrs and attrs["width"] is not None:
                        self.o("width='" + attrs["width"] + "' ")
                    if "height" in attrs and attrs["height"] is not None:
                        self.o("height='" + attrs["height"] + "' ")
                    if alt:
                        self.o("alt='" + alt + "' ")
                    self.o("/>")
                    return

                # If we have a link to create, output the start
                if self.maybe_automatic_link is not None:
                    href = self.maybe_automatic_link
                    if (
                        self.images_to_alt
                        and escape_md(alt) == href
                        and self.absolute_url_matcher.match(href)
                    ):
                        self.o("<" + escape_md(alt) + ">")
                        self.empty_link = False
                        return
                    else:
                        self.o("[")
                        self.maybe_automatic_link = None
                        self.empty_link = False

                # If we have images_to_alt, we discard the image itself,
                # considering only the alt text.
                if self.images_to_alt:
                    self.o(escape_md(alt))
                else:
                    self.o("![" + escape_md(alt) + "]")
                    if self.inline_links:
                        href = attrs.get("href") or ""
                        self.o(
                            "(" + escape_md(urlparse.urljoin(self.baseurl, href)) + ")"
                        )
                    else:
                        i = self.previousIndex(attrs)
                        if i is not None:
                            a_props = self.a[i]
                        else:
                            self.acount += 1
                            a_props = AnchorElement(attrs, self.acount, self.outcount)
                            self.a.append(a_props)
                        self.o("[" + str(a_props.count) + "]")

        if tag == "dl" and start:
            self.p()
        if tag == "dt" and not start:
            self.pbr()
        if tag == "dd" and start:
            self.o("    ")
        if tag == "dd" and not start:
            self.pbr()

        if tag in ["ol", "ul"]:
            # Google Docs create sub lists as top level lists
            if not self.list and not self.lastWasList:
                self.p()
            if start:
                if self.google_doc:
                    list_style = google_list_style(tag_style)
                else:
                    list_style = tag
                numbering_start = list_numbering_start(attrs)
                self.list.append(ListElement(list_style, numbering_start))
            else:
                if self.list:
                    self.list.pop()
                    if not self.google_doc and not self.list:
                        self.o("\n")
            self.lastWasList = True
        else:
            self.lastWasList = False

        if tag == "li":
            self.pbr()
            if start:
                if self.list:
                    li = self.list[-1]
                else:
                    li = ListElement("ul", 0)
                if self.google_doc:
                    self.o("  " * self.google_nest_count(tag_style))
                else:
                    # Indent two spaces per list, except use three spaces for an
                    # unordered list inside an ordered list.
                    # https://spec.commonmark.org/0.28/#motivation
                    # TODO: line up <ol><li>s > 9 correctly.
                    parent_list = None
                    for list in self.list:
                        self.o(
                            "   " if parent_list == "ol" and list.name == "ul" else "  "
                        )
                        parent_list = list.name

                if li.name == "ul":
                    self.o(self.ul_item_mark + " ")
                elif li.name == "ol":
                    li.num += 1
                    self.o(str(li.num) + ". ")
                self.start = True

        if tag in ["table", "tr", "td", "th"]:
            if self.ignore_tables:
                if tag == "tr":
                    if start:
                        pass
                    else:
                        self.soft_br()
                else:
                    pass

            elif self.bypass_tables:
                if start:
                    self.soft_br()
                if tag in ["td", "th"]:
                    if start:
                        self.o("<{}>\n\n".format(tag))
                    else:
                        self.o("\n</{}>".format(tag))
                else:
                    if start:
                        self.o("<{}>".format(tag))
                    else:
                        self.o("</{}>".format(tag))

            else:
                if tag == "table":
                    if start:
                        self.table_start = True
                        if self.pad_tables:
                            self.o("<" + config.TABLE_MARKER_FOR_PAD + ">")
                            self.o("  \n")
                    else:
                        if self.pad_tables:
                            # add break in case the table is empty or its 1 row table
                            self.soft_br()
                            self.o("</" + config.TABLE_MARKER_FOR_PAD + ">")
                            self.o("  \n")
                if tag in ["td", "th"] and start:
                    if self.split_next_td:
                        self.o("| ")
                    self.split_next_td = True

                if tag == "tr" and start:
                    self.td_count = 0
                if tag == "tr" and not start:
                    self.split_next_td = False
                    self.soft_br()
                if tag == "tr" and not start and self.table_start:
                    # Underline table header
                    self.o("|".join(["---"] * self.td_count))
                    self.soft_br()
                    self.table_start = False
                if tag in ["td", "th"] and start:
                    self.td_count += 1

        if tag == "pre":
            if start:
                self.startpre = True
                self.pre = True
                self.o('<p class="io-style">')
            else:
                self.o('</p>')
                self.pre = False
                if self.mark_code:
                    self.out("\n[/code]")
            self.p()
            if start:
                self.p_p = 0

        if tag in ["sup", "sub"] and self.include_sup_sub:
            if start:
                self.o("<{}>".format(tag))
            else:
                self.o("</{}>".format(tag))

        # if tag == "var" and self.pre: # 处理var
        #     if start:
        #         self.var = True
        #         # self.pre = False
        #         # self.code = False
        #         self.o('<var class="math-render">')
        #         # self.pre = True
        #         # self.code = True
        #     else:
        #         self.var = False
        #         self.o("</var>")
        #         # self.pre = True
        #         # self.code = True
    
    def o(
        self, data: str, puredata: bool = False, force = False
    ) -> None:
        """
        Deal with indentation and whitespace
        """
        if self.abbr_data is not None:
            self.abbr_data += data

        if not self.quiet and self.mathml_depth == 0:
            if self.google_doc:
                # prevent white space immediately after 'begin emphasis'
                # marks ('**' and '_')
                lstripped_data = data.lstrip()
                if self.drop_white_space and not (self.pre or self.code):
                    data = lstripped_data
                if lstripped_data != "":
                    self.drop_white_space = 0

            if puredata and not self.pre:
                # This is a very dangerous call ... it could mess up
                # all handling of &nbsp; when not handled properly
                # (see entityref)
                data = re.sub(r"\s+", r" ", data)
                if data and data[0] == " ":
                    self.space = True
                    data = data[1:]
            if not data and not force:
                return

            if self.startpre:
                # self.out(" :") #TODO: not output when already one there
                if not data.startswith("\n") and not data.startswith("\r\n"):
                    # <pre>stuff...
                    # data = "\n" + data
                    # CHANGE HERE
                    pass
                if self.mark_code:
                    self.out("\n[code]")
                    self.p_p = 0

            bq = ">" * self.blockquote
            if not (force and data and data[0] == ">") and self.blockquote:
                bq += " "

            if self.pre:
                # if not self.list:
                #     bq += "    "
                # # else: list content is already partially indented
                # bq += "    " * len(self.list)
                # data = data.replace("\n", "\n" + bq)

                bq += ""
                data = data.strip().replace("\n", "<br>" + bq)

            if self.startpre:
                self.startpre = False
                if self.list:
                    # use existing initial indentation
                    data = data.lstrip("\n")

            if self.start:
                self.space = False
                self.p_p = 0
                self.start = False

            if force == "end":
                # It's the end.
                self.p_p = 0
                # self.out("\n")
                # CHANGE HERE
                self.space = False

            if self.p_p:
                self.out((self.br_toggle + "\n" + bq) * self.p_p)
                
                self.space = False
                self.br_toggle = ""

            if self.space:
                if not self.lastWasNL:
                    self.out(" ")
                self.space = False

            if self.a and (
                (self.p_p == 2 and self.links_each_paragraph) or force == "end"
            ):
                if force == "end":
                    self.out("\n")

                newa = []
                for link in self.a:
                    if self.outcount > link.outcount:
                        self.out(
                            "   ["
                            + str(link.count)
                            + "]: "
                            + urlparse.urljoin(self.baseurl, link.attrs["href"])
                        )
                        if "title" in link.attrs and link.attrs["title"] is not None:
                            self.out(" (" + link.attrs["title"] + ")")
                        self.out("\n")
                    else:
                        newa.append(link)

                # Don't need an extra line when nothing was done.
                if self.a != newa:
                    self.out("\n")

                self.a = newa

            if self.abbr_list and force == "end":
                for abbr, definition in self.abbr_list.items():
                    self.out("  *[" + abbr + "]: " + definition + "\n")

            self.p_p = 0
            self.out(data)
            self.outcount += 1
    

def start_main(contest_name: str, start_time: datetime):
    print = logger.info
    count = 0
    while True:
        try:
            print("获取atcoder页面...")
            with SB(uc=True, incognito=True, xvfb=True, binary_location="./chrome-linux64/chrome") as sb:
                sb.uc_open_with_reconnect("https://atcoder.jp/login?continue=https%3A%2F%2Fatcoder.jp%2F", reconnect_time=8)
                sb.uc_gui_click_cf()
                sb.type("#username", "[用户名]")
                sb.type("#password", "[密码]")
                sb.click('#submit')
                sb.assert_text("Welcome, voidname.")

                while pytz.timezone('Asia/Shanghai').localize(datetime.now()) < start_time + timedelta(seconds=2):
                    sb.sleep(0.5)

                sb.goto(f"https://atcoder.jp/contests/{contest_name}/tasks_print")
                raw_html = sb.get_page_source()

            print("[done]")

            print("解析页面...")
            problems_raw = etree.HTML(raw_html).xpath('//*[@id="main-container"]/div/*[@class="col-sm-12"]')
            problems: list[Problem] = []
            for div in problems_raw:
                # print(div.text)
                html = etree.tostring(div.xpath('div[@id="task-statement"]')[0].xpath('span[@class="lang"]')[0].xpath('span[@class="lang-en"]')[0], method="html").decode("utf-8")
                print(html)
                md = STATEMENT2MD().handle(html.replace("<var>", "$").replace("</var>", "$"))
                print(md)
                problems.append(
                    Problem(
                        title = div.xpath('span')[0].text,
                        limits = div.xpath('p')[0].text,
                        statement_raw = md
                    )
                )
        except Exception as err:
            print(f"解析页面时ERROR: {repr(err)}")
            if count > 5:
                raise Exception
        else:
            break



    print("[done]")
    
    ex_prompt = """
请将以上markdown题面翻译为中文。

要求：
- 请翻译为中文
- 遵守markdown格式
- 请勿对原有的markdown格式进行修改
- 请勿对latex公式进行修改
- 不要对<p>标签内的样例内容进行翻译
- 请勿对行内代码块进行翻译
- 不要更改任何html标签本身，不要移除内嵌html标签，也不要更改任何标签属性
- 不要遗漏内容
标题词汇请按照以下对应关系翻译：
Problem Statement 题面
Constraints 限制条件
Input  输入
Output  输出
Sample Input [number]  输入样例 [number]
Sample Output [number]  输出样例 [number]
另外需注意，Score: [number] points 应翻译为 分数: [number] 分
请翻译为中文，不要保留英文内容，，不要翻译题目中的样例内容。
请不要输出其他多余内容。"""
    system_p = """"你是一个翻译器，你需要按照用户的要求协助用户完成指定题目的翻译。
你的具体任务内容如下：
用户将会给你发送英文的markdown格式的信息算法题目的题面，你需要将用户发送的题面翻译为中文。

翻译时，你必须遵守以下约定：
- 遵守markdown格式，请勿对原有的markdown格式进行修改
- 注意妥善处理文本中的算法术语，翻译的结果应该尽量避免歧义
- 不要对latex公式进行修改
- <p>标签内的内容为输入输出样例，请不要对其内部的样例内容进行更改或翻译
- 不要对行内代码块进行翻译，也不要改变其markdown格式
- 不要更改任何html标签本身，不要移除内嵌html标签，也不要更改任何标签属性
- 不要遗漏需要翻译的题目内容

对于一些标题词汇，你需要遵守以下词汇表进行翻译：
Problem Statement 题面
Constraints 限制条件
Input  输入
Output  输出
Sample Input [number]  输入样例 [number]
Sample Output [number]  输出样例 [number]
另外需注意，Score: [number] points 应翻译为 分数: [number] 分"""
    for idx, p in enumerate(problems):
        print(f"处理第{idx+1}/{len(problems)}题...")
        try_times = 0
        while True:
            try:
                res = get_res_from_chatgpt2(p.statement_raw + "\n\n" + "请将以上题目翻译为中文", system_p)
            except Exception as err:
                try_times += 1
                if try_times > 2:
                    print("[ERROR] 使用gpt-3.5-turbo-16k，处理出错，终止，切换chatgpt...")
                    try_times2 = 0
                    ok = False
                    while True:
                        try:
                            res = get_res_from_chatgpt(p.statement_raw + "\n\n" + ex_prompt)
                        except Exception as err:
                            try_times2 += 1
                            if try_times2 > 5:
                                raise RuntimeError("处理出错，终止")
                            print("使用chatgpt处理时出错:" + repr(err) + f", 进行第{try_time2}次重试")
                        else:
                            ok = True
                            break
                    if ok:
                        break
                print("使用gpt-3.5-turbo-16k处理时出错:" + repr(err) + f", 进行第{try_times}次重试")
            else:
                break
            
        p.statement = res
        print("[done]")

        title = f"[{contest_name.upper()}] {p.title}"
        filename = f"{contest_name}_{p.title[0]}.md"
        css = ''''''
        body = f'''
{css}

## {p.title}

*{p.limits}*

{p.statement}

'''
        print("发表到文章...")
        new_post(title, filename, body, contest_name)
        print("[done]")


        
