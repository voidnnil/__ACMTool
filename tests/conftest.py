from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

from tests.support.api import ApiClient, login
from tests.support.fake_upstreams import FakeUpstreams
from tests.support.harness import (
    build_backend_env,
    prepare_database,
    start_backend,
    start_vite,
    terminate_process,
)


@pytest.fixture()
def fake_upstreams():
    upstreams = FakeUpstreams()
    upstreams.start()
    try:
        yield upstreams
    finally:
        upstreams.close()


@pytest.fixture()
def backend_env(tmp_path, fake_upstreams):
    db_path = tmp_path / "acmtool.db"
    env = build_backend_env(db_path, fake_upstreams)
    prepare_database(db_path, env)
    return db_path, env


@pytest.fixture()
def live_server(backend_env, tmp_path):
    _, env = backend_env
    server = start_backend(env, tmp_path)
    try:
        yield server
    finally:
        terminate_process(server.process)


@pytest.fixture()
def api(live_server):
    client: ApiClient = login(live_server.base_url)
    try:
        yield client
    finally:
        client.close()


@pytest.fixture()
def vite_server(live_server, tmp_path):
    try:
        server = start_vite(live_server.base_url, tmp_path)
    except FileNotFoundError as error:
        pytest.skip(str(error))
    try:
        yield server
    finally:
        terminate_process(server.process)


@pytest.fixture()
def firefox_driver():
    pytest.importorskip("selenium", reason="selenium is required for browser tests")
    firefox_path = shutil.which("firefox")
    if firefox_path is None and Path("/usr/bin/firefox").exists():
        firefox_path = "/usr/bin/firefox"
    if firefox_path is None:
        pytest.skip("Firefox is not installed")

    from selenium import webdriver
    from selenium.webdriver.firefox.options import Options
    from selenium.webdriver.firefox.service import Service

    options = Options()
    options.binary_location = firefox_path
    options.add_argument("-headless")
    options.add_argument("--width=1280")
    options.add_argument("--height=900")

    geckodriver = os.environ.get("GECKODRIVER")
    service = Service(executable_path=geckodriver) if geckodriver else Service()
    driver = webdriver.Firefox(service=service, options=options)
    driver.set_window_size(1280, 900)
    try:
        yield driver
    finally:
        driver.quit()
