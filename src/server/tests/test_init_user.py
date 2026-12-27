import builtins
import importlib.util
from pathlib import Path

import pytest
from sqlalchemy import select
from werkzeug.security import check_password_hash

from app import create_app
from app.extensions import db
from app.models import User

SCRIPT_PATH = Path(__file__).resolve().parent.parent / "scripts" / "init_user.py"


@pytest.fixture()
def init_user_module():
    spec = importlib.util.spec_from_file_location("init_user_script", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def patched_prompts(monkeypatch, init_user_module):
    def _patch(username_answers, password_answers):
        username_iter = iter(username_answers)
        password_iter = iter(password_answers)
        monkeypatch.setattr(builtins, "input", lambda prompt="": next(username_iter))
        monkeypatch.setattr(
            init_user_module.getpass, "getpass", lambda prompt="": next(password_iter)
        )

    return _patch


def _fail_on_prompt(monkeypatch, init_user_module):
    monkeypatch.setattr(builtins, "input", lambda *args: pytest.fail("不应提示输入用户名"))
    monkeypatch.setattr(
        init_user_module.getpass, "getpass", lambda *args: pytest.fail("不应提示输入密码")
    )


def test_init_user_reports_missing_users_table(
    tmp_path, monkeypatch, capsys, init_user_module
):
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'unmigrated.db'}",
        }
    )
    monkeypatch.setattr(init_user_module, "create_app", lambda: app)
    _fail_on_prompt(monkeypatch, init_user_module)

    exit_code = init_user_module.main()

    assert exit_code == 1
    stderr = capsys.readouterr().err
    assert "flask --app app db upgrade" in stderr


def test_init_user_refuses_when_user_exists(app, monkeypatch, capsys, init_user_module):
    with app.app_context():
        user = User(username="existing")
        user.set_password("existing-password")
        db.session.add(user)
        db.session.commit()
    monkeypatch.setattr(init_user_module, "create_app", lambda: app)
    _fail_on_prompt(monkeypatch, init_user_module)

    exit_code = init_user_module.main()

    assert exit_code == 1
    assert "已存在用户" in capsys.readouterr().err
    with app.app_context():
        assert db.session.scalar(select(User).limit(1)).username == "existing"


@pytest.mark.parametrize(
    ("username_input", "expected_username"),
    [("", "用户"), ("  alice  ", "alice")],
)
def test_init_user_creates_first_user(
    app,
    monkeypatch,
    init_user_module,
    patched_prompts,
    username_input,
    expected_username,
):
    monkeypatch.setattr(init_user_module, "create_app", lambda: app)
    patched_prompts([username_input], ["secret-password", "secret-password"])

    exit_code = init_user_module.main()

    assert exit_code == 0
    with app.app_context():
        user = db.session.scalar(select(User))
        assert user.username == expected_username
        assert user.password_hash != "secret-password"
        assert check_password_hash(user.password_hash, "secret-password")


def test_init_user_reprompts_after_empty_password(
    app, monkeypatch, init_user_module, patched_prompts
):
    monkeypatch.setattr(init_user_module, "create_app", lambda: app)
    patched_prompts(["alice"], ["", "secret-password", "secret-password"])

    exit_code = init_user_module.main()

    assert exit_code == 0
    with app.app_context():
        user = db.session.scalar(select(User))
        assert check_password_hash(user.password_hash, "secret-password")
