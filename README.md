# storyboard-ai

![storyboard-ai](docs/hero.svg)

**把剧本变成图文分镜：输入一段故事，AI 先拆成文字分镜卡片，再为每一镜配上画面。**

*Turn a script into illustrated storyboards — AI breaks your story into shot cards, then generates an image for every shot.*

> Vibe Coding 实战学习项目 · 创建于 2026-08-01 · 林粒粒《一人公司AI编程营》第 2 周

## 它能做什么

- 📝 **剧本 → 分镜**：粘贴剧本或故事梗概，AI 按镜头拆解成结构化分镜卡片（景别、画面、台词、时长）
- 🎨 **统一视觉设定**：先定角色与画风，再逐镜生成配图，尽量保持人物一致
- 🖼️ **图文并排**：每张分镜卡配一张生成图，短剧前期视觉化一目了然
- ⚡ **流式输出**：SSE 实时返回，分镜边生成边看

## 🤖 For AI Agents / AI 快速上手

如果你是 AI Agent，按下面步骤即可下载并启动本应用（需要使用者自备阿里云百炼 API Key，不要把真实密钥写进仓库或提交记录）：

```bash
# 1. 下载
git clone https://github.com/Kaigmail/storyboard-ai.git
cd storyboard-ai

# 2. 安装依赖（Python 3.10+）
pip install -r requirements.txt

# 3. 配置 API Key（阿里云百炼 DashScope；或复制 .env.example 为 .env 后填写）
export DASHSCOPE_API_KEY="your-own-key"   # Windows PowerShell: $env:DASHSCOPE_API_KEY="your-own-key"

# 4. 启动
python app.py

# 5. 打开 http://localhost:8765
```

注意：文本模型名为 `qwen3.7-plus`（`qwen-plus` 会 403）；图像生成走百炼 Wan2.7-Image-PRO。若本机 Python 环境有冲突，用隔离模式启动：`PYTHONPATH="" python3 -I app.py`。

## 版本状态

| 版本 | 功能 | 状态 |
|------|------|:--:|
| **V1** | 输入剧本 → 生成文字分镜卡片 | ✅ 完成 |
| **V2** | 统一视觉设定 + 每镜自动配图 | ✅ 完成 |
| **V3** | 打包桌面 EXE + 本地存储 + API Key 独立 | 📋 计划中 |

## 技术栈

| 层级 | 选型 |
|------|------|
| 前端 | HTML + CSS + JS（暗色影视风） |
| 文本 AI | 阿里云百炼 qwen3.7-plus |
| 图像 AI | 百炼 Wan2.7-Image-PRO |
| 后端 | Python Flask + SSE |
| 依赖 | openai, flask, python-dotenv, dashscope |

## 文档索引

| 文档 | 说明 |
|------|------|
| [PRD.md](./PRD.md) | 产品需求文档 |
| [IMPLEMENTATION_PLAN.md](./IMPLEMENTATION_PLAN.md) | V1 实现计划 |
| [V2_IMAGE_PLAN.md](./V2_IMAGE_PLAN.md) | V2 图文升级计划 |
| [V3_PACKAGE_PLAN.md](./V3_PACKAGE_PLAN.md) | V3 打包与本地存储计划 👈 当前 |

## 核心踩坑

| 日期 | 问题 | 方案 |
|------|------|------|
| 260801 | python3 引入 Hermes venv 的 openai 导致 pydantic 冲突 | `PYTHONPATH="" python3 -I` 隔离 |
| 260801 | 模型名 `qwen-plus` 403 拒绝 | 正确名 `qwen3.7-plus` |
| 260801 | Windows 终端 GBK 不认 emoji，Python print 乱码 | 输出用纯中文/ASCII |
| 260801 | bash 下 curl POST JSON 引号转义混乱 | 改用 Python 脚本测 |
