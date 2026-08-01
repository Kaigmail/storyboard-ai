# V2 开发计划 v2.0：文字分镜 → 图文分镜（优化版）

> **日期**：2026-08-01（修订）
> **目标**：接入 Wan2.7-Image-PRO，组图连续生成 + 参考图前置 + 独立重生成

---

## 一、技术调研结论（更新）

### Wan2.7-Image-PRO 关键能力

| 能力 | 说明 | 本项目用法 |
|------|------|-----------|
| **组图连续生成** | 单次任务最多 12 张连续画面，角色/场景/风格保持一致 | ✅ 所有分镜作为一组提交 |
| **多参考图** | 最多 9 张参考图控制风格/主体/背景 | ✅ 角色参考图 + 场景参考图 |
| **色彩控制** | 色板提取、指定色值 | ✅ 统一视觉设定指定色调 |
| **最大输出** | 单次 4 张，组图模式连续 12 张 | ✅ 覆盖速览到完整三档 |
| **分辨率** | 1K / 2K / 4K | ✅ 用 1K（最经济） |

### API 调用方式

```
文本生图（单张或组图）:
POST https://dashscope.aliyuncs.com/api/v1/services/aigc/text2image/image-synthesis
  Header: X-DashScope-Async: enable
  Body: { model, input: { messages }, parameters: { size, n, watermark } }
  ↓ 返回 task_id
轮询 GET /api/v1/tasks/{task_id}
  ↓ SUCCEEDED → results[].url

图生图（带参考图）:
POST 同上接口，messages 中混合 text + image 字段
```

---

## 二、优化后的生成流程

```
用户点击"生成"
    │
    ├── [阶段1] 文字分镜生成            ← V1 已有，不变
    │    └── SSE: progress → result
    │
    ├── [阶段2] 统一视觉设定生成         ← V2 新增
    │    ├── 调用文本 LLM (qwen3.7-plus)
    │    ├── 输入: 剧本 + 风格 + 分镜内容
    │    ├── 输出: 角色描述 / 场景描述 / 画风 / 色调 / 负面约束
    │    └── SSE: visual_setting
    │
    ├── [阶段3] 参考图生成              ← V2 新增 ⭐
    │    ├── 角色参考图 ×2: 正面照 + 全身照（根据视觉设定）
    │    ├── 场景参考图 ×1: 核心场景环境（根据视觉设定）
    │    ├── 并行提交 → 轮询 → 逐个完成
    │    └── SSE: ref_image_ready / ref_image_failed
    │
    └── [阶段4] 分镜组图生成            ← V2 新增 ⭐
         ├── 组装组图 Prompt:
         │    统一视觉设定 + 角色参考图 + 场景参考图 + 逐镜描述
         ├── 单次提交组图任务（所有分镜作为连续画面）
         ├── 轮询直到完成
         └── SSE: image_ready / image_failed（逐镜）
```

---

## 三、阶段3 详细设计：参考图生成

### 角色参考图

生成 2 张角色参考图，用于后续组图生成时锁定人物外观：

| 参考图 | Prompt 要点 | 用途 |
|--------|------------|------|
| **角色正面照** | 主角正面、面部清晰、中性表情、纯色背景、全身或半身 | 锁定面部特征 |
| **角色全身照** | 主角全身、标准站立姿势、展示服装、纯色背景 | 锁定体型和服装 |

```python
# 伪代码
char_front_prompt = f"""
Character reference sheet, front view portrait.
{visual_setting.characters}
Plain light gray background, studio lighting, neutral expression.
photorealistic, high detail, full body shot.
"""

char_full_prompt = f"""
Character reference sheet, full body standing pose.
{visual_setting.characters}
Showing full outfit: {visual_setting.clothing if exists else ''}
Plain light gray background, studio lighting, neutral pose.
photorealistic, high detail.
"""
```

### 场景参考图

生成 1 张核心场景参考图：

```python
scene_prompt = f"""
Environment reference image, establishing shot.
{visual_setting.core_scenes}
{visual_setting.art_style}
{visual_setting.color_palette}
{visual_setting.lighting}
Empty scene, no characters.
{visual_setting.negative_prompt}
"""
```

### 并行提交 + 状态跟踪

3 张参考图并行提交，每张独立追踪：

