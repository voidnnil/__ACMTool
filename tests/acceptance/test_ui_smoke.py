from __future__ import annotations

from urllib.parse import urlparse

import pytest

pytest.importorskip("selenium")

from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from tests.support.harness import TEST_PASSWORD

pytestmark = pytest.mark.browser

MARKDOWN_REPLY = """## 对话总结

**加粗**文本与 `行内代码`。

```python
print("ok")
```

| 列 | 值 |
| --- | --- |
| A | 1 |

[AtCoder](https://atcoder.jp/)

<script>window.__md_xss = "script"</script>

<img src="x" onerror="window.__md_xss = 'image'">
"""


def _path(driver) -> str:
    return urlparse(driver.current_url).path


def test_browser_login_heatmap_key_and_markdown_chat(
    vite_server,
    fake_upstreams,
    firefox_driver,
):
    driver = firefox_driver
    wait = WebDriverWait(driver, 30)

    driver.get(f"{vite_server.base_url}/login")
    wait.until(lambda current: _path(current) == "/login")
    driver.find_element(By.ID, "login-password").send_keys(TEST_PASSWORD)
    driver.find_element(By.CSS_SELECTOR, "form button[type=submit]").click()
    wait.until(lambda current: _path(current) == "/")

    wait.until(
        EC.presence_of_element_located(
            (By.CSS_SELECTOR, '[data-testid="activity-heatmap"]')
        )
    )
    wait.until(
        lambda current: len(
            current.find_elements(
                By.CSS_SELECTOR,
                '[data-testid="activity-heatmap"] button[data-date]',
            )
        )
        > 0
    )
    initial_cell_count = len(
        driver.find_elements(
            By.CSS_SELECTOR,
            '[data-testid="activity-heatmap"] button[data-date]',
        )
    )

    driver.find_element(
        By.CSS_SELECTOR, '[data-testid="heatmap-range-nine-three"]'
    ).click()
    wait.until(
        lambda current: len(
            current.find_elements(
                By.CSS_SELECTOR,
                '[data-testid="activity-heatmap"] button[data-date]',
            )
        )
        > initial_cell_count
    )

    driver.find_element(By.CSS_SELECTOR, '[data-testid="heatmap-view-list"]').click()
    wait.until(
        EC.visibility_of_element_located(
            (By.CSS_SELECTOR, '[data-testid="activity-list-view"]')
        )
    )
    wait.until(
        lambda current: len(
            current.find_elements(
                By.CSS_SELECTOR, '[data-testid="activity-list-row"]'
            )
        )
        > 0
    )

    driver.execute_script("window.scrollTo(0, 0)")
    driver.find_element(By.LINK_TEXT, "配置").click()
    wait.until(lambda current: _path(current) == "/settings")

    key_input = wait.until(
        EC.visibility_of_element_located(
            (By.CSS_SELECTOR, '[data-testid="llm-api-key"]')
        )
    )
    driver.execute_script(
        "arguments[0].scrollIntoView({block: 'center'});", key_input
    )
    key_input.send_keys("sk-browser-acceptance-test-key")
    driver.find_element(By.CSS_SELECTOR, '[data-testid="llm-settings-save"]').click()
    wait.until(
        lambda current: "已配置"
        in current.find_element(
            By.CSS_SELECTOR, '[data-testid="llm-settings-status"]'
        ).text
    )

    fake_upstreams.queue_chat_message(MARKDOWN_REPLY)

    driver.find_element(By.LINK_TEXT, "AI 助手").click()
    wait.until(lambda current: _path(current) == "/chat")
    message_input = wait.until(
        EC.element_to_be_clickable(
            (By.CSS_SELECTOR, '[data-testid="chat-message-input"]')
        )
    )
    assert message_input.is_enabled()
    message_input.send_keys("请返回一段 Markdown")
    driver.find_element(By.CSS_SELECTOR, '[data-testid="chat-send"]').click()

    markdown = wait.until(
        EC.visibility_of_element_located(
            (
                By.CSS_SELECTOR,
                '[data-testid="chat-message"][data-role="assistant"] '
                '[data-testid="chat-markdown"]',
            )
        )
    )
    wait.until(lambda current: markdown.find_elements(By.CSS_SELECTOR, "h2"))

    assert markdown.find_element(By.CSS_SELECTOR, "h2").text == "对话总结"
    assert markdown.find_element(By.CSS_SELECTOR, "strong").text == "加粗"
    assert markdown.find_element(By.CSS_SELECTOR, "pre code").text.strip() == 'print("ok")'
    assert len(markdown.find_elements(By.CSS_SELECTOR, "table tr")) == 2

    link = markdown.find_element(By.CSS_SELECTOR, 'a[href="https://atcoder.jp/"]')
    assert link.get_attribute("target") == "_blank"
    assert "noopener" in (link.get_attribute("rel") or "")

    assert markdown.find_elements(By.CSS_SELECTOR, "script") == []
    assert driver.execute_script("return window.__md_xss ?? null;") is None
