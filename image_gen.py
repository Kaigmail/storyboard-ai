# -*- coding: utf-8 -*-
"""
AI短剧分镜生成器 - 图像生成模块 (Wan2.7-Image-PRO)

Wan2.7-Image-PRO 通过 DashScope SDK 同步返回结果，无需异步轮询。
"""
import os
import json
import re
from dotenv import load_dotenv
from dashscope.aigc.image_generation import ImageGeneration
from openai import OpenAI

load_dotenv()

# ============================================================
# 统一视觉设定生成
# ============================================================

VISUAL_SETTING_PROMPT = """你是一位影视美术指导，负责为短剧分镜设定统一的视觉风格。

根据用户提供的剧本、风格偏好和已有的分镜内容，输出一份"统一视觉设定"，确保所有镜头在视觉上保持一致。

## 输出格式

严格按照以下 JSON 格式输出，不要包含任何其他文字：

{
  "characters": "对主角的外貌、年龄、体型、发型、服装的详细描述。英文。",
  "core_scenes": "核心场景描述：空间布局、关键道具、建筑特征。英文。",
  "art_style": "整体画风：写实/电影感/插画/水墨... 加构图特点。英文。",
  "color_palette": "主色调和配色方案。英文。",
  "lighting": "光线设计：光源方向和质感。英文。",
  "negative_prompt": "负面约束：要避免的视觉元素，逗号分隔。英文。"
}

## 产出要求

- 所有描述用英文
- 具体、明确、可视化
- 角色描述足够详细，让不同镜头里同一个角色看起来是同一个人
- 负面约束有针对性

现在，请根据以下输入生成统一视觉设定。只输出 JSON。"""


