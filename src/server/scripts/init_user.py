"""交互式初始化唯一用户。仅在尚无用户且已完成数据库迁移时可用。"""

import getpass
import sys
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parent.parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from app import create_app
from app.extensions import db
from app.models import User

DEFAULT_USERNAME = "用户"
MIGRATION_HINT = "请先在 src/server 目录运行：flask --app app db upgrade"


def _prompt_username() -> str:
    username = input(f"用户名（直接回车使用默认值“{DEFAULT_USERNAME}”）: ").strip()
    return username or DEFAULT_USERNAME


def _prompt_password() -> str:
    while True:
        password = getpass.getpass("密码（输入时不显示）: ")
        if not password.strip():
            print("密码不能为空，请重新输入。", file=sys.stderr)
            continue
        confirmation = getpass.getpass("请再次输入密码: ")
        if password != confirmation:
            print("两次输入的密码不一致，请重新输入。", file=sys.stderr)
            continue
        return password


def main() -> int:
    app = create_app()
    with app.app_context():
        try:
            existing_user = db.session.scalar(select(User).limit(1))
        except OperationalError:
            db.session.rollback()
            print(f"错误：users 表不存在，数据库尚未迁移。{MIGRATION_HINT}", file=sys.stderr)
            return 1

        if existing_user is not None:
            print("错误：已存在用户，初始化脚本只能在尚无用户时运行。", file=sys.stderr)
            return 1

        try:
            username = _prompt_username()
            password = _prompt_password()
        except (EOFError, KeyboardInterrupt):
            print("\n已取消初始化，未创建用户。", file=sys.stderr)
            return 1

        user = User(username=username)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        print(f"用户“{username}”初始化完成。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
