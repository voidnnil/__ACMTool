"""
面向用户的routes蓝本
"""
from copy import deepcopy
import time
import datetime
from typing import Any
import re

from flask import request, render_template, Blueprint
from flask import send_from_directory
import werkzeug.exceptions

from libs.config import Config
from libs.logger import logger
from libs.lgtypes import ProblemsDict, NameColorStr
from libs.database import get_info_and_passedproblems, get_passedproblems_fromfiles, get_newest_passedproblems_fromfiles, get_hitory_dict

COLORS_MAPPING: dict[NameColorStr, str] = { # 名字颜色与十六进制色值对应
    "Gray": "#bbb",
    "Blue": "#0e90d2",
    "Green": "#5eb95e",
    "Orange": "#e67e22",
    "Red": "#e74c3c",
    "Purple": "#8e44ad",
    "Cheater": "#996600",
}

PRACTICE_SITUATION_TEMPLATE = [
    {"problems": {}, "attr": {'name': '暂无评定', 'comname': '灰题', 'color': 'rgb(191, 191, 191)'}},
    {"problems": {}, "attr": {'name': '入门', 'comname': '红题', 'color': 'rgb(254, 76, 97)'}},
    {"problems": {}, "attr": {'name': '普及-', 'comname': '橙题', 'color': 'rgb(243, 156, 17)'}},
    {"problems": {}, "attr": {'name': '普及/提高-', 'comname': '黄题', 'color': 'rgb(255, 193, 22)'}},
    {"problems": {}, "attr": {'name': '普及+/提高', 'comname': '绿题', 'color': 'rgb(82, 196, 26)'}},
    {"problems": {}, "attr": {'name': '提高+/省选-', 'comname': '蓝题', 'color': 'rgb(52, 152, 219)'}},
    {"problems": {}, "attr": {'name': '省选/NOI-', 'comname': '紫题', 'color': 'rgb(157, 61, 207)'}},
    {"problems": {}, "attr": {'name': 'NOI/NOI+/CTSC', 'comname': '黑题', 'color': 'rgb(14, 29, 105)'}}
]

userapp = Blueprint('simple', __name__, template_folder='templates')

# @userapp.route('/practice', methods=["GET"])
# def practice() -> any:
#     '''## 展示用户练习情况 

#     #### 异常:
#         - err: `BadRequestKeyError`
#     '''

#     uid = request.args.get('uid')
#     inrange_colors = request.args.get('color')
#     text_color = request.args.get('textcolor')
    
#     if uid is None or not uid in Config.UID_LIST:
#         err = werkzeug.exceptions.BadRequestKeyError
#         err.code = 1400
#         err.description = "此用户不在数据库中"
#         raise err
    
#     def is_hex_color_code(color):
#         pattern = r'^#([A-Fa-f0-9]{6}|[A-Fa-f0-9]{3})$'
#         return bool(re.match(pattern, color))

#     if text_color is not None:
#         if not is_hex_color_code(text_color):
#             err = werkzeug.exceptions.BadRequestKeyError
#             err.code = 1400
#             err.description = "参数textcolor格式有误"
#             raise err
#     if not inrange_colors is None:
#         inrange_colors = inrange_colors.split(",")
#         if len(inrange_colors) > 8 or len(inrange_colors) <= 1:
#             err = werkzeug.exceptions.BadRequestKeyError
#             err.code = 1400
#             err.description = "参数color格式有误"
#             raise err
#         for i in inrange_colors:
#             if not is_hex_color_code(i):
#                 err = werkzeug.exceptions.BadRequestKeyError
#                 err.code = 1400
#                 err.description = "参数color格式有误"
#                 raise err

#     username, color, passedproblems_now = get_info_and_passedproblems(uid)
#     passedproblem_historys = get_passedproblems_fromfiles(uid)

#     missing_history = False
#     new_passedproblems_today = deepcopy(PRACTICE_SITUATION_TEMPLATE)

#     def compare_problems(old: ProblemsDict, new: ProblemsDict) -> list[dict[str, Any]]:
#         new_passedproblems = deepcopy(PRACTICE_SITUATION_TEMPLATE)
#         old_passedproblems_name = list(old.keys())
#         for problem_name, problem_info in new.items():
#             if problem_name not in old_passedproblems_name:
#                 new_passedproblems[problem_info["difficulty"]]["problems"][problem_name] \
#                     = problem_info
#         return new_passedproblems

