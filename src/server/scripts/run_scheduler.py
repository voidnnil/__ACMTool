"""独立运行的每日活动同步调度进程。"""

import logging
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

SERVER_DIR = Path(__file__).resolve().parent.parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from apscheduler.executors.pool import ThreadPoolExecutor
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select

from app import create_app
from app.extensions import db
from app.models import User
from app.services.activity_sync import sync_atcoder_user, sync_luogu_user

SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")
LUOGU_SYNC_HOUR = 23
LUOGU_SYNC_MINUTE = 50
ATCODER_SYNC_HOUR = 23
ATCODER_SYNC_MINUTE = 55
LOGGER = logging.getLogger("acmtool.scheduler")


def _find_first_user() -> User | None:
    return db.session.scalar(select(User).order_by(User.id).limit(1))


def run_sync_job(app, source: str) -> None:
    with app.app_context():
        try:
            user = _find_first_user()
            if user is None:
                LOGGER.info("跳过 %s 定时同步：尚未初始化用户", source)
                return

            if source == "luogu":
                if not (user.luogu_uid or "").strip():
                    LOGGER.info("跳过洛谷定时同步：未配置洛谷 UID")
                    return
                result = sync_luogu_user(user.id)
            elif source == "atcoder":
                if not (user.atcoder_handle or "").strip():
                    LOGGER.info("跳过 AtCoder 定时同步：未配置 AtCoder 用户名")
                    return
                result = sync_atcoder_user(user.id)
            else:
                raise ValueError(f"未知同步来源：{source}")
        except Exception:
            db.session.rollback()
            LOGGER.exception("%s 定时同步失败", source)
            return

        LOGGER.info("%s 定时同步完成：%s", source, result)


def build_scheduler(app) -> BlockingScheduler:
    scheduler = BlockingScheduler(
        timezone=SHANGHAI_TZ,
        executors={"default": ThreadPoolExecutor(max_workers=1)},
        job_defaults={
            "coalesce": True,
            "max_instances": 1,
            "misfire_grace_time": 3600,
        },
    )
    scheduler.add_job(
        run_sync_job,
        CronTrigger(
            hour=LUOGU_SYNC_HOUR,
            minute=LUOGU_SYNC_MINUTE,
            timezone=SHANGHAI_TZ,
        ),
        args=[app, "luogu"],
        id="sync_luogu",
        name="每日洛谷通过题目差分同步",
    )
    scheduler.add_job(
        run_sync_job,
        CronTrigger(
            hour=ATCODER_SYNC_HOUR,
            minute=ATCODER_SYNC_MINUTE,
            timezone=SHANGHAI_TZ,
        ),
        args=[app, "atcoder"],
        id="sync_atcoder",
        name="每日 AtCoder 比赛历史同步",
    )
    return scheduler


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app = create_app()
    scheduler = build_scheduler(app)
    LOGGER.info(
        "活动同步调度进程启动：洛谷每日 %02d:%02d，AtCoder 每日 %02d:%02d"
        "（Asia/Shanghai）",
        LUOGU_SYNC_HOUR,
        LUOGU_SYNC_MINUTE,
        ATCODER_SYNC_HOUR,
        ATCODER_SYNC_MINUTE,
    )
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        LOGGER.info("活动同步调度进程停止")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
