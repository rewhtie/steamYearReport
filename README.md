# Steam 年度游戏报告

粘贴公开的 Steam 年度回顾链接，在当前页面生成中文报告。可以查看时长排行、新旧游戏占比、月度游玩节奏、偏好标签和成就，也可以下载不含操作按钮的 PNG 长图。

支持 `s.team` 年度回顾短链和 Steam 商店回顾页。不需要 Steam API Key 或数据库。服务器必须能访问 Steam 商店和图片 CDN；需要登录的回顾无法读取。

## 本地运行

建议使用 Python 3.13 或 3.14。在仓库根目录执行：

```bash
python -m venv .venv
```

Windows PowerShell 使用 `.\.venv\Scripts\Activate.ps1` 激活环境，Linux 或 macOS 使用 `source .venv/bin/activate`。如果系统只有 `python3`，创建环境时用它代替 `python`。

```bash
python -m pip install -r requirements.txt
python -m uvicorn server:app --host 127.0.0.1 --port 8766
```

打开 [本地首页](http://127.0.0.1:8766/steam/)，粘贴链接并点击「生成报告」。前端使用原生 HTML、CSS 和 JavaScript，不需要 Node.js。仅部署静态文件无法生成报告。

## Linux 服务器部署

以下示例假定项目位于 `/opt/steam-replay`，已按照上面的步骤创建 `.venv` 并安装依赖。创建专用非登录账户 `steam-replay`，确保它能读取项目和虚拟环境，并能写入项目下的 `cache/` 目录。

将以下内容保存为 `/etc/systemd/system/steam-replay.service`：

```ini
[Unit]
Description=Steam Replay
After=network.target

[Service]
User=steam-replay
WorkingDirectory=/opt/steam-replay
ExecStart=/opt/steam-replay/.venv/bin/python -B -m uvicorn server:app --host 127.0.0.1 --port 8766 --no-access-log
Restart=on-failure
NoNewPrivileges=yes

[Install]
WantedBy=multi-user.target
```

执行 `sudo systemctl daemon-reload` 和 `sudo systemctl enable --now steam-replay`。在 Nginx 站点的 `server` 块中添加：

```nginx
location = /steam { return 301 /steam/$is_args$args; }
location ^~ /steam/ {
    proxy_pass http://127.0.0.1:8766;
    proxy_read_timeout 100s;
    add_header Referrer-Policy no-referrer always;
}
```

执行 `sudo nginx -t && sudo systemctl reload nginx`，然后访问站点的 `/steam/`。生产环境建议启用 HTTPS 并对 `/steam/api/report` 限流。使用单个 Uvicorn 进程时，最多同时生成 3 份报告，另有 6 个排队名额。队列满或排队超过 20 秒返回 503。同一玩家同一年度的重复请求共享任务，缓存命中不排队。

## 数据和缓存

- `server.py` 读取公开回顾，汇总每月游戏秒数，下载排行榜封面并转换成 WebP。
- `site/report.json` 保存中文文案和标签字典。`site/report.js` 渲染报告并在浏览器中导出图片。
- `cache/` 保存生成的报告和封面。完整报告缓存一小时，浏览器最多保留 12 条，按服务器剩余有效期复用。服务启动时及每小时清理过期报告和临时文件、30 天未复用的封面。请勿公开缓存目录或将其提交到 Git。
- Steam 页面结构变化可能导致解析失败。本项目并非 Steam 官方服务。
