# -*- coding: utf-8 -*-
"""
AI短剧分镜生成器 - Flask Web 应用 (V2.2)
+ Key 管理 + 本地存储 + 历史浏览 + 视频模型转换
+ 参考图确认流程：阶段1-3 → 暂停 → 用户确认 → 阶段4
"""
import os
import sys
import json
import traceback
import threading
from queue import Empty, Queue
from time import monotonic
from flask import Flask, render_template, request, jsonify, Response, send_from_directory
from dotenv import load_dotenv

load_dotenv()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from prompt import (
    call_llm_raw, get_style_guide_text,
    format_prompt_for_video_model, VIDEO_MODEL_OPTIONS,
)
from image_gen import (
    generate_visual_setting, generate_char_portrait,
    generate_char_fullbody, generate_scene_reference,
    generate_storyboard_group, regenerate_single_shot,
)
from storage import (
    load_config, save_config, get_storage_path, get_config_path,
    create_project_folder, save_project, download_ref_images,
    download_shot_images, add_history_record, get_history,
    load_json, save_json, save_project_readme,
)
import logger

# PyInstaller 兼容
if getattr(sys, 'frozen', False):
    template_dir = os.path.join(sys._MEIPASS, 'templates')
else:
    template_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'templates')

app = Flask(__name__, template_folder=template_dir)
VALID_TIERS = ["quick", "standard", "full"]
LLM_TIMEOUT_SECONDS = 120
LLM_HEARTBEAT_SECONDS = 2


def _sse(event: str, data: str) -> str:
    return f"event: {event}\ndata: {data}\n\n"


# ============================================================
# 路由：页面
# ============================================================

@app.route("/")
def index():
    config = load_config()
    if not (config.get("api_key") or os.getenv("DASHSCOPE_API_KEY")):
        return render_template("settings.html")
    return render_template("index.html", video_models=VIDEO_MODEL_OPTIONS)


@app.route("/settings")
def settings():
    return render_template("settings.html")


# ============================================================
# API: 配置管理
# ============================================================

@app.route("/api/config", methods=["GET"])
def api_get_config():
    config = load_config()
    return jsonify({
        "has_key": bool(config.get("api_key") or os.getenv("DASHSCOPE_API_KEY")),
        "remember": config.get("remember", False),
        "storage_path": config.get("storage_path", ""),
    })


@app.route("/api/config", methods=["POST"])
def api_save_config():
    data = request.get_json(silent=True) or {}
    config = load_config()
    if data.get("api_key"):
        config["api_key"] = data["api_key"].strip()
    config["remember"] = data.get("remember", False)
    storage_path = data.get("storage_path", "").strip()
    if storage_path:
        os.makedirs(storage_path, exist_ok=True)
        config["storage_path"] = storage_path
    if config.get("api_key"):
        os.environ["DASHSCOPE_API_KEY"] = config["api_key"]
    persisted = dict(config)
    if not persisted.get("remember"):
        persisted.pop("api_key", None)
    save_config(persisted)
    return jsonify({"ok": True})


# ============================================================
# API: 阶段 1-3（文字分镜 + 视觉设定 + 参考图）
# ============================================================

