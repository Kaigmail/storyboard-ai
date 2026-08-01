# -*- coding: utf-8 -*-
"""
AI短剧分镜生成器 - LLM 调用模块
输入: 故事主题 + 剧本内容 + 分镜数量档位 + 风格偏好
输出: 结构化分镜 JSON 数组
"""
import os
import json
import re
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

# ============================================================
# 风格指引（预设6种 + 自定义）
# ============================================================

STYLE_GUIDE = {
    "甜宠": {
        "shot_preference": "多用近景和特写，强调眼神和微表情，适当使用柔焦和浅景深",
        "lighting": "暖金色调为主，柔和逆光，高光柔和，粉色/橘色氛围光",
        "rhythm": "节奏舒缓甜蜜，镜头停留时间长，给情绪留白空间；每个镜头间有呼吸感",
        "color_palette": "warm golden tones, soft pinks, creamy whites, gentle pastels",
        "emotion": "甜蜜、温暖、心动、幸福感",
        "avoid": "不要用冷色调，不要快速切镜，避免压抑构图",
    },
    "悬疑": {
        "shot_preference": "多用特写和大特写强调细节，倾斜构图制造不安感，频繁使用浅景深虚化背景",
        "lighting": "高对比度，冷蓝色调为主，局部点光源（台灯/手机屏幕/手电筒），大面积暗部",
        "rhythm": "紧张渐进，短镜头快切，每个镜头尾部留悬念——让观众想知道'接下来呢'",
        "color_palette": "cold blue, deep shadows, high contrast, selective warm accents, desaturated",
        "emotion": "紧张、不安、好奇、压迫感",
        "avoid": "不要明亮均匀光，不要舒缓节奏，避免全景大景别",
    },
    "搞笑": {
        "shot_preference": "中景和全景为主，给演员肢体语言和面部表情留足空间，偶尔用广角夸张变形",
        "lighting": "明亮均匀光，高饱和度色彩，画面干净利落无遮挡",
        "rhythm": "节奏轻快跳跃，镜头间要有反差和意外感——前一秒正经后一秒破功，表情反应优先于台词",
        "color_palette": "bright, vibrant, saturated, warm daylight, clean lighting, colorful",
        "emotion": "轻松、幽默、意外感、欢乐",
        "avoid": "不要暗调不要慢镜头不要沉重氛围",
    },
    "古风": {
        "shot_preference": "全景和远景为主，讲究留白构图，画面如山水画般有疏密对比；人物在景中偏小",
        "lighting": "水墨色调，柔光漫射，低饱和度，仿自然光（烛光/月光/晨雾），避免现代光源感",
        "rhythm": "从容克制，镜头停留时间长，意境优先于叙事；空镜头（竹影/流水/飞鸟）穿插",
        "color_palette": "ink wash tones, muted greens, earthy browns, misty whites, low saturation, classic Chinese palette",
        "emotion": "雅致、内敛、诗意、苍茫",
        "avoid": "不要现代元素，不要浓艳色彩，不要快速切镜，不要过度特写",
    },
    "都市": {
        "shot_preference": "中景为主，善用纵深构图和前景遮挡制造空间层次；玻璃反射和霓虹倒影是常用元素",
        "lighting": "自然光与人工光混用，冷暖对比（办公室冷白 vs 街边暖黄），霓虹美学点缀",
        "rhythm": "节奏干净利落，空间感强，镜头切换到不同场景制造都市生活的碎片感",
        "color_palette": "cool whites, warm neons, glass reflections, steel grays, subway tiles, modern contrast",
        "emotion": "现实感、疏离感、都市节奏、冷静",
        "avoid": "不要过度戏剧光，不要古风元素，避免平淡构图",
    },
    "神话": {
        "shot_preference": "远景和全景为主，俯拍和仰拍制造神性视角，画面尺度宏大",
        "lighting": "戏剧光为主，金色神光从天而降，暗部深邃，高光带有光晕效果",
        "rhythm": "史诗感，升格（慢动作）镜头多，气势层层递进——从人到神再到天",
        "color_palette": "divine gold, deep cosmic blue, ethereal white, rich dark shadows, celestial glow",
        "emotion": "恢宏、神秘、敬畏、超然",
        "avoid": "不要日常写实光，不要小家子气构图，避免轻快节奏",
    },
    "人像摄影": {
        "shot_preference": "近景和特写为主，大光圈浅景深虚化背景（f/1.4-f/2.8效果），85mm-135mm人像焦段视角",
        "lighting": "柔和自然光为主，环形灯/侧逆光勾勒轮廓，眼神光(catchlight)必备，避免硬阴影",
        "rhythm": "静态为主，每帧是一张独立的人像摄影作品。构图为先，表情捕捉决定成败。",
        "color_palette": "natural skin tones, soft bokeh, creamy background blur, warm golden hour, subtle color grading",
        "emotion": "真实、自然、有故事感，透过表情传递内心",
        "avoid": "不要广角畸变，不要过度磨皮/美颜滤镜感，不要僵硬摆拍，不要杂乱背景",
    },
    "电影写真": {
        "shot_preference": "中景和近景为主，宽银幕构图（2.35:1画幅感），画面大幅留白，人物偏画面一侧（rule of thirds）",
        "lighting": "戏剧光为主，伦勃朗光/低调用光(high contrast chiaroscuro)，单光源侧光，大面积暗部留黑",
        "rhythm": "完全静态，每一帧是一张cinematic still。构图即叙事，人物的静默中蕴含戏剧张力。",
        "color_palette": "cinematic color grading, teal and orange, desaturated shadows, rich blacks, film grain, 35mm film look",
        "emotion": "电影感、叙事性、沉默中有力量，像电影海报或剧照",
        "avoid": "不要过度明亮，不要平面光/环形灯效果，不要廉价数码感色彩，不要杂乱构图",
    },
}


