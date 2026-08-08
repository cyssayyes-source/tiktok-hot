# TikTok Pulse

TikTok Pulse 是一个基于 FastAPI、PostgreSQL、Redis/Celery 和 React/Vite 的 TikTok 数据发现与选品 SaaS。当前范围包括账号与工作区、趋势视频、机会与市场分析、选品清单、抓取任务，以及任务治理和上游状态观测。

## 技术栈

- Python 3.11+、FastAPI、Celery
- PostgreSQL 14+，使用 `pg_trgm`
- Redis 6+
- React 19、TypeScript、Vite 8
- Playwright Chromium 或已授权的 TikTok Research API

## 本地启动

1. 准备 PostgreSQL 数据库 `tiktok_hot`。数据库账号需要建表、建索引和创建 `pg_trgm` 扩展的权限。
2. 从示例配置创建本地配置，并替换数据库密码与 JWT 密钥：

   ```powershell
   Copy-Item .env.example .env
   ```

3. 安装后端与采集器依赖：

   ```powershell
   py -m venv backend\venv
   backend\venv\Scripts\pip install -r backend\requirements.txt
   py -m venv crawler\venv
   crawler\venv\Scripts\pip install -r crawler\requirements.txt
   crawler\venv\Scripts\playwright install chromium
   npm --prefix frontend ci
   ```

4. 执行数据库迁移：

   ```powershell
   crawler\venv\Scripts\python crawler\migrate.py
   ```

5. 启动开发服务：

   ```powershell
   .\start-all.bat
   ```

前端默认位于 `http://localhost:5173`，API 位于 `http://127.0.0.1:8000`，接口文档位于 `http://127.0.0.1:8000/docs`。

## 抓取数据源

开发环境默认使用浏览器采集。生产环境默认禁止无授权的浏览器回退，建议配置：

```env
TIKTOK_DATA_SOURCE=official
TIKTOK_RESEARCH_ACCESS_TOKEN=
ALLOW_BROWSER_SCRAPING=false
```

浏览器采集需要单独的可用出口时，配置 `SCRAPE_BROWSER_PROXY`。不要提交真实 Token、代理凭据或 `.env` 文件。

## 验证

```powershell
backend\venv\Scripts\python -m unittest discover -s backend\tests -v
backend\venv\Scripts\python -m compileall -q backend crawler
npm --prefix frontend run lint
npm --prefix frontend run build
```

数据库升级、备份、生产发布与回滚约束见 [部署与迁移说明](docs/DEPLOYMENT.md)。