@app.route("/api/generate-stream")
def api_generate_stream():
    topic = request.args.get("topic", "").strip()
    script = request.args.get("script", "").strip()
    shot_tier = request.args.get("shot_tier", "standard").strip()
    style = request.args.get("style", "都市").strip()
    custom_style = request.args.get("custom_style", "").strip()

    if not topic or not script:
        return Response(_sse("errormsg", "请填写主题和剧本"), mimetype="text/event-stream")

    config = load_config()
    api_key = config.get("api_key") or os.getenv("DASHSCOPE_API_KEY")
    if not api_key:
        return Response(_sse("errormsg", "请先设置 API Key"), mimetype="text/event-stream")
    os.environ["DASHSCOPE_API_KEY"] = api_key

    def generate():
        # === 阶段1: 文字分镜 ===
        logger.info(f"阶段1开始: 主题={topic}, 风格={style}")
        yield _sse("progress", json.dumps({"stage": 1, "text": "正在生成文字分镜...", "percent": 5}, ensure_ascii=False))
        result_queue = Queue(maxsize=1)

        def worker():
            try:
                result_queue.put((call_llm_raw(
                    topic=topic, script=script, shot_tier=shot_tier,
                    style=style, custom_style=custom_style,
                ), None))
            except Exception as exc:
                result_queue.put((None, exc))

        threading.Thread(target=worker, daemon=True).start()
        deadline = monotonic() + LLM_TIMEOUT_SECONDS
        while True:
            remaining = deadline - monotonic()
            if remaining <= 0:
                logger.error("阶段1文字分镜生成超时")
                yield _sse("errormsg", "文字分镜生成超时，请重试")
                return
            try:
                storyboard, error = result_queue.get(timeout=min(LLM_HEARTBEAT_SECONDS, remaining))
                break
            except Empty:
                elapsed = max(0, int(LLM_TIMEOUT_SECONDS - remaining + LLM_HEARTBEAT_SECONDS))
                yield _sse("progress", json.dumps({
                    "stage": 1, "text": f"大模型正在分析剧本... ({elapsed}秒)",
                    "percent": min(5 + int(elapsed / LLM_TIMEOUT_SECONDS * 15), 20),
                }, ensure_ascii=False))
        if error is not None:
            logger.error(f"阶段1失败: {error}")
            yield _sse("errormsg", "文字分镜生成失败，请查看本地日志")
            return

        shots = storyboard["shots"]
        logger.info(f"阶段1完成: {len(shots)}镜, {storyboard.get('usage',{}).get('completion_tokens',0)}tokens")
        yield _sse("result", json.dumps(storyboard, ensure_ascii=False))
        yield _sse("progress", json.dumps({"stage": 1, "text": f"文字分镜完成，共 {len(shots)} 镜", "percent": 25, "done": True}, ensure_ascii=False))

        # === 阶段2: 视觉设定 ===
        yield _sse("progress", json.dumps({"stage": 2, "text": "生成统一视觉设定...", "percent": 28}, ensure_ascii=False))
        try: vs = generate_visual_setting(topic=topic, script=script, style=style, custom_style=custom_style, shots=shots, style_guide_text=get_style_guide_text(style))
        except Exception as e:
            logger.error(f"阶段2视觉设定失败: {type(e).__name__}")
            yield _sse("errormsg", f"视觉设定失败: {e}")
            return
        yield _sse("visual_setting", json.dumps(vs, ensure_ascii=False))
        yield _sse("progress", json.dumps({"stage": 2, "text": "视觉设定完成", "percent": 35, "done": True}, ensure_ascii=False))

        # === 阶段3: 参考图 ===
        ref_urls = {}
        ref_specs = [
            ("char_front", "角色正面", generate_char_portrait),
            ("char_full", "角色全身", generate_char_fullbody),
            ("scene_main", "核心场景", generate_scene_reference),
        ]
        for i, (name, label, fn) in enumerate(ref_specs):
            yield _sse("progress", json.dumps({"stage": 3, "text": f"正在生成{label}参考图...", "percent": 38 + i * 6}, ensure_ascii=False))
            try:
                url = fn(vs)
                ref_urls[name] = url
                yield _sse("ref_image_ready", json.dumps({"ref_name": name, "image_url": url}, ensure_ascii=False))
            except Exception as e:
                yield _sse("ref_image_failed", json.dumps({"ref_name": name, "error": str(e)}, ensure_ascii=False))

        yield _sse("progress", json.dumps({"stage": 3, "text": f"参考图完成 ({len(ref_urls)}/3)", "percent": 60, "done": True}, ensure_ascii=False))
        # 暂停，通知前端可确认
        yield _sse("refs_complete", json.dumps({"ref_urls": ref_urls}, ensure_ascii=False))

    return Response(generate(), mimetype="text/event-stream")


# ============================================================
# API: 阶段 4（分镜组图生成）—— POST SSE
# ============================================================

@app.route("/api/generate-images", methods=["POST"])
def api_generate_images():
    data = request.get_json(silent=True) or {}
    shots = data.get("shots", [])
    visual_setting = data.get("visual_setting", {})
    ref_urls = data.get("ref_urls", {})
    topic = data.get("topic", "未命名").strip()
    style = data.get("style", "")

    if not shots:
        return Response(_sse("errormsg", "缺少分镜数据"), mimetype="text/event-stream")

    config = load_config()
    api_key = config.get("api_key") or os.getenv("DASHSCOPE_API_KEY")
    if api_key:
        os.environ["DASHSCOPE_API_KEY"] = api_key

    def generate():
        logger.info(f"阶段4开始: {len(shots)}镜")
        yield _sse("progress", json.dumps({"stage": 4, "text": "正在生成分镜配图...", "percent": 5}, ensure_ascii=False))

        try:
            image_urls = generate_storyboard_group(shots=shots, visual_setting=visual_setting, ref_urls=ref_urls, shot_tier="standard")
        except Exception as e:
            logger.error(f"阶段4组图失败: {e}")
            yield _sse("errormsg", f"组图生成失败: {e}"); return

        total = len(shots)
        for i, url in enumerate(image_urls):
            if i < total:
                yield _sse("image_ready", json.dumps({"shot_id": shots[i]["shot_id"], "image_url": url}, ensure_ascii=False))
                pct = min(10 + int((i + 1) / total * 85), 95)
                yield _sse("progress", json.dumps({"stage": 4, "text": f"生成中... ({i+1}/{total})", "percent": pct}, ensure_ascii=False))

        # 本地保存
        storage_path = get_storage_path(config)
        project_dir = create_project_folder(topic, storage_path)

        # 重构参考图 prompt 文本并保存
        ref_prompts = _build_ref_prompts(visual_setting)
        download_ref_images(project_dir, ref_urls, ref_prompts)
        download_shot_images(project_dir, shots, image_urls)

        # 保存 JSON + README
        save_json({"shots": shots}, os.path.join(project_dir, "storyboard.json"))
        save_json(visual_setting, os.path.join(project_dir, "visual_setting.json"))
        save_project_readme(project_dir, topic, style, shots)

        project_id = os.path.basename(project_dir)
        total_tokens = sum(len(s.get("image_prompt", "")) for s in shots)
        add_history_record(project_id, topic, style, len(shots), len(image_urls) + len(ref_urls), total_tokens)
        logger.info(f"阶段4完成: 保存到 {project_dir}")

        yield _sse("progress", json.dumps({
            "stage": 4, "text": f"分镜图片生成完成！已保存到 {project_dir}", "percent": 100, "done": True
        }, ensure_ascii=False))

    return Response(generate(), mimetype="text/event-stream")