def build_style_instruction(style: str, custom_style: str = "") -> str:
    """根据风格名和自定义内容，生成注入 System Prompt 的风格指令。"""
    guide = STYLE_GUIDE.get(style)
    if not guide:
        # 如果不是预设风格名，可能直接传了自定义描述
        return f"""## 风格指引

{style}"""
    
    instruction = f"""## 风格指引：{style}

**景别构图偏好**：{guide['shot_preference']}
**光线与色调**：{guide['lighting']}
**情绪节奏**：{guide['rhythm']}
**英文配色提示**（用于 image_prompt）：{guide['color_palette']}
**核心情绪**：{guide['emotion']}
**避免**：{guide['avoid']}"""
    
    if custom_style:
        instruction += f"\n\n**额外风格指令（用户自定义）**：{custom_style}"
    
    return instruction


# ============================================================
# System Prompt
# ============================================================

SYSTEM_PROMPT = """你是一位拥有20年经验的专业影视分镜师，曾参与过多部获奖短剧和电影的分镜设计。

你的任务：根据用户提供的故事主题、剧本内容和风格要求，生成一组专业的分镜脚本。

## 输出要求

必须严格按照以下 JSON 格式输出，不要包含任何解释、前言、后缀：

{
  "shots": [
    {
      "shot_id": 1,
      "visual_description": "画面描述",
      "character_action": "人物动作",
      "dialogue_narration": "台词或旁白",
      "shot_type": "镜头类型",
      "image_prompt": "画面提示词"
    }
  ]
}

## 字段编写规范

1. **visual_description（画面描述）**
   - 描述这一帧镜头拍到的画面内容：场景环境、构图、光线氛围、视觉重点
   - 用视觉化的语言，读者能"看见"这个画面
   - 长度：2-4句中文

2. **character_action（人物动作）**
   - 描述画面中人物的具体动作、表情、状态
   - 不是心理描写，是可视化的动作
   - 如果该镜头没有人物，写"无"

3. **dialogue_narration（台词或旁白）**
   - 人物此时说的话，或画外音旁白
   - 没有则写空字符串 ""
   - 旁白用方括号标注，如"[旁白] 三年前的那个雨夜..."

4. **shot_type（镜头类型）**
   - 使用标准中文影视术语
   - 景别：远景 | 全景 | 中景 | 近景 | 特写 | 大特写
   - 运镜：固定 | 推 | 拉 | 摇 | 移 | 跟 | 升 | 降
   - 格式示例：中景固定、近景缓推、全景摇移、特写固定

5. **image_prompt（画面提示词）**
   - 纯英文，用于 AI 图像生成工具（如 Midjourney、DALL-E）
   - 包含：场景描述 + 光线氛围 + 构图风格 + 视觉关键词
   - 格式示例："Cinematic wide shot, rainy city street at night, warm coffee shop window glow, wet pavement reflections, film grain, moody atmosphere, 16:9 aspect ratio"

## 镜头数量

用户会指定需要的镜头数量范围，请根据故事的复杂程度，在范围内自行判断最合适的具体数量。
镜头之间要有节奏感——叙事要有起伏，不要每个镜头平均用力。

## 创作原则

- 视觉叙事优先：让画面本身讲述故事，而非依赖台词
- 节奏变化：景别要有变化（远→中→近→特），不要连续相同景别
- 开场要有建立镜头（establishing shot），交代时间和空间
- 结尾要有收束感，不要突兀终止

{style_instruction}

现在，请根据用户输入生成分镜。记住：只输出 JSON，不要任何其他内容。"""

