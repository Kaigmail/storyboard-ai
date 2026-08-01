# -*- coding: utf-8 -*-
"""
AI短剧分镜生成器 - Flask Web 应用 (V2)
SSE 4阶段: 文字分镜 → 视觉设定 → 参考图 → 组图分镜
Wan2.7 同步返回，无需轮询
"""
import os
import sys
import json
import time
import traceback
import threading
from queue import Queue
from flask import Flask, render_template, request, jsonify, Response
from dotenv import load_dotenv

load_dotenv()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from prompt import call_llm_raw, get_style_guide_text
from image_gen import (
    generate_visual_setting,
    generate_char_portrait,
    generate_char_fullbody,
    generate_scene_reference,
    generate_storyboard_group,
    regenerate_single_shot,
)

app = Flask(__name__)
VALID_TIERS = ["quick", "standard", "full"]


def _sse(event: str, data: str) -> str:
    return f"event: {event}\ndata: {data}\n\n"


def _validate(topic, script, shot_tier):
    if not topic: return "请填写短剧主题"
    if not script: return "请填写剧本内容"
    if shot_tier not in VALID_TIERS: return f"无效的分镜数量: {shot_tier}"
    return None


# ============================================================
# 路由
# ============================================================

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/generate", methods=["POST"])
def api_generate():
    data = request.get_json(silent=True)
    if not data:
        return jsonify({"error": "请求体为空"}), 400
    topic = data.get("topic", "").strip()
    script = data.get("script", "").strip()
    shot_tier = data.get("shot_tier", "standard").strip()
    style = data.get("style", "都市").strip()
    custom_style = data.get("custom_style", "").strip()
    error = _validate(topic, script, shot_tier)
    if error:
        return jsonify({"error": error}), 400
    try:
        result = call_llm_raw(
            topic=topic, script=script, shot_tier=shot_tier,
            style=style, custom_style=custom_style,
        )
        return jsonify(result)
    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route("/api/generate-stream")
