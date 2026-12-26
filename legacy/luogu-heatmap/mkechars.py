'''生成charts'''
import os
import datetime
import json
from typing import Literal, Union, Any

from pyecharts import options as opts
import pyecharts
from pyecharts.globals import ThemeType
from pyecharts.commons.utils import JsCode
from pyecharts.render import make_snapshot
from snapshot_selenium import snapshot
from selenium import webdriver
from jinja2 import Environment, FileSystemLoader

from libs.config import Config
from libs.database import get_info_and_passedproblems


SIZE = (800, 140)

TimestampInt = int
ProblemIdStr = str
ProblemsDict = dict[ProblemIdStr, dict[Literal["title", "difficulty", "type"], Union[str, int]]]
NameColorStr = Literal["Gray", "Blue", "Green", "Orange", "Red", "Purple", "Cheater"]

COLORS_MAPPING: dict[NameColorStr, str] = { # 名字颜色与十六进制色值对应
    "Gray": "#bbb",
    "Blue": "#0e90d2",
    "Green": "#5eb95e",
    "Orange": "#e67e22",
    "Red": "#e74c3c",
    "Purple": "#8e44ad",
    "Cheater": "#996600",
}

def draw_and_save(uid: str):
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
                    raise FileExistsError("无法识别的文件: %s" % passedproblems_file)
                if not timestamp.isdecimal():
                    raise FileExistsError("无法识别的文件: %s" % passedproblems_file)
                
                with open(f"./passedProblemHistory/{uid}/{passedproblems_file}", "r") as f:
                    passedproblems = dict(json.load(f))
                passedproblems_history[int(timestamp)] = passedproblems
        
        return passedproblems_history

    passedproblem_historys = get_passedproblems_fromfiles(uid)


    def compare_problems(old: ProblemsDict, new: ProblemsDict) -> list[dict[str, Any]]:
        new_passedproblems = [
            {"problems": {}, "attr": {'name': '暂无评定', 'comname': '灰题', 'color': 'rgb(191, 191, 191)'}}, # 暂无评定
            {"problems": {}, "attr": {'name': '入门', 'comname': '红题', 'color': 'rgb(254, 76, 97)'}}, # 入门
            {"problems": {}, "attr": {'name': '普及-', 'comname': '橙题', 'color': 'rgb(243, 156, 17)'}}, # 普及-
            {"problems": {}, "attr": {'name': '普及/提高-', 'comname': '黄题', 'color': 'rgb(255, 193, 22)'}}, # 普及/提高-
            {"problems": {}, "attr": {'name': '普及+/提高', 'comname': '绿题', 'color': 'rgb(82, 196, 26)'}}, # 普及+/提高
            {"problems": {}, "attr": {'name': '提高+/省选-', 'comname': '蓝题', 'color': 'rgb(52, 152, 219)'}}, # 提高+/省选-
            {"problems": {}, "attr": {'name': '省选/NOI-', 'comname': '紫题', 'color': 'rgb(157, 61, 207)'}}, # 省选/NOI
            {"problems": {}, "attr": {'name': 'NOI/NOI+/CTSC', 'comname': '黑题', 'color': 'rgb(14, 29, 105)'}}  # NOI/NOI+/CTSC
        ]
        old_passedproblems_name = list(old.keys())
        for problem_name, problem_info in new.items():
            if problem_name not in old_passedproblems_name:
                new_passedproblems[problem_info["difficulty"]]["problems"][problem_name] = problem_info
        return new_passedproblems

    # if len(passedproblem_historys) != 0:
    #     closest_time = max(passedproblem_historys.keys())

    history_dict = {}
    timestamps =  sorted(passedproblem_historys.keys())
    calc_score = lambda ps_with_d, k: len(ps_with_d["problems"]) * k

    for idx, timestamp in enumerate(timestamps):
        time1 = datetime.datetime.fromtimestamp(timestamp)
        if time1.strftime("%Y-%m-%d") in history_dict.keys():
            continue
        if 2 <= time1.hour <= 4:
            for i in timestamps[idx+1:]:
                time2 = datetime.datetime.fromtimestamp(i)
                time_delta = time2 - time1
                if 23 * 3600 < time_delta.total_seconds() < 25 * 3600:
                    p_s = compare_problems(passedproblem_historys[timestamp], passedproblem_historys[i])
                    score = {'sum': calc_score(p_s[0], 1) + calc_score(p_s[1], 5) + calc_score(p_s[2], 5) + calc_score(p_s[3], 10) + calc_score(p_s[4], 20) + calc_score(p_s[5], 50) + calc_score(p_s[6], 100) + calc_score(p_s[7], 500)}
                    score['tooltip'] = '<br/>'.join(
                        [f'<span style="color: {j["attr"]["color"]}">{j["attr"]["name"]}</span>: {len(j["problems"])}' for j in p_s if len(j["problems"]) != 0]
                    ) if len(['-' for p in p_s if len(p["problems"])]) != 0 else '无新通过的题目'

                    history_dict[time1.strftime("%Y-%m-%d")] = {'score': score}
                    break
                elif time_delta.total_seconds() > 25 * 3600:
                    break

    chart = pyecharts.charts.HeatMap(
        opts.InitOpts(f"{SIZE[0]+80}px", f"{SIZE[1]+115}px", renderer='svg')
    ) 

    def getPassedproblemsData():
        '''生成图表data'''
        data = []
        for date, dayinfo in history_dict.items():
            score = dayinfo['score']['sum'];
            if score == 0:
                data.append({
                    "value": [date, score],
                    "tooltip": {
                        "formatter": dayinfo['score']['tooltip']
                    },
                    "itemStyle": {
                        "normal": {
                            "color": "#EEEEEE"
                        }
                    }
                })
            else:
                data.append({
                    "value": [date, score],
                    "tooltip": {
                        "formatter": dayinfo['score']['tooltip']
                    }
                })
        return data
    name, color, _ = get_info_and_passedproblems(uid)
    config = {
        "title": {
            "top": 8,
            "left": 13,
            
            "text": name,
            "textStyle" :{
                "color": COLORS_MAPPING[color],
                "fontFamily":'Inter, BlinkMacSystemFont, "Segoe UI", "Roboto", "Oxygen", "Ubuntu", "Cantarell", "Fira Sans", "Droid Sans", "Helvetica Neue", sans-serif',
                "fontSize":24,
            },
            "subtext": "近300日练习记录",
            "subtextStyle" :{
                "fontFamily":'Inter, BlinkMacSystemFont, "Segoe UI", "Roboto", "Oxygen", "Ubuntu", "Cantarell", "Fira Sans", "Droid Sans", "Helvetica Neue", sans-serif',
                "fontSize":18,
            },
        },
        
        "tooltip": {},
        "visualMap": [
            {
                "show": False,
                "type": 'continuous',
                "min": 221,
                "inRange":{
                    "color": Config.INRANGE_COLORS.get(uid, Config.INRANGE_COLORS_DEFAULT)[-1]
                }
            },
            {
                "show": True,
                "type": 'piecewise',
                "splitNumber": 1,
                "pieces": [
                    {"value": 0, "label": "未做题", "color": "#EEEEEE"}
                ],
                "orient": "horizontal",
                "right": 50,
                "top": 25,
                "itemWidth": 30,
                "itemHeight": 17,
            },
            {
                "show": True,
                "min": 1,
                "max": 220,
                "type": 'continuous',
                "text": ['220', '题目权值和:  1'],
                "align": "center",
                "inRange":{
                    "color": Config.INRANGE_COLORS.get(uid, Config.INRANGE_COLORS_DEFAULT),
                    "symbolSize": 10,
                    "symbol": "rect",
                },
                "orient": "horizontal",
                "right": 160,
                "top": 25,
                "itemWidth": 17,
                "itemHeight": 130,
            },
        ],
        "calendar": {
            'height': SIZE[1],
            'width': SIZE[0],
            "top": 95,
            # "bottom": 30,
            "left": 30,
            "right": 60,
            "cellSize": ['auto', 'auto'],
            "range": [(datetime.datetime.now() - datetime.timedelta(days=300)).strftime("%Y-%m-%d"), datetime.datetime.now().strftime("%Y-%m-%d")],
            "itemStyle": {
                "borderWidth": 0.5
            },
            "yearLabel": { "show": False }
        },
        "series": {
            "type": 'heatmap',
            "coordinateSystem": 'calendar',
            "data": getPassedproblemsData(),
        },
    }


    chart.options = config

    class MySnapshot:
        '''自定义engine'''
        @staticmethod
        def make_snapshot(**kwargs):
            '''生成截图'''
            options = webdriver.ChromeOptions()
            options.add_argument("headless")
            options.add_argument("--disable-gpu")
            options.add_argument("no-sandbox")
            options.add_argument("--lang=zh")
            kwargs["driver"] = webdriver.Chrome(options=options)
            return snapshot.make_snapshot(**kwargs)

    make_snapshot(
        MySnapshot,
        chart.render(f"outputimg/{uid}.html", "chartsvg.jinja2",
            Environment(
                keep_trailing_newline=True,
                trim_blocks=True,
                lstrip_blocks=True,
                loader=FileSystemLoader(
                    os.path.join(
                        os.path.abspath(os.path.dirname(__file__)), "templates"
                    )
                ),
            ),
        ),
        f'outputimg/{uid}.svg',delay=0
    )