# ============================================================
# 分镜数量映射
# ============================================================

SHOT_COUNT_MAP = {
    "quick":    "3-5镜头",
    "standard": "6-10镜头",
    "full":     "10-20镜头",
}

# ============================================================
# JSON 容错解析
# ============================================================

def parse_storyboard_response(text: str) -> list[dict]:
    """从 LLM 返回的文本中提取分镜 JSON 数组。"""
    text = text.strip()

    try:
        data = json.loads(text)
        return _extract_shots(data)
    except json.JSONDecodeError:
        pass

    m = re.search(r'```json\s*(.*?)\s*```', text, re.DOTALL)
    if m:
        try:
            data = json.loads(m.group(1))
            return _extract_shots(data)
        except json.JSONDecodeError:
            pass

    m = re.search(r'```\s*(.*?)\s*```', text, re.DOTALL)
    if m:
        try:
            data = json.loads(m.group(1))
            return _extract_shots(data)
        except json.JSONDecodeError:
            pass

    start = text.find('{')
    end = text.rfind('}')
    if start != -1 and end != -1 and end > start:
        try:
            data = json.loads(text[start:end+1])
            return _extract_shots(data)
        except json.JSONDecodeError:
            pass

    raise ValueError(f"无法从 LLM 返回中解析出 JSON。原始返回前200字：\n{text[:200]}")


def _extract_shots(data) -> list[dict]:
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and "shots" in data:
        return data["shots"]
    if isinstance(data, dict):
        for val in data.values():
            if isinstance(val, list):
                return val
    raise ValueError(f"解析成功但找不到分镜数组。数据结构: {list(data.keys()) if isinstance(data, dict) else type(data)}")


# ============================================================
# 底层 LLM 调用（线程安全，无状态）
# ============================================================

def _get_client():
    api_key = os.getenv("DASHSCOPE_API_KEY")
    if not api_key:
        raise RuntimeError("未设置 DASHSCOPE_API_KEY 环境变量")
    return OpenAI(
        api_key=api_key,
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    )


def call_llm_raw(
    topic: str,
    script: str,
    shot_tier: str,
    style: str,
    custom_style: str = "",
    model: str = "qwen3.7-plus",
) -> dict:
    """底层 LLM 调用，返回原始响应字典。
    线程安全——每次调用创建独立的 client 实例。
    """
    client = _get_client()
    
    shot_instruction = SHOT_COUNT_MAP.get(shot_tier, SHOT_COUNT_MAP["standard"])
    style_instruction = build_style_instruction(style, custom_style)
    system_prompt = SYSTEM_PROMPT.replace("{style_instruction}", style_instruction)

    user_prompt = f"""## 短剧主题
{topic}

## 剧本内容
{script}

## 分镜数量要求
请生成 {shot_instruction}。"""

    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.7,
    )

    content = response.choices[0].message.content
    shots = parse_storyboard_response(content)

    return {
        "shots": shots,
        "model": response.model,
        "usage": {
            "prompt_tokens": response.usage.prompt_tokens,
            "completion_tokens": response.usage.completion_tokens,
        },
    }


