"""手动执行一次洛谷/AtCoder 活动同步。"""

import argparse
import sys
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parent.parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app import create_app
from app.crawlers import ActivityCrawlError
from app.extensions import db
from app.models import User
from app.services.activity_sync import sync_atcoder_user, sync_luogu_user

SOURCE_CHOICES = ("all", "luogu", "atcoder")


def _format_luogu_result(result: dict[str, object]) -> str:
    if result["baseline"]:
        return (
            f"基线已建立：抓取 {result['fetched_count']} 题，"
            f"保存基线 {result['baseline_snapshot_count']} 题（不计入历史活动）"
        )
    return (
        f"抓取 {result['fetched_count']} 题，新增通过 {result['new_count']} 题，"
        f"难度更新 {result['difficulty_updated_count']} 题"
    )


def _format_atcoder_result(result: dict[str, object]) -> str:
    series_counts = result["series_counts"]
    series_text = "，".join(
        f"{series} {count}" for series, count in series_counts.items()
    )
    if not series_text:
        series_text = "无 ABC/ARC/AGC 记录"
    return (
        f"账号 {result['account']}，抓取 {result['fetched_count']} 场"
        f"（{series_text}）"
    )


def _sync_one_source(user, source: str) -> bool:
    if source == "luogu":
        if not (user.luogu_uid or "").strip():
            print("跳过洛谷：未配置洛谷 UID", file=sys.stderr)
            return False
        try:
            result = sync_luogu_user(user.id)
        except (ActivityCrawlError, ValueError, SQLAlchemyError) as error:
            db.session.rollback()
            print(f"洛谷同步失败：{error}", file=sys.stderr)
            return False
        print(f"洛谷同步完成（{_format_luogu_result(result)}）")
        return True

    if not (user.atcoder_handle or "").strip():
        print("跳过 AtCoder：未配置 AtCoder 用户名", file=sys.stderr)
        return False
    try:
        result = sync_atcoder_user(user.id)
    except (ActivityCrawlError, ValueError, SQLAlchemyError) as error:
        db.session.rollback()
        print(f"AtCoder 同步失败：{error}", file=sys.stderr)
        return False
    print(f"AtCoder 同步完成（{_format_atcoder_result(result)}）")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="同步当前用户的洛谷通过题目差分与 AtCoder 比赛历史"
    )
    parser.add_argument(
        "--source",
        choices=SOURCE_CHOICES,
        default="all",
        help="只同步指定来源，默认同步全部",
    )
    args = parser.parse_args(argv)

    app = create_app()
    sources = (
        ["luogu", "atcoder"] if args.source == "all" else [args.source]
    )
    with app.app_context():
        user = db.session.scalar(select(User).order_by(User.id).limit(1))
        if user is None:
            print(
                "尚未初始化用户，请先运行 python scripts/init_user.py",
                file=sys.stderr,
            )
            return 1

        all_succeeded = True
        for source in sources:
            if not _sync_one_source(user, source):
                all_succeeded = False

    return 0 if all_succeeded else 1


if __name__ == "__main__":
    raise SystemExit(main())
