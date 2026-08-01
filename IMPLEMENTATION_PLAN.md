# storyboard-ai 实现计划

> **产出日期**：2026-08-01
> **PRD 参考**：[PRD.md](../PRD.md)
> **项目路径**：`D:\VibeCoding\storyboard-ai_260801\`

---

## 一、架构总览

```
用户浏览器                    Flask 后端                   阿里云百炼
┌──────────┐   HTTP POST   ┌──────────────┐   API Call   ┌──────────┐
│  HTML    │ ────────────→ │ app.py       │ ───────────→ │ LLM API  │
│  + CSS   │ ←──────────── │ /generate    │ ←─────────── │ (qwen)   │
│  + JS    │   JSON 响应    │ prompt.py    │   JSON 结果   └──────────┘
└──────────┘               └──────────────┘
```

### 技术选型

| 层级 | 方案 | 理由 |
|------|------|------|
| 前端 | 单文件 HTML + CSS + JS | Kai 熟悉，之前估值看板同款方案 |
| 后端 | Python Flask | 轻量，之前项目用过，够用 |
| LLM SDK | `openai` Python SDK（兼容模式） | 阿里云百炼支持 OpenAI 兼容接口 |
| LLM 模型 | `qwen-plus` | 性价比高，中文能力强 |
| Python | python3 (3.13) | 统一环境 |

### 项目文件结构

```
D:\VibeCoding\storyboard-ai_260801\
├── README.md              ← 项目概述
├── PRD.md                 ← 产品需求文档
├── app.py                 ← Flask 主程序（路由 + 启动）
├── prompt.py              ← LLM 调用 + System Prompt
├── templates/
│   └── index.html         ← 前端单文件（暗色主题 + 卡片网格）
├── static/
│   └── style.css          ← 样式（可选，先在 HTML 内嵌）
├── requirements.txt       ← 依赖清单
└── .env.example           ← 环境变量模板（API Key）
```

---

## 二、分阶段任务

### 阶段 0：环境准备

| # | 任务 | 说明 |
|---|------|------|
| 0.1 | 创建虚拟环境 | `python3 -m venv venv`，用 python3 (3.13) |
| 0.2 | 安装依赖 | `flask`, `openai`, `python-dotenv` |
| 0.3 | 创建 `requirements.txt` | 锁定版本 |
| 0.4 | 创建 `.env.example` | 提示用户填 API Key |
| 0.5 | 创建 `.gitignore` | 排除 venv/、.env、__pycache__/ |

### 阶段 1：LLM 调用模块（最核心）

**目标**：独立于 Flask，能单独运行测试，输入故事文本，输出结构化分镜 JSON。

| # | 任务 | 文件 | 说明 |
|---|------|------|------|
| 1.1 | 写 System Prompt | `prompt.py` | 见下方"Prompt 设计" |
| 1.2 | 实现 `generate_storyboard()` | `prompt.py` | 调用阿里云百炼，参数：主题、剧本、分镜数 |
| 1.3 | 实现 JSON 解析 + 容错 | `prompt.py` | LLM 可能返回格式不完美，需要 fallback |
| 1.4 | 独立测试脚本 | 终端运行 | 不依赖 Flask，直接 `python3 prompt.py` 跑通 |

**Prompt 设计要点**（写入 `prompt.py` 的 system prompt）：
- 角色：你是一个专业影视分镜师
- 输入：主题 + 剧本内容 + 镜头数
- 输出要求：严格 JSON 数组，每个元素包含 6 个字段
- 示例输出格式（few-shot）让 LLM 理解结构
- 镜头类型：用中文影视术语（远景/全景/中景/近景/特写 + 推/拉/摇/移/跟/升/降）

### 阶段 2：Flask 后端

**目标**：提供 Web 服务，接收前端请求，调用 LLM，返回结果。

| # | 任务 | 文件 | 说明 |
|---|------|------|------|
| 2.1 | 创建 Flask app 骨架 | `app.py` | 加载 .env，初始化 Flask |
| 2.2 | 实现 `GET /` 路由 | `app.py` | 返回前端 HTML 页面 |
| 2.3 | 实现 `POST /api/generate` 路由 | `app.py` | 接收 JSON body，调用 prompt.py，返回分镜结果 |
| 2.4 | 错误处理 | `app.py` | API Key 未设置、LLM 超时、返回值异常等 |
| 2.5 | 启动脚本测试 | 终端 | `python3 app.py` 启动，浏览器访问 localhost:8765 |

### 阶段 3：前端页面

**目标**：暗色影视风 + 输入表单 + 卡片网格展示。

| # | 任务 | 文件 | 说明 |
|---|------|------|------|
| 3.1 | HTML 结构 | `templates/index.html` | Header + 输入区 + 结果区 |
| 3.2 | 暗色主题 CSS | 内嵌 | 深灰背景、琥珀色强调、卡片边框 |
| 3.3 | 输入表单 | 同上 | 主题（单行）+ 剧本（多行）+ 分镜数（下拉） |
| 3.4 | 生成按钮 + Loading 状态 | 同上 | 点击后显示加载动画，防止重复提交 |
| 3.5 | 卡片网格渲染 JS | 同上 | 接收 JSON，动态生成卡片 DOM |
| 3.6 | 单卡片样式 | 同上 | 镜头编号、画面描述、动作、台词、镜型、提示词 |
| 3.7 | 复制提示词按钮 | 同上 | 每条分镜的提示词旁边一个复制按钮 |
| 3.8 | 空状态 / 错误状态 | 同上 | 还没生成时的提示文案、出错时的友好提示 |

### 阶段 4：联调与验证

| # | 任务 | 说明 |
|---|------|------|
| 4.1 | 端到端测试 | 打开页面 → 输入测试故事 → 生成 → 检查卡片展示 |
| 4.2 | 边界测试 | 空输入 / 超短输入 / 超长输入 / 特殊字符 |
| 4.3 | 响应时间检查 | LLM 调用可能需要 5-15 秒，确认 Loading 状态够友好 |
| 4.4 | 更新 README | 补充启动方式和踩坑记录 |

---

## 三、关键技术决策

### 3.1 阿里云百炼 API 调用方式

使用 **OpenAI Python SDK 兼容模式**（而非 DashScope SDK），因为：
- API 形状和 OpenAI 一致，Kai 以后学其他 LLM 也能复用
- 代码更简洁

```python
# prompt.py 核心调用示例
from openai import OpenAI
import os