def _build_ref_prompts(visual_setting: dict) -> dict:
    """根据 visual_setting 重构参考图生成 prompt 文本"""
    vs = visual_setting
    return {
        "char_front": f"Character reference sheet, front view portrait against plain light gray background.\n{vs.get('characters', '')}\nStudio lighting, neutral expression.\n{vs.get('art_style', '')}",
        "char_full": f"Character reference sheet, full body standing pose against plain light gray background.\n{vs.get('characters', '')}\nFull outfit shown clearly.\n{vs.get('art_style', '')}",
        "scene_main": f"ABSOLUTELY NO PEOPLE. Empty location reference image.\n{vs.get('core_scenes', '')}\n{vs.get('art_style', '')}\nColor: {vs.get('color_palette', '')}\nLighting: {vs.get('lighting', '')}",
    }


# ============================================================
# API: 转换提示词格式
# ============================================================

@app.route("/api/convert-prompt", methods=["POST"])
def api_convert_prompt():
    data = request.get_json(silent=True) or {}
    prompt = data.get("image_prompt", "")
    model = data.get("model", "通用模板")
    return jsonify({"converted_prompt": format_prompt_for_video_model(prompt, model)})


# ============================================================
# API: 历史记录
# ============================================================

@app.route("/api/history", methods=["GET"])
def api_history(): return jsonify(get_history())

@app.route("/api/history/<project_id>", methods=["GET"])
def api_history_project(project_id):
    storage_path = get_storage_path()
    project_dir = os.path.join(storage_path, project_id)
    data = load_json(os.path.join(project_dir, "storyboard.json"))
    vs = load_json(os.path.join(project_dir, "visual_setting.json"))
    shots = data.get("shots", [])
    for s in shots:
        lp = s.get("local_image_path", "")
        if lp and os.path.exists(lp):
            s["image_url"] = "/api/local-image/" + project_id + "/" + os.path.basename(lp)
    return jsonify({"storyboard": data, "visual_setting": vs})

@app.route("/api/local-image/<project_id>/<filename>")
def api_local_image(project_id, filename):
    return send_from_directory(os.path.join(get_storage_path(), project_id), filename)


# ============================================================
# API: 重生成（支持 custom_prompt）
# ============================================================

@app.route("/api/regenerate-ref", methods=["POST"])
def api_regenerate_ref():
    data = request.get_json(silent=True) or {}
    ref_name = data.get("ref_name", "")
    visual_setting = data.get("visual_setting", {})
    custom_prompt = data.get("custom_prompt", "").strip()

    fns = {"char_front": generate_char_portrait, "char_full": generate_char_fullbody, "scene_main": generate_scene_reference}
    if ref_name not in fns:
        return jsonify({"error": f"无效类型: {ref_name}"}), 400
    try:
        url = fns[ref_name](visual_setting, custom_prompt=custom_prompt)
        return jsonify({"ref_name": ref_name, "image_url": url})
    except Exception as e:
        return jsonify({"ref_name": ref_name, "error": str(e)}), 500


@app.route("/api/regenerate-shot", methods=["POST"])
def api_regenerate_shot():
    data = request.get_json(silent=True) or {}
    shot = data.get("shot", {})
    visual_setting = data.get("visual_setting", {})
    ref_urls = data.get("ref_urls", {})
    if not shot:
        return jsonify({"error": "缺少分镜数据"}), 400
    try:
        url = regenerate_single_shot(shot, visual_setting, ref_urls)
        return jsonify({"shot_id": shot.get("shot_id"), "image_url": url, "regenerated": True})
    except Exception as e:
        return jsonify({"shot_id": shot.get("shot_id"), "error": str(e)}), 500


# ============================================================
# 启动
# ============================================================

if __name__ == "__main__":
    import webbrowser
    port = int(os.environ.get("PORT", 8765))
    debug_mode = os.environ.get("FLASK_DEBUG", "0") == "1"
    logger.info(f"服务启动, 端口 {port}, debug={debug_mode}")
    if not debug_mode:
        print(f"Storyboard AI: http://localhost:{port}")
    webbrowser.open(f"http://localhost:{port}")
    app.run(host="127.0.0.1", port=port, debug=debug_mode, threaded=True)
