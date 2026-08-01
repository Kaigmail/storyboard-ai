# -*- coding: utf-8 -*-
"""
AI短剧分镜生成器 - Flask Web 应用 (V2.1)
+ Key 管理 + 本地存储 + 历史浏览 + 视频模型转换
"""
import os
import sys
import json
import time
import traceback
import threading
from queue import Queue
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
    load_json, save_json,
)

app = Flask(__name__)
VALID_TIERS = ["quick", "standard", "full"]


def _sse(event: str, data: str) -> str:
    return f"event: {event}\ndata: {data}\n\n"


# ============================================================
# 路由
# ============================================================

@app.route("/")
def index():
    config = load_config()
    # 如果没配置 Key 且没勾选记住 → 跳转设置页
    if not config.get("api_key"):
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
        "has_key": bool(config.get("api_key")),
        "remember": config.get("remember", False),
        "storage_path": config.get("storage_path", ""),
        "key_preview": (config.get("api_key", "")[:15] + "..." if config.get("api_key") else ""),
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

    # 无论是否"记住"，当前会话都必须能用 Key
    if config.get("api_key"):
        os.environ["DASHSCOPE_API_KEY"] = config["api_key"]

    if config.get("remember"):
        save_config(config)
    else:
        # 不记住：仅当前会话有效，不写文件。但确保旧文件不残留
        cpath = get_config_path()
        if os.path.exists(cpath):
            saved = load_config()
            saved.pop("api_key", None)
            saved["remember"] = False
            save_config(saved)

    return jsonify({"ok": True})


# ============================================================
# API: 生成（SSE + 本地保存）
# ============================================================

@app.route("/api/generate-stream")
def api_generate_stream():
    topic = request.args.get("topic", "").strip()
    script = request.args.get("script", "").strip()
    shot_tier = request.args.get("shot_tier", "standard").strip()
    style = request.args.get("style", "都市").strip()
    custom_style = request.args.get("custom_style", "").strip()

    if not topic:
        return Response(_sse("errormsg", "请填写短剧主题"), mimetype="text/event-stream")
    if not script:
        return Response(_sse("errormsg", "请填写剧本内容"), mimetype="text/event-stream")

    # 确保 Key 已设置
    config = load_config()
    api_key = config.get("api_key") or os.getenv("DASHSCOPE_API_KEY")
    if not api_key:
        return Response(_sse("errormsg", "请先设置 API Key"), mimetype="text/event-stream")
    os.environ["DASHSCOPE_API_KEY"] = api_key

    def generate():
        # === 阶段1: 文字分镜 ===
        yield _sse("progress", json.dumps({"stage": 1, "text": "正在生成文字分镜...", "percent": 5}, ensure_ascii=False))

        llm_queue = Queue()
        llm_err = []

        def worker():
            try:
                llm_queue.put(call_llm_raw(
                    topic=topic, script=script, shot_tier=shot_tier,
                    style=style, custom_style=custom_style,
                ))
            except Exception as e:
                llm_err.append(e)

        t = threading.Thread(target=worker, daemon=True)
        t.start()
        hb = 0
        while t.is_alive() and hb < 120:
            time.sleep(2); hb += 2
            yield _sse("progress", json.dumps({
                "stage": 1, "text": f"大模型正在分析剧本... ({hb}秒)",
                "percent": min(5 + int(hb / 120 * 15), 20)
            }, ensure_ascii=False))
        if llm_err:
            yield _sse("errormsg", str(llm_err[0])); return

        storyboard = llm_queue.get()
        shots = storyboard["shots"]
        yield _sse("result", json.dumps(storyboard, ensure_ascii=False))
        yield _sse("progress", json.dumps({
            "stage": 1, "text": f"文字分镜完成，共 {len(shots)} 镜", "percent": 25, "done": True
        }, ensure_ascii=False))

        # === 阶段2: 视觉设定 ===
        yield _sse("progress", json.dumps({"stage": 2, "text": "生成统一视觉设定...", "percent": 28}, ensure_ascii=False))
        try:
            vs = generate_visual_setting(
                topic=topic, script=script, style=style,
                custom_style=custom_style, shots=shots,
                style_guide_text=get_style_guide_text(style),
            )
        except Exception as e:
            yield _sse("errormsg", f"视觉设定失败: {e}"); return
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
            yield _sse("progress", json.dumps({
                "stage": 3, "text": f"正在生成{label}参考图...", "percent": 38 + i * 6
            }, ensure_ascii=False))
            try:
                url = fn(vs)
                ref_urls[name] = url
                yield _sse("ref_image_ready", json.dumps({"ref_name": name, "image_url": url}, ensure_ascii=False))
            except Exception as e:
                yield _sse("ref_image_failed", json.dumps({"ref_name": name, "error": str(e)}, ensure_ascii=False))
        yield _sse("progress", json.dumps({
            "stage": 3, "text": f"参考图完成 ({len(ref_urls)}/3)", "percent": 55, "done": True
        }, ensure_ascii=False))

        # === 阶段4: 组图 ===
        yield _sse("progress", json.dumps({"stage": 4, "text": "生成分镜组图...", "percent": 58}, ensure_ascii=False))
        try:
            image_urls = generate_storyboard_group(shots=shots, visual_setting=vs, ref_urls=ref_urls, shot_tier=shot_tier)
        except Exception as e:
            yield _sse("errormsg", f"组图失败: {e}"); return

        for i, url in enumerate(image_urls):
            if i < len(shots):
                yield _sse("image_ready", json.dumps({"shot_id": shots[i]["shot_id"], "image_url": url}, ensure_ascii=False))

        # === 本地保存 ===
        storage_path = get_storage_path(config)
        project_dir = create_project_folder(topic, storage_path)
        project_id = os.path.basename(project_dir)

        save_project(project_dir, storyboard, vs, ref_urls)
        ref_local = download_ref_images(project_dir, ref_urls)
        shots = download_shot_images(project_dir, shots, image_urls)
        save_json(storyboard, os.path.join(project_dir, "storyboard.json"))

        # 统计下载失败
        failed_refs = len(ref_urls) - len(ref_local)
        failed_shots = sum(1 for s in shots if not s.get("local_image_path"))
        failed_total = failed_refs + failed_shots

        total_tokens = storyboard.get("usage", {}).get("completion_tokens", 0)
        add_history_record(project_id, topic, style, len(shots), len(image_urls) + len(ref_urls), total_tokens)

        save_msg = f"全部完成！已保存到 {project_dir}"
        if failed_total > 0:
            save_msg += f" （注意：{failed_total} 张图片下载失败，可稍后在历史记录中重试）"
            yield _sse("download_warning", json.dumps({
                "failed_refs": failed_refs, "failed_shots": failed_shots,
                "project_id": project_id,
            }, ensure_ascii=False))

        yield _sse("progress", json.dumps({
            "stage": 4, "text": save_msg, "percent": 100, "done": True
        }, ensure_ascii=False))
        yield _sse("saved", json.dumps({"project_dir": project_dir, "project_id": project_id}, ensure_ascii=False))

    return Response(generate(), mimetype="text/event-stream")