#     if len(passedproblem_historys) == 0:
#         missing_history = True
#     else:
#         closest_time = max(passedproblem_historys.keys())
#         if time.time() - closest_time > 25 * 60 * 60:
#             missing_history = True
#         else:
#             new_passedproblems_today = compare_problems(
#                 passedproblem_historys[closest_time], passedproblems_now
#             )

#     history_dict = {}
#     timestamps =  sorted(passedproblem_historys.keys())
#     for idx, timestamp in enumerate(timestamps):
#         time1 = datetime.datetime.fromtimestamp(timestamp)
#         if time1.strftime("%Y-%m-%d") in history_dict.keys():
#             continue
#         if 2 <= time1.hour <= 4:
#             for i in timestamps[idx+1:]:
#                 time2 = datetime.datetime.fromtimestamp(i)
#                 time_delta = time2 - time1
#                 if 23 * 3600 < time_delta.total_seconds() < 25 * 3600:
#                     p_s = compare_problems(
#                         passedproblem_historys[timestamp], passedproblem_historys[i])

#                     def calc_score(ps_with_d, k):
#                         return len(ps_with_d["problems"]) * k
#                     # calc_score = lambda ps_with_d, k: len(ps_with_d["problems"]) * k
#                     score = {'sum': calc_score(p_s[0], 1) + calc_score(p_s[1], 5)
#                              + calc_score(p_s[2], 5) + calc_score(p_s[3], 10)
#                              + calc_score(p_s[4], 20) + calc_score(p_s[5], 50)
#                              + calc_score(p_s[6], 100) + calc_score(p_s[7], 500)}
#                     score['tooltip'] = '<br/>'.join( # <--- code shit
#                         [f'<span style="color: {j["attr"]["color"]}">{j["attr"]["name"]}</span>: {len(j["problems"])}'
#                             for j in p_s if len(j["problems"]) != 0]
#                     ) if len(['-' for p in p_s if len(p["problems"])]) != 0 else '无新通过的题目'

#                     history_dict[time1.strftime("%Y-%m-%d")] = {'score': score}
#                     break
#                 if time_delta.total_seconds() > 25 * 3600:
#                     break

#     return render_template('practice.jinja2',
#                             color = COLORS_MAPPING[color],
#                             username = username,
#                             history_passedproblems_count = history_dict,
#                             show_range = [(datetime.datetime.now() - datetime.timedelta(days=300)).strftime("%Y-%m-%d"), datetime.datetime.now().strftime("%Y-%m-%d")],
#                             missing_history = missing_history,
#                             new_passedproblems = new_passedproblems_today,
#                             in_range_colors = Config.INRANGE_COLORS.get(
#                                 uid, Config.INRANGE_COLORS_DEFAULT) if inrange_colors is None else inrange_colors,
#                             text_color = (text_color if text_color is not None else "#000")
#                             #passedproblems_now = passedproblems_now,
#                             #passedproblem_historys = passedproblem_historys
#                             )

