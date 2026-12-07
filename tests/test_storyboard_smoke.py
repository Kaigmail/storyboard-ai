import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

import app as storyboard
import logger
import storage


class StoryboardSmokeTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.addCleanup(patch.stopall)
        patch.dict(os.environ, {"DASHSCOPE_API_KEY": ""}).start()
        patch.object(storage, "get_config_path", return_value=str(self.root / "config.json")).start()
        patch.object(logger, "_get_log_path", return_value=str(self.root / "app.log")).start()
        self.client = storyboard.app.test_client()

    def config(self, remember=False):
        return self.client.post("/api/config", json={
            "api_key": "test-only-placeholder", "storage_path": str(self.root),
            "remember": remember,
        })

    def test_settings_and_session_only_key(self):
        self.assertIn("API Key", self.client.get("/").get_data(as_text=True))
        self.assertEqual(self.config(remember=True).status_code, 200)
        self.assertIn("api_key", storage.load_config())
        self.assertEqual(self.config().status_code, 200)
        self.assertNotIn("api_key", storage.load_config())
        config = self.client.get("/api/config").get_json()
        self.assertTrue(config["has_key"])
        self.assertNotIn("key_preview", config)
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertIn("确认", self.client.get("/").get_data(as_text=True))

    def test_storyboard_and_history(self):
        self.config()
        shot = {"shot_id": 1, "image_prompt": "A lighthouse in fog"}
        url = "https://example.invalid/fixture.png"
        args = {"topic": "灯塔", "script": "雾中亮起一盏灯", "style": "都市"}
        with patch.multiple(storyboard,
                            call_llm_raw=lambda **_: {"shots": [shot]},
                            generate_visual_setting=lambda **_: {"characters": "无人"},
                            generate_char_portrait=lambda _: url,
                            generate_char_fullbody=lambda _: url,
                            generate_scene_reference=lambda _: url):
            response = self.client.get("/api/generate-stream", query_string=args)
            self.assertEqual(response.mimetype, "text/event-stream")
            body = response.get_data(as_text=True)
        self.assertIn("event: result", body)
        self.assertIn("event: visual_setting", body)
        self.assertEqual(body.count("event: ref_image_ready"), 3)
        self.assertIn("event: refs_complete", body)

        def fake_download(_url, destination):
            Path(destination).write_bytes(b"synthetic image fixture")
            return True

        with patch.object(storyboard, "generate_storyboard_group", return_value=[url]), \
             patch.object(storage, "download_image", side_effect=fake_download):
            response = self.client.post("/api/generate-images", json={
                "topic": args["topic"], "shots": [shot],
                "visual_setting": {"characters": "无人"}, "ref_urls": {"char_front": url},
            })
            body = response.get_data(as_text=True)
        self.assertIn("event: image_ready", body)
        self.assertIn('"done": true', body)
        project_id = self.client.get("/api/history").get_json()[0]["id"]
        history = self.client.get(f"/api/history/{project_id}").get_json()
        local_image = history["storyboard"]["shots"][0]["image_url"]
        response = self.client.get(local_image)
        try:
            self.assertEqual(response.data, b"synthetic image fixture")
        finally:
            response.close()
        self.assertTrue((self.root / project_id / "README.txt").is_file())
        self.assertTrue((self.root / project_id / "ref_char_front_prompt.txt").is_file())

    def test_invalid_requests(self):
        self.assertIn("event: errormsg", self.client.get("/api/generate-stream").get_data(as_text=True))
        self.assertIn("event: errormsg", self.client.post("/api/generate-images", json={}).get_data(as_text=True))

    def test_provider_timeout_ends_stream(self):
        self.config()
        release = Event()
        args = {"topic": "Synthetic", "script": "Synthetic test"}
        try:
            with patch.object(storyboard, "LLM_TIMEOUT_SECONDS", .03), \
                 patch.object(storyboard, "LLM_HEARTBEAT_SECONDS", .01), \
                 patch.object(storyboard, "call_llm_raw", side_effect=lambda **_: release.wait(1)):
                body = self.client.get("/api/generate-stream", query_string=args).get_data(as_text=True)
            self.assertIn("event: errormsg", body)
            self.assertIn("超时", body)
            self.assertNotIn("event: result", body)
            self.assertIn("[ERROR] 阶段1文字分镜生成超时", (self.root / "app.log").read_text(encoding="utf-8"))
        finally:
            release.set()


    def test_visual_settings_failure_stops_stream_and_logs(self):
        self.config()
        args = {"topic": "Synthetic", "script": "Synthetic test"}
        with patch.object(storyboard, "call_llm_raw", return_value={"shots": [{"shot_id": 1}]}), \
             patch.object(storyboard, "generate_visual_setting", side_effect=RuntimeError("fixture")):
            body = self.client.get("/api/generate-stream", query_string=args).get_data(as_text=True)
        self.assertIn("event: errormsg", body)
        self.assertNotIn("event: visual_setting", body)
        self.assertIn("[ERROR] 阶段2视觉设定失败: RuntimeError", (self.root / "app.log").read_text(encoding="utf-8"))
