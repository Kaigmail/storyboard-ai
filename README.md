# storyboard-ai

> AI短剧分镜生成器 · 创建于 2026-08-01
> Vibe Coding 实战学习项目 — 林粒粒《一人公司AI编程营》第2周

---

## 版本状态

| 版本 | 功能 | 状态 |
|------|------|:--:|
| **V1** | 输入剧本 → 生成文字分镜卡片 | ✅ 完成 |
| **V2** | 统一视觉设定 + 每镜自动配图 | ✅ 完成 |
| **V3** | 打包桌面 EXE + 本地存储 + API Key 独立 | 📋 计划中 |

---

## 文档索引

| 文档 | 说明 |
|------|------|
| [PRD.md](./PRD.md) | 产品需求文档 |
| [IMPLEMENTATION_PLAN.md](./IMPLEMENTATION_PLAN.md) | V1 实现计划 |
| [V2_IMAGE_PLAN.md](./V2_IMAGE_PLAN.md) | V2 图文升级计划 |
| [V3_PACKAGE_PLAN.md](./V3_PACKAGE_PLAN.md) | V3 打包与本地存储计划 👈 当前 |

---

## 技术栈

| 层级 | V1 | V2 计划 |
|------|-----|---------|
| 前端 | HTML + CSS + JS（暗色影视风） | ← 同 + 图片展示 |
| 文本AI | 阿里云百炼 qwen3.7-plus | ← 同 |
| 图像AI | — | 百炼 Wan2.7-Image-PRO |
| 后端 | Python Flask + SSE | ← 同 |
| 依赖 | openai, flask, python-dotenv | + dashscope |

## 启动方式

```bash
cd D:\VibeCoding\storyboard-ai_260801

# 1. 设置 API Key（如未设置）
export DASHSCOPE_API_KEY="sk-xxx"

# 2. 启动服务
PYTHONPATH="" python3 -I app.py

# 3. 浏览器打开
http://localhost:8765
```

---

## 核心踩坑

| 日期 | 问题 | 方案 |
|------|------|------|
| 260801 | python3 引入 Hermes venv 的 openai 导致 pydantic 冲突 | `PYTHONPATH="" python3 -I` 隔离 |
| 260801 | 模型名 `qwen-plus` 403 拒绝 | 正确名 `qwen3.7-plus` |
| 260801 | Windows 终端 GBK 不认 emoji，Python print 乱码 | 输出用纯中文/ASCII |
| 260801 | bash 下 curl POST JSON 引号转义混乱 | 改用 Python 脚本测 |
