# 部署与数据库迁移

## 环境边界

生产环境至少需要：

- PostgreSQL 14+，应用账号可访问目标数据库并具备迁移所需 DDL 权限。
- Redis，用于 Celery Broker、结果后端和多实例限流。
- 一个 API 进程、一个或多个 Celery Worker，以及独立托管的前端静态文件。
- 显式配置 `APP_ENV=production`、`CORS_ORIGINS`、`JWT_SECRET`、`CELERY_BROKER_URL`、`CELERY_RESULT_BACKEND`、`RATE_LIMIT_MODE=redis` 和 `RATE_LIMIT_REDIS_URL`。

密钥通过部署平台的 Secret 管理注入。`.env`、数据库备份、日志和抓取输出均不得提交到 Git。

## 迁移模型

数据库迁移位于 `crawler/migrations.py`，采用只向前的整数版本。`schema_migrations` 记录已执行版本，PostgreSQL advisory lock 保证多个实例同时启动时只有一个实例执行迁移。

执行命令：

```powershell
crawler\venv\Scripts\python crawler\migrate.py
```

API 启动时也会执行相同的幂等迁移，但生产发布应在启动新版本 API 和 Worker 前单独运行迁移命令，确保失败时不会进入部分上线状态。

迁移 5 会创建 `pg_trgm` 扩展。如果托管数据库不允许应用账号创建扩展，需要由数据库管理员预先执行：

```sql
CREATE EXTENSION IF NOT EXISTS pg_trgm;
```

## 推荐发布顺序

1. 备份数据库并验证备份可读取。
2. 构建前端和应用镜像或发布包。
3. 暂停会写入受影响表的后台任务。
4. 使用新版本代码运行 `crawler/migrate.py`。
5. 启动 API，并检查 `/health/live` 与 `/health/ready`。
6. 启动 Celery Worker，再恢复抓取任务。
7. 发布前端静态文件并执行主路由 smoke test。

PostgreSQL 备份示例：

```powershell
pg_dump --format=custom --file=tiktok_hot_before_release.dump tiktok_hot
pg_restore --list tiktok_hot_before_release.dump
```

备份文件必须存放在受控位置，不得放入仓库目录。

## 回滚原则

当前迁移没有自动 down migration。发布前应保持应用变更与数据库变更向后兼容：先增加列或表，完成数据回填与代码切换后，再在后续独立版本删除旧结构。

应用回滚时先停止 Worker，再回滚 API 和前端。如果新迁移包含不可逆的数据变更，应使用发布前备份恢复到独立数据库并完成数据核验，不应直接手工删除生产表或迁移记录。

## 生产检查

- `APP_ENV=production` 时必须配置显式 CORS 来源、Redis 限流和 Celery。
- `JWT_SECRET` 使用至少 32 字节的随机值，并定期轮换。
- `TIKTOK_DATA_SOURCE=official` 时必须配置获授权的访问令牌。
- 浏览器采集仅在授权且网络出口可控时启用，并保留并发、预算、冷却和熔断配置。
- `CRAWL_EGRESS_IP` 应填写实际出口标识，以便按 IP 统计并发和封禁情况。
- 数据库、Redis、API、Worker 和前端日志接入集中监控。