def generate_visual_setting(
    topic: str,
    script: str,
    style: str,
    custom_style: str = "",
    shots: list = None,
    style_guide_text: str = "",
) -> dict:
    """调用文本 LLM 生成统一视觉设定。"""
    api_key = os.getenv("DASHSCOPE_API_KEY")
    if not api_key:
        raise RuntimeError("未设置 DASHSCOPE_API_KEY")

    client = OpenAI(
        api_key=api_key,
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    )

    shot_summary = ""
    if shots:
        shot_summary = "\n".join(
            f"Shot {s['shot_id']}: [{s['shot_type']}] {s['visual_description']}"
            for s in shots[:6]
        )

    user_prompt = f"""## 短剧主题
{topic}

## 剧本内容
{script}

## 风格偏好
{style}
{style_guide_text if style_guide_text else ''}

## 自定义风格
{custom_style if custom_style else '无'}

## 已有分镜内容
{shot_summary if shot_summary else '（未生成分镜）'}"""

    response = client.chat.completions.create(
        model="qwen3.7-plus",
        messages=[
            {"role": "system", "content": VISUAL_SETTING_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.7,
    )

    content = response.choices[0].message.content.strip()

    # JSON 解析（多策略容错）
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        m = re.search(r'```json\s*(.*?)\s*```', content, re.DOTALL)
        if m:
            data = json.loads(m.group(1))
        else:
            m = re.search(r'```\s*(.*?)\s*```', content, re.DOTALL)
            if m:
                data = json.loads(m.group(1))
            else:
                start = content.find('{')
                end = content.rfind('}')
                if start != -1 and end != -1:
                    data = json.loads(content[start:end+1])
                else:
                    raise ValueError(f"视觉设定 JSON 解析失败: {content[:200]}")

    return {
        "characters": data.get("characters", ""),
        "core_scenes": data.get("core_scenes", ""),
        "art_style": data.get("art_style", ""),
        "color_palette": data.get("color_palette", ""),
        "lighting": data.get("lighting", ""),
        "negative_prompt": data.get("negative_prompt", ""),
    }


# ============================================================
# 图片生成核心函数（同步）
# ============================================================

def _image_urls_from_response(rsp) -> list:
    """从 ImageGeneration 响应中提取图片 URL 列表"""
    if rsp.status_code != 200:
        raise RuntimeError(f"图片生成失败: {rsp.message}")
    urls = []
    for choice in rsp.output.choices:
        for item in choice.message.content:
            if item.get("type") == "image":
                urls.append(item["image"])
    return urls


def _text2image(prompt: str, size: str = "1K", n: int = 1) -> list:
    """文本生图，返回图片 URL 列表"""
    rsp = ImageGeneration.call(
        model="wan2.7-image-pro",
        messages=[{"role": "user", "content": [{"text": prompt}]}],
        size=size,
        n=n,
        watermark=False,
    )
    return _image_urls_from_response(rsp)


def _text2image_with_refs(prompt: str, ref_image_urls: list, size: str = "1K", n: int = 1) -> list:
    """带参考图的文本生图，返回图片 URL 列表"""
    content = [{"text": prompt}]
    for url in ref_image_urls:
        content.append({"image": url})

    rsp = ImageGeneration.call(
        model="wan2.7-image-pro",
        messages=[{"role": "user", "content": content}],
        size=size,
        n=n,
        watermark=False,
    )
    return _image_urls_from_response(rsp)


# ============================================================
# 参考图生成
# ============================================================

def generate_char_portrait(visual_setting: dict, custom_prompt: str = "") -> str:
    """生成角色正面参考图，返回图片 URL"""
    prompt = f"""Character reference sheet, front view portrait against plain light gray background.
{visual_setting.get('characters', '')}
Studio lighting, neutral expression, looking at camera.
{visual_setting.get('art_style', 'photorealistic')}
{visual_setting.get('negative_prompt', '')}
photorealistic, high detail, professional headshot style, clean background."""
    if custom_prompt:
        prompt += f"\n\nAdditional requirements: {custom_prompt}"
    urls = _text2image(prompt, size="1K", n=1)
    return urls[0] if urls else None


def generate_char_fullbody(visual_setting: dict, custom_prompt: str = "") -> str:
    """生成角色全身参考图，返回图片 URL"""
    prompt = f"""Character reference sheet, full body standing pose against plain light gray background.
{visual_setting.get('characters', '')}
Full outfit shown clearly, neutral standing pose, arms at sides.
{visual_setting.get('art_style', 'photorealistic')}
{visual_setting.get('negative_prompt', '')}
photorealistic, high detail, fashion catalog style, clean background."""
    if custom_prompt:
        prompt += f"\n\nAdditional requirements: {custom_prompt}"
    urls = _text2image(prompt, size="1K", n=1)
    return urls[0] if urls else None


def generate_scene_reference(visual_setting: dict, custom_prompt: str = "") -> str:
    """生成核心场景参考图，返回图片 URL（三重无人约束）"""
    prompt = f"""ABSOLUTELY NO PEOPLE, NO CHARACTERS, NO HUMANS.
Empty location reference image — architecture, furniture, lighting, atmosphere only.
NO silhouettes, NO figures, NO faces, NO hands, NO body parts of any kind.

{visual_setting.get('core_scenes', '')}
{visual_setting.get('art_style', 'cinematic')}
Color palette: {visual_setting.get('color_palette', '')}
Lighting: {visual_setting.get('lighting', '')}

NO PEOPLE, NO CHARACTERS, NO HUMANS, NO FIGURES.
{visual_setting.get('negative_prompt', '')}
people, person, human, character, figure, silhouette, face

CRITICAL: This must be a completely empty scene. ZERO people of any kind.
Cinematic composition, high detail, wide angle establishing shot."""
    if custom_prompt:
        prompt += f"\n\nAdditional requirements: {custom_prompt}"
    urls = _text2image(prompt, size="1K", n=1)
    return urls[0] if urls else None


# ============================================================
# 分镜组图生成
# ============================================================

def generate_storyboard_group(
    shots: list,
    visual_setting: dict,
    ref_urls: dict,
    shot_tier: str = "standard",
) -> list:
    """生成分镜组图，返回图片 URL 列表（按 shot_id 顺序）。

    参数:
        shots: 分镜列表
        visual_setting: 统一视觉设定
        ref_urls: 参考图 {"char_front": url, "char_full": url, "scene_main": url}
        shot_tier: 分镜数量档位

    返回:
        [url_for_shot_1, url_for_shot_2, ...]
    """
    shot_descriptions = []
    for s in shots:
        shot_descriptions.append(
            f"Shot {s['shot_id']} [{s.get('shot_type', '')}]: {s.get('visual_description', '')}. "
            f"Action: {s.get('character_action', '')}. "
            f"Prompt: {s.get('image_prompt', '')}"
        )

    group_prompt = f"""Cinematic storyboard sequence, {len(shots)} consecutive shots.
All shots must maintain EXACT character consistency, scene consistency, and visual style.

CHARACTERS:
{visual_setting.get('characters', '')}

SCENE:
{visual_setting.get('core_scenes', '')}

STYLE:
{visual_setting.get('art_style', 'cinematic')}
Color palette: {visual_setting.get('color_palette', '')}
Lighting: {visual_setting.get('lighting', '')}

NEGATIVE:
{visual_setting.get('negative_prompt', '')}

STORYBOARD SHOTS:
{chr(10).join(shot_descriptions)}

CRITICAL: Each shot must be a distinct image. Character appearance, clothing, and scene details must remain IDENTICAL across all shots."""

    ref_image_urls = [url for url in ref_urls.values() if url]

    if ref_image_urls:
        return _text2image_with_refs(group_prompt, ref_image_urls, size="1K", n=len(shots))
    else:
        return _text2image(group_prompt, size="1K", n=len(shots))


# ============================================================
# 单镜重生成
# ============================================================

def regenerate_single_shot(
    shot: dict,
    visual_setting: dict,
    ref_urls: dict = None,
) -> str:
    """重新生成单张分镜图，返回图片 URL"""
    prompt = f"""Single cinematic shot.
CHARACTER: {visual_setting.get('characters', '')}
SCENE: {visual_setting.get('core_scenes', '')}
STYLE: {visual_setting.get('art_style', 'cinematic')}
Color: {visual_setting.get('color_palette', '')}
Lighting: {visual_setting.get('lighting', '')}
NEGATIVE: {visual_setting.get('negative_prompt', '')}

THIS SHOT: [{shot.get('shot_type', '')}]
{shot.get('visual_description', '')}
{shot.get('image_prompt', '')}"""

    if ref_urls:
        ref_list = [url for url in ref_urls.values() if url]
        if ref_list:
            urls = _text2image_with_refs(prompt, ref_list, size="1K", n=1)
            return urls[0] if urls else None

    urls = _text2image(prompt, size="1K", n=1)
    return urls[0] if urls else None
