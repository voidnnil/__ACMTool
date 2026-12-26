"""初始化app"""
import atexit
import os

from flask import Flask
from flask_apscheduler import APScheduler

from app.routes.user import userapp
from libs.logger import logger
from libs.config import Config
from libs.database import get_info_and_passedproblems, save_passedproblems_tofile, generate_history_dict
from mkechars import draw_and_save


def task():
    '''定时获取做题情况'''
    logger.info('执行定时任务"job_get_passedproblem"...')
    for uid in Config.UID_LIST:
        logger.info('获取并保存uid=%s的练习数据...', uid)
        try:
            _, _, passedproblem = get_info_and_passedproblems(uid)
            save_passedproblems_tofile(passedproblem, uid)
            generate_history_dict(uid)
        except Exception as err:
            logger.error('获取并保存uid=%s的练习数据时出错: %s', uid, repr(err))
        if uid in Config.UID_DRAWSVG:
            logger.info('绘制uid=%s的SVG...', uid)
            try:
                draw_and_save(uid)
            except Exception as err:
                logger.error('绘制uid=%s的SVG时出错: %s', uid, repr(err))

    logger.info('定时任务"job_get_passedproblem"执行完成\n')

def init_scheduler(app: Flask):
    '''初始化task'''
    try:
        import fcntl
    except ModuleNotFoundError:
        logger.warning('未找到fcntl模块, 可能导致task多次执行!')
        scheduler = APScheduler()
        scheduler.init_app(app)
        scheduler.start()
        logger.info('定时任务已注册')
    else:
        f = open("scheduler.lock", "wb")
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            scheduler = APScheduler()
            scheduler.init_app(app)
            scheduler.start()
            logger.info('定时任务已注册')
        except Exception as err:
            logger.warning("创建任务时捕获到异常 %s , 但这可能为正常措施", repr(err))
        def unlock():
            fcntl.flock(f, fcntl.LOCK_UN)
            f.close()
        atexit.register(unlock)


app = Flask(__name__, root_path = os.getcwd())
app.config.from_object(Config)
app.register_blueprint(userapp)



if __name__ == '__main__':
    app.config['TEMPLATES_AUTO_RELOAD'] = True
    app.run(host='0.0.0.0', port=8000, debug=True)