```python
ref_tasks = {
    "char_front":  {"status": "submitted", "task_id": None, "image_url": None},
    "char_full":   {"status": "submitted", "task_id": None, "image_url": None},
    "scene_main":  {"status": "submitted", "task_id": None, "image_url": None},
}

# 并行提交
for ref_name in ref_tasks:
    task_id = submit_text2image(ref_prompts[ref_name])
    ref_tasks[ref_name]["task_id"] = task_id

# 轮询
while any(r["status"] == "submitted" for r in ref_tasks.values()):
    for ref_name, ref in ref_tasks.items():
        if ref["status"] != "submitted": continue
        status, url = poll_task(ref["task_id"])
        if status == "SUCCEEDED":
            ref["status"] = "done"
            ref["image_url"] = url
            yield sse("ref_image_ready", {ref_name: ..., "image_url": url})
        elif status == "FAILED":
            ref["status"] = "failed"
            yield sse("ref_image_failed", {ref_name: ..., "error": ...})
    time.sleep(2)
```

---

## 四、阶段4 详细设计：分镜组图生成

### 组图 Prompt 组装

Wan2.7 组图模式要求在一个文本 Prompt 中描述所有连续画面：

```
电影感分镜组图，角色和场景保持完全一致。共6镜。

[角色设定]
{visual_setting.characters}
(参考角色正面图 + 角色全身图)

[场景设定]
{visual_setting.core_scenes}
{visual_setting.art_style}
{visual_setting.color_palette}
{visual_setting.lighting}
{visual_setting.negative_prompt}
(参考场景图)

[分镜序列]
第1镜[{shot_type}]: {visual_description}
第2镜[{shot_type}]: {visual_description}
第3镜[{shot_type}]: {visual_description}
...
```

### API 调用

```python
# 使用 DashScope SDK
from dashscope.aigc.image_generation import ImageGeneration

# 组图模式：一个 messages 内容包含文本描述 + 参考图
messages = [{
    "role": "user",
    "content": [
        {"text": group_prompt},
        {"image": char_front_url},   # 参考图1
        {"image": char_full_url},    # 参考图2
        {"image": scene_url},        # 参考图3
    ]
}]

result = ImageGeneration.call(
    model="wan2.7-image-pro",
    messages=messages,
    parameters={
        "size": "1K",
        "n": len(shots),        # 生成 N 张
        "watermark": False,
    }
)
```

### 返回结果处理

组图模式返回 N 个 image URL（按提交顺序排序）：

```python
if result.output.task_status == "SUCCEEDED":
    for i, img_result in enumerate(result.output.results):
        shot_id = shots[i]["shot_id"]  # 第 i 张对应第 i 镜
        yield sse("image_ready", {
            "shot_id": shot_id,
            "image_url": img_result["url"],
        })
```

---

## 五、独立重生成设计

### 重生成触发方式

每种资源旁边都有一个"重新生成"按钮：

| 资源 | 按钮位置 | 行为 |
|------|---------|------|
| 角色参考图（正面） | 图片右下角 | 单独重新提交角色正面图任务 |
| 角色参考图（全身） | 图片右下角 | 单独重新提交角色全身图任务 |
| 场景参考图 | 图片右下角 | 单独重新提交场景图任务 |
| 分镜组图（全部） | 结果区顶部 | 重新提交整个组图任务，替换所有分镜图 |
| 分镜图（单张） | 图片右下角 | 单独提交该镜的图片任务（不带组图模式，可能牺牲一致性） |

### 重生成状态显示

每种资源独立显示状态徽章：

```
┌─ 角色参考图 ──────────────────────┐
│ ┌──────────┐  ┌──────────┐        │
│ │          │  │  ⏳ 生成中  │       │
│ │  [图片]  │  │          │        │
│ │          │  │  [占位]   │        │
│ └──────────┘  └──────────┘        │
│   [已生成]       [重新生成中...]    │
└──────────────────────────────────┘
```

状态类型：
- `idle`：待生成（灰色占位）
- `submitting`：提交中（闪烁动画）
- `generating`：生成中（进度条 + "预计还需 XX 秒"）
- `done`：已完成（显示图片）
- `failed`：失败（红色边框 + 错误信息 + 重试按钮）

### SSE 事件汇总（V2 完整版）

| 事件 | 阶段 | data 字段 |
|------|:--:|------|
| `progress` | 1-4 | `{stage, text, percent}` |
| `result` | 1 | `{shots, model, usage}` |
| `visual_setting` | 2 | `{characters, core_scenes, art_style, ...}` |
| `ref_image_submitted` | 3 | `{ref_name, task_id}` |
| `ref_image_ready` | 3 | `{ref_name, image_url}` |
| `ref_image_failed` | 3 | `{ref_name, error}` |
| `group_image_submitted` | 4 | `{task_id, shot_count}` |
| `image_ready` | 4 | `{shot_id, image_url}` |
| `image_failed` | 4 | `{shot_id, error}` |

