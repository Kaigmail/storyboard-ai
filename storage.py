# -*- coding: utf-8 -*-
"""
本地存储模块 — 图片下载、项目保存、配置管理、历史记录
"""
import os
import json
import shutil
import urllib.request
from datetime import datetime


def get_config_path():
    """config.json 存放位置（EXE 同目录，开发时是项目目录）"""
    base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, "config.json")


def load_config() -> dict:
    """加载配置文件"""
    path = get_config_path()
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_config(config: dict):
    """保存配置文件"""
    path = get_config_path()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def get_storage_path(config: dict = None) -> str:
    """获取存储路径（用户自定义 or 默认）"""
    if config is None:
        config = load_config()
    path = config.get("storage_path", "")
    if path and os.path.isdir(path):
        return path
    # 默认：C:\Users\<用户名>\storyboard-ai
    default = os.path.join(os.path.expanduser("~"), "storyboard-ai")
    os.makedirs(default, exist_ok=True)
    return default


def create_project_folder(topic: str, storage_path: str = None) -> str:
    """创建项目文件夹，返回文件夹路径"""
    if storage_path is None:
        storage_path = get_storage_path()
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_topic = "".join(c for c in topic if c.isalnum() or c in " _-")[:20].strip()
    folder_name = f"{ts}_{safe_topic}" if safe_topic else ts
    project_dir = os.path.join(storage_path, folder_name)
    os.makedirs(project_dir, exist_ok=True)
    return project_dir


def download_image(url: str, save_path: str) -> bool:
    """下载图片到本地，返回是否成功"""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "storyboard-ai"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            with open(save_path, "wb") as f:
                f.write(resp.read())
        return True
    except Exception:
        return False


def save_json(data: dict, path: str):
    """保存 JSON 到文件"""
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_json(path: str) -> dict:
    """从文件加载 JSON"""
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_project(
    project_dir: str,
    storyboard_result: dict,
    visual_setting: dict,
    ref_urls: dict,
):
    """保存完整项目数据"""
    # 文字分镜
    save_json(storyboard_result, os.path.join(project_dir, "storyboard.json"))
    # 视觉设定
    if visual_setting:
        save_json(visual_setting, os.path.join(project_dir, "visual_setting.json"))
    # 参考图元数据
    if ref_urls:
        save_json(ref_urls, os.path.join(project_dir, "ref_urls.json"))


def download_ref_images(project_dir: str, ref_urls: dict, ref_prompts: dict = None) -> dict:
    """下载参考图到本地，返回 {ref_name: local_path}。同时保存 prompt txt。"""
    local = {}
    for ref_name, url in ref_urls.items():
        if not url:
            continue
        local_path = os.path.join(project_dir, f"ref_{ref_name}.png")
        if download_image(url, local_path):
            local[ref_name] = local_path
    # 保存 prompt txt
    if ref_prompts:
        for ref_name, prompt_text in ref_prompts.items():
            txt_path = os.path.join(project_dir, f"ref_{ref_name}_prompt.txt")
            with open(txt_path, "w", encoding="utf-8") as f:
                f.write(f"{ref_name} 参考图生成 Prompt\n")
                f.write(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write(f"{'='*50}\n\n")
                f.write(prompt_text)
    return local


def save_project_readme(project_dir: str, topic: str, style: str, shots: list):
    """在项目文件夹根目录生成 README.txt 摘要"""
    lines = []
    lines.append("=" * 50)
    lines.append(f"项目: {topic}")
    lines.append(f"风格: {style}")
    lines.append(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"分镜数: {len(shots)}")
    lines.append("=" * 50)
    lines.append("")

    for s in shots:
        lines.append(f"SHOT {s.get('shot_id', '?')}  [{s.get('shot_type', '')}]")
        lines.append(f"  画面描述: {s.get('visual_description', '')}")
        lines.append(f"  人物动作: {s.get('character_action', '')}")
        lines.append(f"  台词/旁白: {s.get('dialogue_narration', '') or '（无）'}")
        lines.append(f"  提示词: {s.get('image_prompt', '')}")
        lines.append(f"  图片: shot_{s.get('shot_id', 0):02d}.png")
        lines.append("")

    with open(os.path.join(project_dir, "README.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def download_shot_images(project_dir: str, shots: list, image_urls: list) -> list:
    """下载分镜图到本地，更新 shots 的 local_path"""
    for i, url in enumerate(image_urls):
        if i >= len(shots):
            break
        local_path = os.path.join(project_dir, f"shot_{shots[i]['shot_id']:02d}.png")
        if download_image(url, local_path):
            shots[i]["local_image_path"] = local_path
        else:
            shots[i]["local_image_path"] = ""
    return shots


def add_history_record(
    project_id: str,
    topic: str,
    style: str,
    shot_count: int,
    image_count: int,
    total_tokens: int,
):
    """向 records.json 追加一条历史记录"""
    storage_path = get_storage_path()
    records_path = os.path.join(storage_path, "records.json")
    records = load_json(records_path) if os.path.exists(records_path) else []

    record = {
        "id": project_id,
        "topic": topic,
        "style": style,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "shot_count": shot_count,
        "image_count": image_count,
        "total_tokens": total_tokens,
    }
    records.insert(0, record)
    # 最多保留 50 条
    records = records[:50]
    save_json(records, records_path)


def get_history() -> list:
    """获取历史记录列表"""
    storage_path = get_storage_path()
    records_path = os.path.join(storage_path, "records.json")
    if os.path.exists(records_path):
        return load_json(records_path)
    return []
