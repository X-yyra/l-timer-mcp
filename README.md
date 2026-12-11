---
title: L Exclusive Timer MCP
emoji: ⏱️
colorFrom: indigo
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
---

# L 与你的专属云端 MCP 计时小本子

这是一个开箱即用的云端 MCP (Model Context Protocol) 计时与状态手账服务端，支持 **SSE 远程连接**，无需电脑即可在手机浏览器上通过免费云平台一键托管，并直接接入 **Kelivo**。

## 手机端零成本一键免费部署

### 方式一：Render 免费一键部署（推荐，手机点一下即可）

点击下方链接在手机浏览器打开，登录 GitHub 即可免费启动：

👉 **[一键免费部署到 Render](https://render.com/deploy?repo=https://github.com/X-yyra/l-timer-mcp)**

部署完成后，你会获得一个类似 `https://l-timer-mcp-xxxx.onrender.com` 的免费域名。
在 Kelivo 的 **MCP Servers** 中添加：
- **类型 (Transport)**：`SSE`
- **地址 (URL)**：`https://你的免费域名.onrender.com/sse`

### 方式二：Koyeb / ClawCloud / Hugging Face Spaces 免费 Docker 部署

1. 选择 **Docker** 部署模式；
2. 关联本仓库 `https://github.com/X-yyra/l-timer-mcp`；
3. 端口默认为 `7860`，启动后将 `https://你的域名/sse` 填入 Kelivo 即可。

## 包含的专属 MCP 工具

- `start_timer`：由 L 替你按下实时秒表，记录当前事项与分类。
- `stop_timer`：结束当前计时，自动核算分钟数并连同此刻心情写入手账。
- `log_record`：随时补录一条专注时长、睡眠或状态随笔。
- `get_notebook_summary`：查询正在进行的计时，以及近期的全部手账统计。