# ============================================================
# API: 转换提示词格式
# ============================================================

@app.route("/api/convert-prompt", methods=["POST"])
def api_convert_prompt():
    data = request.get_json(silent=True) or {}
    prompt = data.get("image_prompt", "")
    model = data.get("model", "通用模板")
    converted = format_prompt_for_video_model(prompt, model)
    return jsonify({"converted_prompt": converted})


# ============================================================
# API: 历史记录
# ============================================================

@app.route("/api/history", methods=["GET"])
def api_history():
    return jsonify(get_history())


@app.route("/api/history/<project_id>", methods=["GET"])
def api_history_project(project_id):
    storage_path = get_storage_path()
    project_dir = os.path.join(storage_path, project_id)
    data = load_json(os.path.join(project_dir, "storyboard.json"))
    vs = load_json(os.path.join(project_dir, "visual_setting.json"))

    # 把本地图片路径映射为可访问 URL
    shots = data.get("shots", [])
    for s in shots:
        lp = s.get("local_image_path", "")
        if lp and os.path.exists(lp):
            s["image_url"] = "/api/local-image/" + project_id + "/" + os.path.basename(lp)

    return jsonify({"storyboard": data, "visual_setting": vs})


@app.route("/api/local-image/<project_id>/<filename>")
def api_local_image(project_id, filename):
    storage_path = get_storage_path()
    project_dir = os.path.join(storage_path, project_id)
    return send_from_directory(project_dir, filename)


# ============================================================
# API: 重生成
# ============================================================

@app.route("/api/regenerate-ref", methods=["POST"])
def api_regenerate_ref():
    data = request.get_json(silent=True) or {}
    ref_name = data.get("ref_name", "")
    visual_setting = data.get("visual_setting", {})
    fns = {"char_front": generate_char_portrait, "char_full": generate_char_fullbody, "scene_main": generate_scene_reference}
    if ref_name not in fns:
        return jsonify({"error": f"无效类型: {ref_name}"}), 400
    try:
        url = fns[ref_name](visual_setting)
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
    if not debug_mode:
        print(f"Storyboard AI: http://localhost:{port}")
    webbrowser.open(f"http://localhost:{port}")
    app.run(host="0.0.0.0", port=port, debug=debug_mode, threaded=True)
