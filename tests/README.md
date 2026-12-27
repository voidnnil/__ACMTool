# 根目录自动化测试

`tests/` 是黑盒验收测试层，与 `src/server/tests/` 的纯后端单元测试分开。它覆盖：

- `acceptance/`：登录、热力图、重要日期、颜色、账号配置、AI 对话和浏览器冒烟
- `boundary/`：鉴权、格式、长度、数量、日期范围和模型错误边界
- `fake_model/`：用本地假 DeepSeek 驱动真实后端，验证工具调用和模型错误

测试会创建临时 SQLite、从零执行迁移、生成固定演示活动，并启动独立端口的后端进程。不会读取或修改真实数据库，也不会调用真实 DeepSeek API 或 AtCoder 网站。

## 依赖

- Python 3.12
- Node.js + 前端 `node_modules`
- Firefox + geckodriver（仅浏览器冒烟需要）

建议用独立虚拟环境：

```bash
cd /path/to/repo
python3 -m venv .venv
.venv/bin/python -m pip install -r tests/requirements.txt
cd src/web && npm ci && cd ../..
```

`tests/requirements.txt` 会通过 `-r ../src/server/requirements.txt` 安装后端依赖，并额外安装 Selenium。

如果当前环境已有 `src/server/.venv` 依赖目录但不便创建虚拟环境，可以只额外安装测试用的 Selenium，再通过 `PYTHONPATH` 运行：

```bash
python3 -m pip install --target /tmp/acmtool-test-deps selenium==4.55.0
PYTHONPATH=src/server/.venv:/tmp/acmtool-test-deps:src/server \
  GECKODRIVER=/path/to/geckodriver python3 -m pytest
```

浏览器测试所需的 Firefox 和 geckodriver 不放在仓库里。优先通过 `GECKODRIVER` 指定驱动：

```bash
export GECKODRIVER=/path/to/geckodriver
```

未设置时由 Selenium Manager 尝试查找/下载；如果环境没有 Selenium、Firefox 或前端依赖，浏览器用例会跳过。

## 运行

```bash
# 全部测试
.venv/bin/python -m pytest

# 只跑 API 验收、边界和假模型（不启动浏览器）
.venv/bin/python -m pytest -m "not browser"

# 只跑浏览器冒烟
.venv/bin/python -m pytest -m browser
```

也可以单独运行某类：

```bash
.venv/bin/python -m pytest tests/acceptance
.venv/bin/python -m pytest tests/boundary
.venv/bin/python -m pytest tests/fake_model
```

## 测试用上游开关

生产默认仍指向 DeepSeek 和 AtCoder 官方地址；测试进程通过环境变量覆盖到本地假服务：

- `DEEPSEEK_CHAT_URL`：DeepSeek chat-completions 完整 URL
- `ATCODER_CONTESTS_URL`：AtCoder 未来赛事页面 URL

不设置时分别回落到官方地址。测试不使用真实 API Key。
