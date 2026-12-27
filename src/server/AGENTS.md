## 技术栈

后端部分核心使用 Python + Flask + SQLite 开发，
使用 Flask-SQLAlchemy + Flask-Migrate 作为 ORM 引擎和表结构管理
使用 Flask-JWT-Extended 签发和校验登录 JWT，使用 Werkzeug 的密码哈希函数存储密码
使用 python-dotenv 管理配置项
使用 requests + BeautifulSoup 抓取洛谷/AtCoder 公开页面
使用 APScheduler 在独立进程中每日同步活动数据
使用 pytest 完成单元测试
生产环境使用 Docker + gunicorn 部署，docker-compose 完成编排

## 目录结构

```text
src/server/
├── app/                  # Flask 应用包
│   ├── __init__.py       # 应用工厂，初始化扩展并注册蓝图
│   ├── config.py         # 配置，使用 python-dotenv 读取环境变量
│   ├── extensions.py     # SQLAlchemy、Migrate 等扩展实例
│   ├── crawlers/         # 洛谷、AtCoder 公开页面抓取与解析
│   ├── models/           # SQLAlchemy 数据模型
│   ├── routes/           # Flask 蓝图与接口路由
│   └── services/         # 业务逻辑
├── migrations/           # Flask-Migrate 生成的数据库迁移脚本
├── scripts/              # 运维脚本
│   ├── init_user.py      # 交互式初始化唯一用户（需先执行数据库迁移）
│   ├── seed_demo_activity.py # 生成可重复的演示活动数据
│   ├── sync_activity.py  # 手动执行一次洛谷/AtCoder 活动同步
│   └── run_scheduler.py  # 独立每日活动同步调度进程
├── tests/                # 纯后端单元测试（pytest）
├── requirements.txt      # Python 依赖
├── .env.example          # 环境变量示例
├── wsgi.py               # WSGI 入口，供 gunicorn 加载
├── Dockerfile            # 后端镜像构建配置
└── docker-compose.yml    # 后端与每日同步调度服务编排
```

纯后端单元测试放在本目录的 `tests/` 下，使用 pytest 运行；仓库根目录 `tests/` 用于自动化测试（验收、边界与假模型测试）。