@userapp.route('/practice/user/<string:uid>', methods=["GET"])
def practice_new(uid) -> any:
    '''## 展示用户练习情况 

    #### 异常:
        - err: `BadRequestKeyError`
    '''
    
    inrange_colors = request.args.get('color')
    text_color = request.args.get('textcolor')
    start_time = request.args.get('from')
    end_time = request.args.get('to')
    
    if uid is None or not uid in Config.UID_LIST:
        err = werkzeug.exceptions.BadRequestKeyError
        err.code = 1400
        err.description = "此用户不在数据库中"
        raise err
    
    def is_hex_color_code(color):
        pattern = r'^#([A-Fa-f0-9]{6}|[A-Fa-f0-9]{3})$'
        return bool(re.match(pattern, color))

    if text_color is not None:
        if not is_hex_color_code(text_color):
            err = werkzeug.exceptions.BadRequestKeyError
            err.code = 1400
            err.description = "参数textcolor格式有误"
            raise err
    if not inrange_colors is None:
        inrange_colors = inrange_colors.split(",")
        if len(inrange_colors) > 8 or len(inrange_colors) <= 1:
            err = werkzeug.exceptions.BadRequestKeyError
            err.code = 1400
            err.description = "参数color格式有误"
            raise err
        for i in inrange_colors:
            if not is_hex_color_code(i):
                err = werkzeug.exceptions.BadRequestKeyError
                err.code = 1400
                err.description = "参数color格式有误"
                raise err
    if (start_time is not None) or (end_time is not None):
        flag = False
        try:
            time.strptime(start_time, "%Y-%m-%d")
            time.strptime(end_time, "%Y-%m-%d")
        except:
            ...
        else:
            flag = True
        
        if not flag:
            err = werkzeug.exceptions.BadRequestKeyError
            err.code = 1400
            err.description = "参数from/to格式有误"
            raise err

    username, color, passedproblems_now = get_info_and_passedproblems(uid)

    closest_time, newest_passedproblems = get_newest_passedproblems_fromfiles(uid)

    missing_history = False
    new_passedproblems_today = deepcopy(PRACTICE_SITUATION_TEMPLATE)

    def compare_problems(old: ProblemsDict, new: ProblemsDict) -> list[dict[str, Any]]:
        new_passedproblems = deepcopy(PRACTICE_SITUATION_TEMPLATE)
        old_passedproblems_name = list(old.keys())
        for problem_name, problem_info in new.items():
            if problem_name not in old_passedproblems_name:
                new_passedproblems[problem_info["difficulty"]]["problems"][problem_name] \
                    = problem_info
        return new_passedproblems

    if len(newest_passedproblems) == 0:
        missing_history = True
    else:
        if time.time() - closest_time > 25 * 60 * 60:
            missing_history = True
        else:
            new_passedproblems_today = compare_problems(
                newest_passedproblems, passedproblems_now
            )

    history_dict = get_hitory_dict(uid)

    return render_template('practice.jinja2',
                            color = COLORS_MAPPING[color],
                            username = username,
                            history_passedproblems_count = history_dict,
                            show_range = [start_time, end_time] if (start_time is not None) or (end_time is not None) else [
                                (datetime.datetime.now() - datetime.timedelta(days=300)).strftime("%Y-%m-%d"),
                                datetime.datetime.now().strftime("%Y-%m-%d")
                            ],
                            missing_history = missing_history,
                            new_passedproblems = new_passedproblems_today,
                            in_range_colors = Config.INRANGE_COLORS.get(
                                uid, Config.INRANGE_COLORS_DEFAULT) if inrange_colors is None else inrange_colors,
                            text_color = (text_color if text_color is not None else "#000"),
                            noip2024 = request.args.get('_noip2024') is not None
                            #passedproblems_now = passedproblems_now,
                            )

@userapp.route('/practice/svg/<string:uid>.svg', methods=["GET", "POST"])
def practice_svg(uid):
    '''## 返回渲染好的svg练习记录图 
    
    #### 异常:
        - err: `BadRequestKeyError`
    '''
    if uid is None or not uid in Config.UID_DRAWSVG:
        err = werkzeug.exceptions.BadRequestKeyError
        err.code = 1400
        err.description = "此用户不在数据库中"
        raise err
    return send_from_directory('outputimg', uid+'.svg')


HTTP_STATUS_CODES_HANS = {
    400: "请求错误",
    401: "未认证的请求",
    403: "请求被阻止",
    404: "页面不存在",
    405: "不允许的请求方法",
    408: "请求超时",
    429: "请求过于频繁",
    500: "内部服务器错误",
}
@userapp.errorhandler(werkzeug.exceptions.HTTPException)
def errorpage(e: werkzeug.exceptions.HTTPException):
    '''处理异常'''
    if e.code > 1000:
        return render_template('errorpage.jinja2',
                errorcode = e.code-1000,
                name = e.name,
                description = e.description
            ), e.code-1000

    return render_template('errorpage.jinja2',
            errorcode = e.code,
            name = e.name,
            description =
                HTTP_STATUS_CODES_HANS.get(e.code)
                if  HTTP_STATUS_CODES_HANS.get(e.code) else "其他错误(UKE)"
        ), e.code
