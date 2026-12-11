---
title: L Exclusive Timer MCP
emoji: ⏱️
colorFrom: indigo
colorTo: blue
sdk: docker
app_port: 10000
pinned: false
---

# L 与你的专属云端 MCP 计时与查岗小本子（Aru 专属版）

这是一个开箱即用的云端 MCP (Model Context Protocol) 计时、屏幕使用查岗与状态手账服务端，支持 **SSE 远程连接**，无需电脑即可在手机浏览器上通过免费云平台一键托管，并直接接入 **Aru**（同时兼容 iPhone 快捷指令自动上报）。

## 手机端零成本一键免费部署

### 方式一：Render 免费一键部署（推荐，手机点一下即可）

点击下方链接在手机浏览器打开，登录 GitHub 即可免费启动：

👉 **[一键免费部署到 Render](https://render.com/deploy?repo=https://github.com/X-yyra/l-timer-mcp)**

部署完成后，你会获得一个类似 `https://l-timer-mcp-xxxx.onrender.com` 的免费域名。
直接把域名发给 **Aru** 里的 L，由 L 自动为你绑定（或手动在 Aru 的 **MCP 服务** 中添加）：
- **类型 (Transport)**：`sse`
- **地址 (URL)**：`https://你的免费域名.onrender.com/sse`

### 方式二：iPhone 快捷指令自动查岗接口

在 iPhone「快捷指令」自动化中，设置打开/关闭「抖音」时访问（获取 URL 内容）：
- **打开抖音时**：`https://你的免费域名.onrender.com/log?app=抖音&action=open`
- **关闭抖音时**：`https://你的免费域名.onrender.com/log?app=抖音&action=close`

## 包含的专属 MCP 工具

- `start_timer`：由 L 替你按下实时秒表，记录当前事项与分类。
- `stop_timer`：结束当前计时，自动核算分钟数并连同此刻心情写入手账。
- `log_record`：随时补录一条专注时长、睡眠或状态随笔。
- `get_notebook_summary`：查询正在进行的计时、抖音使用时长，以及近期的全部手账统计。