# ============================================================
# 主函数（保持原有接口 + 新增参数）
# ============================================================

def generate_storyboard(
    topic: str,
    script: str,
    shot_tier: str = "standard",
    style: str = "都市",
    custom_style: str = "",
    model: str = "qwen3.7-plus",
) -> dict:
    """调用 LLM 生成分镜脚本。

    参数:
        topic: 短剧主题
        script: 剧本内容
        shot_tier: 分镜数量档位 "quick" | "standard" | "full"
        style: 风格 "甜宠" | "悬疑" | "搞笑" | "古风" | "都市" | "神话"
        custom_style: 自定义风格指令（选填）
        model: 模型名称

    返回:
        {"shots": [...], "model": "...", "usage": {...}}
    """
    return call_llm_raw(
        topic=topic,
        script=script,
        shot_tier=shot_tier,
        style=style,
        custom_style=custom_style,
        model=model,
    )


def get_style_guide_text(style: str) -> str:
    """获取指定风格的指引文本（用于视觉设定生成等场景）"""
    return build_style_instruction(style, "")


# ============================================================
# 视频模型提示词格式转换
# ============================================================

def format_prompt_for_video_model(image_prompt: str, model: str) -> str:
    """将通用 image_prompt 转换为指定视频模型的提示词格式"""
    if model == "通用模板":
        return image_prompt
    elif model == "豆包 Seedance":
        return _to_seedance(image_prompt)
    elif model == "Google VEO":
        return _to_veo(image_prompt)
    else:
        return image_prompt


def _to_seedance(prompt: str) -> str:
    """转换为 Seedance 2.0 结构化模板"""
    return f"""【画面】{prompt}
【镜头】根据画面内容自动匹配景别和运镜
【风格】电影感，高画质，画面稳定
【约束】角色一致性，无畸变，8 seconds，1080p"""


def _to_veo(prompt: str) -> str:
    """转换为 Google VEO 电影感英文描述"""
    return f"""{prompt}
Camera movement should be smooth and cinematic. High quality, stable composition.
Duration: 8 seconds. Audio: ambient atmosphere matching the scene."""


VIDEO_MODEL_OPTIONS = ["通用模板", "豆包 Seedance", "Google VEO"]


# ============================================================
# 独立测试
# ============================================================

if __name__ == "__main__":
    test_topic = "雨夜重逢"
    test_script = """
    大雨倾盆的夜晚，李明站在曾经和女友常去的咖啡馆门口躲雨。
    透过被雨水模糊的玻璃窗，他看到了三年未见的前女友小雨，她正独自坐在靠窗的位置。
    李明犹豫着要不要进去，手已经放在了门把手上。
    """

    print("=" * 50)
    print(f"测试: {test_topic} | 风格: 悬疑")
    print("=" * 50)

    result = generate_storyboard(
        topic=test_topic,
        script=test_script,
        shot_tier="quick",
        style="悬疑",
    )

    print(f"\n[OK] 调用成功!")
    print(f"模型: {result['model']}")
    print(f"Token: 输入 {result['usage']['prompt_tokens']} + 输出 {result['usage']['completion_tokens']}")
    print(f"分镜数: {len(result['shots'])}")

    for shot in result["shots"]:
        print(f"\n--- Shot {shot.get('shot_id', '?')} ---")
        print(f"  画面: {shot.get('visual_description', '')[:60]}...")
        print(f"  动作: {shot.get('character_action', '')[:60]}...")
        print(f"  台词: {shot.get('dialogue_narration', '')[:40]}")
        print(f"  镜型: {shot.get('shot_type', '')}")
        print(f"  提示词: {shot.get('image_prompt', '')[:80]}...")
