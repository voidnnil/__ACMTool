"""
flask配置
"""
from dataclasses import dataclass

@dataclass
class Config:
    '''flask配置'''
    JOBS = [
        {
            'id': 'job_get_passedproblem',
            'func': "app.init" + ':task',
            'args': (),
            'trigger': 'cron',
            'day': '*',
            'hour': '3',
            'minute': '0',
            'second': '0'
        }
    ]
    SCHEDULER_API_ENABLED = True
    UID_LIST = ["898989", "403779"]
    UID_DRAWSVG = ["898989", "403779"]
    INRANGE_COLORS_DEFAULT = ['#bffcfb', '#00989a']
    INRANGE_COLORS = {
        "403779": ['#fcd2a3', '#92dd82'],
        "898989": ["#92FFC0", "#002661"]
    }