def api_generate_stream():
    """SSE 流式 API V2 —— 4阶段全面同步"""
    topic = request.args.get("topic", "").strip()
    script = request.args.get("script", "").strip()
    shot_tier = request.args.get("shot_tier", "standard").strip()
    style = request.args.get("style", "都市").strip()
    custom_style = request.args.get("custom_style", "").strip()

    error = _validate(topic, script, shot_tier)
    if error:
        def err_stream():
            yield _sse("errormsg", error)
        return Response(err_stream(), mimetype="text/event-stream")

    def generate():
        # === 阶段1: 文字分镜 ===
        yield _sse("progress", json.dumps({
            "stage": 1, "text": "正在生成文字分镜...", "percent": 5
        }, ensure_ascii=False))

        llm_result_queue = Queue()
        llm_error = []

        def llm_worker():
            try:
                llm_result_queue.put(call_llm_raw(
                    topic=topic, script=script, shot_tier=shot_tier,
                    style=style, custom_style=custom_style,
                ))
            except Exception as e:
                llm_error.append(e)

        thread = threading.Thread(target=llm_worker, daemon=True)
        thread.start()

        hb = 0
        while thread.is_alive() and hb < 120:
            time.sleep(2)
            hb += 2
            pct = min(5 + int(hb / 120 * 15), 20)
            yield _sse("progress", json.dumps({
                "stage": 1, "text": f"大模型正在分析剧本... ({hb}秒)", "percent": pct
            }, ensure_ascii=False))

        if llm_error:
            yield _sse("errormsg", str(llm_error[0]))
            return

        storyboard_result = llm_result_queue.get()
        shots = storyboard_result["shots"]
        style_guide_text = get_style_guide_text(style)

        yield _sse("result", json.dumps(storyboard_result, ensure_ascii=False))
        yield _sse("progress", json.dumps({
            "stage": 1, "text": f"文字分镜完成，共 {len(shots)} 镜", "percent": 25, "done": True
        }, ensure_ascii=False))

        # === 阶段2: 统一视觉设定 ===
        yield _sse("progress", json.dumps({
            "stage": 2, "text": "正在生成统一视觉设定...", "percent": 28
        }, ensure_ascii=False))

        try:
            visual_setting = generate_visual_setting(
                topic=topic, script=script, style=style,
                custom_style=custom_style, shots=shots,
                style_guide_text=style_guide_text,
            )
        except Exception as e:
            yield _sse("errormsg", f"视觉设定生成失败: {e}")
            return

        yield _sse("visual_setting", json.dumps(visual_setting, ensure_ascii=False))
        yield _sse("progress", json.dumps({
            "stage": 2, "text": "统一视觉设定完成", "percent": 35, "done": True
        }, ensure_ascii=False))

        # === 阶段3: 参考图生成（3张串行，逐个推送） ===
        ref_urls = {}
        ref_specs = [
            ("char_front", "角色正面参考图", generate_char_portrait),
            ("char_full", "角色全身参考图", generate_char_fullbody),
            ("scene_main", "核心场景参考图", generate_scene_reference),
        ]

        for i, (ref_name, label, gen_fn) in enumerate(ref_specs):
            pct = 38 + i * 6
            yield _sse("progress", json.dumps({
                "stage": 3, "text": f"正在生成{label}...", "percent": pct
            }, ensure_ascii=False))

            try:
                url = gen_fn(visual_setting)
                ref_urls[ref_name] = url
                yield _sse("ref_image_ready", json.dumps({
                    "ref_name": ref_name, "image_url": url
                }, ensure_ascii=False))
            except Exception as e:
                yield _sse("ref_image_failed", json.dumps({
                    "ref_name": ref_name, "error": str(e)
                }, ensure_ascii=False))

        yield _sse("progress", json.dumps({
            "stage": 3, "text": f"参考图生成完成 ({len(ref_urls)}/3)",
            "percent": 55, "done": True
        }, ensure_ascii=False))

        # === 阶段4: 分镜组图生成 ===
        yield _sse("progress", json.dumps({
            "stage": 4, "text": "正在生成分镜组图...", "percent": 58
        }, ensure_ascii=False))

        try:
            image_urls = generate_storyboard_group(
                shots=shots, visual_setting=visual_setting,
                ref_urls=ref_urls, shot_tier=shot_tier,
            )
        except Exception as e:
            yield _sse("errormsg", f"组图生成失败: {e}")
            return

        for i, url in enumerate(image_urls):
            if i < len(shots):
                yield _sse("image_ready", json.dumps({
                    "shot_id": shots[i]["shot_id"], "image_url": url
                }, ensure_ascii=False))

        yield _sse("progress", json.dumps({
            "stage": 4, "text": "全部分镜图片生成完成！", "percent": 100, "done": True
        }, ensure_ascii=False))

    return Response(generate(), mimetype="text/event-stream")


# ============================================================
# 重生成端点（同步，直接返回）
# ============================================================

@app.route("/api/regenerate-ref", methods=["POST"])
def api_regenerate_ref():
    """重新生成单张参考图，返回 JSON"""
    data = request.get_json(silent=True) or {}
    ref_name = data.get("ref_name", "")
    visual_setting = data.get("visual_setting", {})

    gen_fns = {
        "char_front": generate_char_portrait,
        "char_full": generate_char_fullbody,
        "scene_main": generate_scene_reference,
    }
    if ref_name not in gen_fns:
        return jsonify({"error": f"无效的参考图类型: {ref_name}"}), 400

    try:
        url = gen_fns[ref_name](visual_setting)
        return jsonify({"ref_name": ref_name, "image_url": url})
    except Exception as e:
        return jsonify({"ref_name": ref_name, "error": str(e)}), 500


@app.route("/api/regenerate-shot", methods=["POST"])
def api_regenerate_shot():
    """重新生成单张分镜图，返回 JSON"""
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
    port = int(os.environ.get("PORT", 8765))
    print(f"Storyboard AI V2: http://localhost:{port}")
    app.run(host="0.0.0.0", port=port, debug=True, threaded=True)
