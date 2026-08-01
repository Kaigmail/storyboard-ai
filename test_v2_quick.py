# -*- coding: utf-8 -*-
"""快速验证 V2 图片生成链路"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ["DASHSCOPE_API_KEY"] = "sk-ws-H.ELDIIEP.ZF3H.MEYCIQCUNA-MLft0rL5PfJ9-XjFycArOoIprvmG8RoGJf6XbzQIhALNAinQdK_fnIoY8nZqXIULLEErizcRLKgGcH8UizvKl"

from image_gen import (
    generate_visual_setting,
    generate_char_portrait,
    generate_char_fullbody,
    generate_scene_reference,
)

topic = "雨夜重逢"
script = "大雨倾盆的夜晚，李明站在咖啡馆门口躲雨。透过玻璃窗，看到了三年未见的前女友小雨。"
style = "悬疑"
shots = [
    {"shot_id": 1, "visual_description": "雨夜街头全景", "shot_type": "全景固定", "image_prompt": "rainy street..."},
    {"shot_id": 2, "visual_description": "透过雨水玻璃窗看到小雨", "shot_type": "近景缓推", "image_prompt": "through window..."},
    {"shot_id": 3, "visual_description": "李明侧脸犹豫表情", "shot_type": "特写固定", "image_prompt": "close up face..."},
]

print("=== 1. 生成统一视觉设定 ===")
vs = generate_visual_setting(topic, script, style, shots=shots)
print(f"  角色: {vs['characters'][:60]}...")
print(f"  场景: {vs['core_scenes'][:60]}...")

print("\n=== 2. 生成角色正面参考图 ===")
url = generate_char_portrait(vs)
print(f"  URL: {url[:60]}..." if url else "  FAILED")

print("\n=== 3. 生成角色全身参考图 ===")
url2 = generate_char_fullbody(vs)
print(f"  URL: {url2[:60]}..." if url2 else "  FAILED")

print("\n=== 4. 生成场景参考图 ===")
url3 = generate_scene_reference(vs)
print(f"  URL: {url3[:60]}..." if url3 else "  FAILED")

print("\n=== V2 图片链路验证完成 ===")