### 重生成 API 端点（新增）

```
POST /api/regenerate-ref
  body: { ref_name: "char_front" | "char_full" | "scene_main" }
  → SSE stream

POST /api/regenerate-group
  body: { topic, script, shot_tier, style, custom_style, visual_setting, ref_urls }
  → SSE stream

POST /api/regenerate-shot
  body: { shot_id, shot_data, visual_setting, ref_urls }
  → SSE stream
```

---

## 六、前端 UI 改动

### 新增区域：参考图面板

放在分镜卡片网格上方：

```
┌─ 统一视觉设定 ──────────────────────────────┐
│ 角色: 李明，30岁男性，黑色短发，深灰风衣...    │
│ 场景: 复古咖啡馆，暖黄灯光，黄铜门把手...      │
│ 画风: 电影写实，胶片质感                       │
│ 色调: 暖琥珀 + 冷蓝                            │
│ 负面约束: 不要动漫/不要HDR...                  │
└──────────────────────────────────────────────┘

┌─ 参考图 ────────────────────────────────────┐
│ ┌──────────┐ ┌──────────┐ ┌──────────┐     │
│ │ 角色正面  │ │ 角色全身  │ │ 核心场景  │     │
│ │ [图片]   │ │ [图片]   │ │ [图片]   │     │
│ │          │ │          │ │          │     │
│ │ [重新生成]│ │ [重新生成]│ │ [重新生成]│     │
│ └──────────┘ └──────────┘ └──────────┘     │
└──────────────────────────────────────────────┘
```

### 修改区域：分镜卡片

每张卡片新增图片区：

```
┌─ SHOT 1 ───────────── [中景固定] ──┐
│ ┌────────────────────────────────┐ │
│ │         [分镜图片]              │ │
│ │                                │ │
│ └────────────────────────────────┘ │
│ 画面描述: ...                      │
│ 人物动作: ...                      │
│ [重新生成本镜]                     │
└────────────────────────────────────┘
```

---

## 七、文件改动清单

| # | 文件 | 改动 | 复杂度 |
|---|------|------|:--:|
| 1 | `image_gen.py` | **新建**：统一视觉设定 + 参考图生成 + 组图生成 + 轮询 | ⭐⭐⭐⭐ |
| 2 | `prompt.py` | 新增视觉设定 System Prompt；`call_llm_raw()` 接受自定义 system prompt | ⭐⭐ |
| 3 | `app.py` | SSE 流扩展阶段2-4；新增 3 个重生成端点 | ⭐⭐⭐ |
| 4 | `templates/index.html` | 视觉设定卡 + 参考图面板 + 图片区 + 重生成按钮 + 状态徽章 | ⭐⭐⭐ |
| 5 | `requirements.txt` | 新增 `dashscope>=1.25.15` | ⭐ |

---

## 八、风险与应对（更新）

| 风险 | 应对 |
|------|------|
| 组图模式对 prompt 长度有限制 | 精简单镜描述，关键信息用短语 |
| 参考图 + 组图两轮生成，总耗时长 | 并行提交参考图；组图等待期间用心跳维持 SSE |
| 组图模式分镜数固定，不好单独重生成 | 单镜重生成降级为独立文生图（不带参考图一致性） |
| 百炼临时 URL 有过期风险 | 前端展示时标注"图片链接有效期约24小时" |
| 费用：3张参考图 + N张分镜图 | 速览模式先测：3+4=7张，成本可控 |

---

## 九、实现顺序

| # | 任务 | 预估时间 |
|---|------|:--:|
| 1 | 安装 dashscope SDK，写连通性测试 | 10min |
| 2 | `image_gen.py`：单张文生图函数 + 轮询 | 20min |
| 3 | `prompt.py`：视觉设定 System Prompt + 调用 | 15min |
| 4 | `image_gen.py`：参考图生成（角色×2 + 场景×1） | 15min |
| 5 | `image_gen.py`：组图生成（带参考图） | 15min |
| 6 | `app.py`：SSE 扩展阶段2-4 + 重生成端点 | 30min |
| 7 | `templates/index.html`：UI 全部改动 | 40min |
| 8 | 端到端测试：速览模式（4镜）完整跑通 | 20min |

---

## 十、待确认

| # | 问题 | 状态 |
|---|------|:--:|
| 1 | Wan2.7 模型已开通 | ✅ 已确认 |
| 2 | 分辨率选 1K | ✅ 已确认 |
| 3 | 图片用临时 URL，不下载本地 | ✅ 已确认 |
| 4 | 计划过一遍确认再开发 | ⏳ 待确认 |
