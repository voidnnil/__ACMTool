"""
对数据库存取的方法
"""
from copy import deepcopy
import os
import json
import time
import datetime
from typing import Any

from libs.LuoguBot import LuoguBot
from libs.lgtypes import NameColorStr, ProblemsDict, TimestampInt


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


def get_info_and_passedproblems(uid: str) -> tuple[str, NameColorStr, ProblemsDict]:
    '''## 从洛谷获取练习信息 

    #### 参数:
        - uid `str`: 洛谷uid

    #### 异常:
        - RuntimeError

    #### 返回值:
        `tuple[str, NameColorStr, ProblemsDict]`: 获取到的信息
    '''

    
    # 检查uid格式
    assert isinstance(uid, str)
    assert uid.isdecimal()

    inj = LuoguBot()._handle_luogu_api(
        f"https://www.luogu.com.cn/user/{uid}?_contentOnly", csrf = None
    )
    inj_data = inj.get('currentData')

    # 所有通过的题目
    if inj_data.get("passedProblems") is not None:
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
    else:
        raise RuntimeError("用户开启了“完全隐私保护”, 获取失败")


    return inj_data.get("user").get("name"), inj_data.get("user").get("color"), passed_problems

def save_passedproblems_tofile(passedproblems: ProblemsDict, uid: str) -> None:
    '''
    保存指定用户的练习情况到json文件
    
    :param passedproblems: 练习数据
    :param uid: 洛谷uid
    '''
    # 检查uid格式
    assert isinstance(uid, str)
    assert uid.isdecimal()

    if not os.path.exists(f"./passedProblemHistory/{uid}/"):
        os.mkdir(f"./passedProblemHistory/{uid}/")

    with open(f"./passedProblemHistory/{uid}/{int(time.time())}.json", "w",
                encoding = "utf-8") as f:
        json.dump(passedproblems, f)

def get_passedproblems_fromfiles(uid: str) -> dict[TimestampInt, ProblemsDict]:
    '''
    从文件和获取指定用户的历史练习情况信息
    
    :param uid: 洛谷uid
    :return: dict[此数据的时间戳(TimestampInt), 数据(ProblemsDict)] (无数据返回空字典)
    '''

    # 检查uid格式
    assert isinstance(uid, str)
    assert uid.isdecimal()

    passedproblems_history = {}
    if not os.path.exists(f"./passedProblemHistory/{uid}/"):
        return passedproblems_history

    for passedproblems_file in os.listdir(f"./passedProblemHistory/{uid}/"):
        if not os.path.isdir(f"./passedProblemHistory/{uid}/{passedproblems_file}"):
            timestamp, suffix = os.path.splitext(passedproblems_file)
            if suffix != '.json':
                raise FileExistsError(f"无法识别的文件: {passedproblems_file}")
            if not timestamp.isdecimal():
                raise FileExistsError(f"无法识别的文件: {passedproblems_file}")

            with open(f"./passedProblemHistory/{uid}/{passedproblems_file}", "r",
                      encoding = "utf-8") as f:
                passedproblems = dict(json.load(f))
            passedproblems_history[int(timestamp)] = passedproblems

    return passedproblems_history

def get_newest_passedproblems_fromfiles(uid: str) -> tuple[TimestampInt, ProblemsDict]:
    '''
    从文件和获取指定用户的最新一次保存的历史练习情况信息
    
    :param uid: 洛谷uid
    :return: tuple[此数据的时间戳(TimestampInt), 数据(ProblemsDict)] (无数据返回空字典)
    '''
    assert isinstance(uid, str)
    assert uid.isdecimal()
    
    if not os.path.exists(f"./passedProblemHistory/{uid}/"):
        return (0, {})
    
    files_timestamps = [int(os.path.splitext(i)[0]) for i in os.listdir(f"./passedProblemHistory/{uid}/")]
    if len(files_timestamps) == 0:
        return (0, {})
    

    latest = max(files_timestamps)
    with open(f"./passedProblemHistory/{uid}/{latest}.json", "r", encoding = "utf-8") as f:
        passedproblems = dict(json.load(f))
    return (latest, passedproblems)

def generate_history_dict(uid: str) -> None:
    '''
    生成history_dict
    
    :param uid: 洛谷uid
    '''
    assert isinstance(uid, str)
    assert uid.isdecimal()

    passedproblem_historys = get_passedproblems_fromfiles(uid)

    def compare_problems(old: ProblemsDict, new: ProblemsDict) -> list[dict[str, Any]]:
        new_passedproblems = deepcopy(PRACTICE_SITUATION_TEMPLATE)
        old_passedproblems_name = list(old.keys())
        for problem_name, problem_info in new.items():
            if problem_name not in old_passedproblems_name:
                new_passedproblems[problem_info["difficulty"]]["problems"][problem_name] \
                    = problem_info
        return new_passedproblems

    history_dict = {}
    timestamps =  sorted(passedproblem_historys.keys())
    for idx, timestamp in enumerate(timestamps):
        time1 = datetime.datetime.fromtimestamp(timestamp)
        if time1.strftime("%Y-%m-%d") in history_dict.keys():
            continue
        if 2 <= time1.hour <= 4:
            for i in timestamps[idx+1:]:
                time2 = datetime.datetime.fromtimestamp(i)
                time_delta = time2 - time1
                if 23 * 3600 < time_delta.total_seconds() < 25 * 3600:
                    p_s = compare_problems(
                        passedproblem_historys[timestamp], passedproblem_historys[i])

                    def calc_score(ps_with_d, k):
                        return len(ps_with_d["problems"]) * k
                    # calc_score = lambda ps_with_d, k: len(ps_with_d["problems"]) * k
                    score = {'sum': calc_score(p_s[0], 1) + calc_score(p_s[1], 5)
                             + calc_score(p_s[2], 5) + calc_score(p_s[3], 10)
                             + calc_score(p_s[4], 20) + calc_score(p_s[5], 50)
                             + calc_score(p_s[6], 100) + calc_score(p_s[7], 500)}
                    score['tooltip'] = '<br/>'.join( # <--- code shit
                        [f'<span style="color: {j["attr"]["color"]}">{j["attr"]["name"]}</span>: {len(j["problems"])}'
                            for j in p_s if len(j["problems"]) != 0]
                    ) if len(['-' for p in p_s if len(p["problems"])]) != 0 else '无新通过的题目'

                    history_dict[time1.strftime("%Y-%m-%d")] = {'score': score}
                    break
                if time_delta.total_seconds() > 25 * 3600:
                    break
    

    with open(f"./history_dict/{uid}.json", "w", encoding = "utf-8") as f:
        json.dump(history_dict, f)


def get_hitory_dict(uid: str) -> dict:
    '''
    获取history_dict
    
    :param uid: 洛谷uid
    '''
    assert isinstance(uid, str)
    assert uid.isdecimal()

    with open(f"./history_dict/{uid}.json", "r", encoding = "utf-8") as f:
        history_dict = dict(json.load(f))

    return history_dict