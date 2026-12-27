# asgmt2-ACMTool

面向 ACMer/OIer 的做题与网赛日志统计工具：通过日历热力图展示近期洛谷做题和 AtCoder 参赛情况，管理重要日期和自定义配色，并提供接入 DeepSeek 官方 API 的 AI 助手。

项目为**单用户**应用，不提供注册入口；首次启动通过脚本初始化唯一用户。

## 功能

- **活动热力图**：按日期汇总洛谷通过题目数与 AtCoder 比赛，悬浮查看题目难度、比赛和 rating 变化等明细。
- **活跃度计分**：按洛谷难度系数、AtCoder 系列基础分和 rating 正增长额外积分计算每日得分。
- **日历范围与视图**：支持日历视图、自定义日期范围；支持热力图与列表视图切换。
- **重要日期**：在日历上添加、修改、删除重要日期，悬浮时显示日期及事项名称。
- **自定义配色**：在配置页设置两种渐变颜色；无活动日期固定显示灰色。
- **账号与同步**：配置洛谷 UID 和 AtCoder 用户名，支持手动同步和每日定时同步。
- **AI 助手**：用户在配置页填写自己的 DeepSeek API Key 后，可以自然语言对话，并通过工具查询未来 AtCoder 比赛、添加/删除重要日期、汇总近期做题与比赛情况。

## 技术栈

- 前端：Vue 3、Vite、TypeScript、Pinia、Vue Router、Axios、marked、DOMPurify
- 后端：Python 3.12、Flask、SQLAlchemy、Flask-Migrate、Flask-JWT-Extended
- 数据与抓取：SQLite、requests、BeautifulSoup、APScheduler
- 部署：Docker Compose（前端 Nginx + 后端 Gunicorn + 调度器）
- 测试：pytest；浏览器冒烟使用 Selenium + Firefox；根目录测试使用本地假 DeepSeek 与假 AtCoder 上游

## 目录结构

```text
.
├── docs/                 # 规格与开发日志
├── src/server/           # Flask 后端、迁移、同步脚本、Dockerfile 与 compose
├── src/web/              # Vue 3 + Vite 前端、Dockerfile 与 Nginx 配置
└── tests/                # 黑盒验收、边界和假模型自动化测试
```

## 快速部署

部署方式二选一：生产环境使用 Docker Compose 一键启动前后端；需要修改源码或调试前端时使用本地开发模式。

### 准备环境变量

以下命令从仓库根目录执行。生产部署只需 Docker 与 Docker Compose v2；本地开发还需要 Python 3.12（含 venv）和 Node.js 20.19+ / 22.12+。

```bash
cp src/server/.env.example src/server/.env
```

编辑 `src/server/.env`，至少将 `SECRET_KEY` 和 `JWT_SECRET_KEY` 替换为随机值（例如 `openssl rand -hex 32` 的输出）。`.env` 和数据库文件已在 `.gitignore` 中，不要提交。

### 方式一：生产部署（Docker Compose，前端 + 后端）

Compose 包含三个服务：

- `frontend`：多阶段构建前端静态资源，由 Nginx 提供页面，并将 `/api/` 反向代理到后端
- `server`：启动前自动执行数据库迁移，使用 Gunicorn 提供 API
- `scheduler`：每日自动同步洛谷/AtCoder 活动

在仓库根目录执行：

```bash
cd src/server
docker compose up -d --build
docker compose exec server python scripts/init_user.py
```

启动后访问 <http://服务器地址:8080>。数据库位于 Docker 卷 `server_data`，容器重建不会丢失。

后端 API 也绑定在宿主机 `127.0.0.1:8000`，仅用于本机调试；对外只需暴露前端端口 8080。正式公网部署建议在 8080 前再加一层 HTTPS 反向代理。

常用运维命令（均在 `src/server` 目录执行）：

```bash
docker compose ps
docker compose logs -f server scheduler frontend
docker compose up -d --build   # 修改代码或配置后重建并更新
docker compose down            # 停止并移除容器，保留 server_data 卷
```

### 方式二：本地开发

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r src/server/requirements.txt

cd src/server
python -m flask --app app db upgrade
python scripts/init_user.py
cd ../..

cd src/web
npm ci
cd ../..
```

本地开发时后端、前端和调度器是独立进程，需分别启动。

**后端 API：**

```bash
cd src/server
python -m flask --app app run --debug --port 5000
```

**前端开发服务器：**

```bash
cd src/web
npm run dev -- --host 127.0.0.1
```

**每日定时同步调度器（可选）：**

```bash
cd src/server
python scripts/run_scheduler.py
```

打开 <http://127.0.0.1:5173> 登录。若后端使用不同端口，启动前端时设置 `VITE_API_PROXY_TARGET=http://127.0.0.1:<端口>`。

## 配置账号与模型

1. 登录后进入顶部导航的“配置”页。
2. 在账号设置中填写洛谷 UID 和 AtCoder 用户名并保存。更换账号会清空该来源已同步的活动数据，需要重新同步。
3. 首次配置账号后可手动触发同步：
   - 本地开发：`cd src/server && python scripts/sync_activity.py`
   - Docker：`cd src/server && docker compose exec server python scripts/sync_activity.py`
   - 首次同步会建立洛谷基线，基线题目不计入历史新增。
4. 在“DeepSeek API”卡片填写自己的 DeepSeek 官方 API Key（可在 <https://platform.deepseek.com/> 获取）并保存。
5. 顶部导航进入“AI 助手”开始对话。

模型说明：

- 当前固定使用 DeepSeek 官方 API `https://api.deepseek.com/chat/completions`，模型为 `deepseek-flash`，关闭 thinking，非流式。
- API Key 保存在本机 SQLite 数据库中；接口只返回是否已配置，不会回显 Key。无需把 Key 写入 `.env`，也不要提交到仓库。
- 未配置 Key 时，AI 助手页会禁用发送并提示前往配置页。

## 测试

后端单元测试（需先激活本地 `.venv`）：

```bash
cd src/server
python -m pytest
cd ../..
```

根目录验收、边界和假模型自动化测试：

```bash
# 在仓库根目录、已激活的 .venv 中
python -m pip install -r tests/requirements.txt

cd src/web
npm ci
cd ../..

# 全部测试（浏览器用例需要 Firefox 和 geckodriver）
GECKODRIVER=/path/to/geckodriver python -m pytest

# 不启动浏览器的 API/边界/假模型测试
python -m pytest -m "not browser"
```

根目录测试使用临时 SQLite、独立端口、本地假 DeepSeek 和假 AtCoder 页面，不会读取真实数据库或调用真实 API Key。完整说明见 [tests/README.md](tests/README.md)。

## 说明与已知限制

- 时间统一按 `Asia/Shanghai` 处理；活动时间戳在数据库中按 UTC 存储。
- 洛谷公开页面没有逐题通过时间，因此早期历史无法回填，只能在首次基线之后按同步差分累计。
- 对话历史只保存在当前浏览器标签页的 `sessionStorage` 中，关闭标签页后清空。
- 未来 AtCoder 比赛由 AI 工具实时抓取官方 `Upcoming Contests` 页面，需要网络访问 AtCoder；结果不落库。
- 当前 AI 模型固定为 `deepseek-flash`，暂未提供模型切换界面。

更完整的产品规格见 [docs/spec.md](docs/spec.md)。