client = OpenAI(
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
)

response = client.chat.completions.create(
    model="qwen-plus",
    messages=[
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ],
    temperature=0.7,
)
```

### 3.2 分镜数量的处理

下拉选项映射到实际请求镜头数：
- "速览" → 提示 LLM 生成 3-5 镜
- "标准" → 6-10 镜
- "完整" → 10-20 镜

让 LLM 自己判断具体数量（根据故事复杂度），不做硬限制。

### 3.3 JSON 容错策略

LLM 可能返回：
- 纯 JSON ✅ → 直接 parse
- Markdown 代码块包裹的 JSON → 正则提取 ```json ... ```
- 非 JSON 自由文本 → 重试一次，或返回错误

```python
def parse_storyboard_response(text):
    # 尝试 1：直接 parse
    # 尝试 2：提取 ```json ... ``` 
    # 尝试 3：提取 [...] 数组
    # 都不行 → 抛异常
```

### 3.4 前端部署

- 开发阶段：`python3 app.py` → `http://localhost:8765`
- 之前估值看板也用同一个端口号，注意避免冲突

---

## 四、风险与应对

| 风险 | 可能性 | 应对 |
|------|:---:|------|
| 阿里云百炼 API Key 没开/没钱 | 中 | 先用 web_extract 确认控制台状态 |
| LLM 返回格式不稳定 | 高 | JSON 容错 + 重试机制 |
| 中文特殊字符/emoji 乱码 | 中 | Flask 设置 UTF-8，HTML meta charset |
| 暗色主题在 Windows 上显示异常 | 低 | 用 Web 安全色值 |
| python 和 python3 环境混淆 | 中 | 全程用 python3 (3.13)，venv 隔离 |

---

## 五、验证标准

完成后以下检查全部通过：

- [ ] `python3 prompt.py` 能独立跑通，输出有效 JSON
- [ ] `python3 app.py` 启动无报错，浏览器能打开页面
- [ ] 输入一个测试故事，点击生成，5-20 秒内看到分镜卡片
- [ ] 卡片显示 6 个字段，格式正确，内容合理
- [ ] 复制按钮能正常复制提示词
- [ ] 空输入点生成有友好提示
- [ ] 暗色背景 + 琥珀色强调 + 卡片网格展示
