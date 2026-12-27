import importlib.util
import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from app.crawlers import ActivityCrawlError
from app.extensions import db
from app.models import User

SCRIPT_PATH = Path(__file__).resolve().parent.parent / "scripts" / "run_scheduler.py"
SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")


@pytest.fixture()
def scheduler_module():
    spec = importlib.util.spec_from_file_location(
        "run_scheduler_script", SCRIPT_PATH
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_scheduler_builds_daily_shanghai_jobs(app, scheduler_module):
    scheduler = scheduler_module.build_scheduler(app)
    jobs = {job.id: job for job in scheduler.get_jobs()}
    reference = datetime(2026, 12, 27, 14, 0, tzinfo=SHANGHAI_TZ)

    assert set(jobs) == {"sync_luogu", "sync_atcoder"}
    assert jobs["sync_luogu"].trigger.get_next_fire_time(
        None, reference
    ) == datetime(2026, 12, 27, 23, 50, tzinfo=SHANGHAI_TZ)
    assert jobs["sync_atcoder"].trigger.get_next_fire_time(
        None, reference
    ) == datetime(2026, 12, 27, 23, 55, tzinfo=SHANGHAI_TZ)


@pytest.mark.parametrize(
    ("source", "expected_message"),
    [
        ("luogu", "未配置洛谷 UID"),
        ("atcoder", "未配置 AtCoder 用户名"),
    ],
)
def test_scheduler_job_skips_unconfigured_account(
    app, user_id, scheduler_module, caplog, source, expected_message
):
    # 测试夹具中的 Alembic fileConfig 会停用已创建的 logger。
    scheduler_module.LOGGER.disabled = False
    with caplog.at_level(logging.INFO, logger="acmtool.scheduler"):
        scheduler_module.run_sync_job(app, source)

    assert expected_message in caplog.text


def test_scheduler_job_catches_sync_errors(
    app, user_id, scheduler_module, monkeypatch, caplog
):
    scheduler_module.LOGGER.disabled = False
    with app.app_context():
        user = db.session.get(User, user_id)
        user.luogu_uid = "898989"
        db.session.commit()

    def _raise_sync(user_id, **kwargs):
        raise ActivityCrawlError("boom")

    monkeypatch.setattr(
        scheduler_module, "sync_luogu_user", _raise_sync
    )
    with caplog.at_level(logging.ERROR, logger="acmtool.scheduler"):
        scheduler_module.run_sync_job(app, "luogu")

    assert "定时同步失败" in caplog.text
    assert "boom" in caplog.text
