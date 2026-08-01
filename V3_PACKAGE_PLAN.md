# V3 开发计划：打包桌面 EXE + 本地资产保存

> **日期**：2026-08-01
> **目标**：打包为独立桌面应用（可分享），支持朋友输入自己的 API Key，生成内容本地持久化保存

---

## 一、架构变更

### 当前

```
python3 app.py → 浏览器访问 localhost:8765 → 调用 Kai 的百炼 API
```

### V3 目标

```
双击 storyboard-ai.exe
  → 自动启动内置 Flask 服务
  → 自动打开浏览器到 localhost:8765
  → 首次使用提示输入 API Key（或从配置文件读取）
  → 生成的图片下载到本地 assets/ 目录
  → 每次生成的提示词 + 图片路径存入 JSON 记录
```

---

## 二、功能 1：API Key 独立化

### 设计

| 场景 | 行为 |
|------|------|
| 首次启动 | 弹出设置窗口：输入 API Key + 选择存储路径 + **勾选"记住"** |
| "记住"已勾选 | Key 和路径存入 `config.json`，下次启动直接进主界面 |
| "记住"未勾选 | 关闭程序后 Key 不保存，下次打开重新输入 |
| 修改 Key | 主界面右上角 ⚙ → 弹出设置框，可改 Key + 路径 + 勾选状态 |

### 技术实现

```
app.py 启动时:
  1. 读取 %APPDATA%/storyboard-ai/config.json
  2. 如果 key 为空 → 返回设置页面（settings.html）
  3. 如果 key 存在 → 返回主页面（index.html）
  4. 提供 POST /api/save-key 端点保存 Key
```

### 前端新增

- **设置页**（`settings.html`）：API Key 输入框 + 存储路径选择 + "记住我"复选框 + 保存按钮
- **主界面右上角**：⚙ 图标，点击弹出 Key 修改框

---

## 三、功能 2：图片与提示词本地保存

### 保存时机

每次生成流程中：

```
视觉设定生成完毕 → 存 visual_setting.json
参考图生成完毕   → 下载图片到本地 → 存 refs.json
分镜组图生成完毕 → 下载图片到本地 → 存 shots.json + 每张图片
```

### 存储路径

用户在设置页选择，存入 `config.json`：

```json
{
  "api_key": "sk-xxx",
  "storage_path": "D:\\我的分镜项目",
  "remember": true
}
```

默认路径：`%USERPROFILE%\Documents\storyboard-ai\`

### 存储结构

```
{storage_path}/
└── 2026-08-01_143052_雨夜重逢/    ← 每次生成一个文件夹
    ├── visual_setting.json        ← 统一视觉设定
    ├── storyboard.json            ← 文字分镜完整数据
    ├── refs.json                  ← 参考图元数据
    ├── ref_char_front.png         ← 角色正面参考图
    ├── ref_char_full.png          ← 角色全身参考图
    ├── ref_scene_main.png         ← 场景参考图
    ├── shot_01.png                ← 分镜图片
    ├── shot_02.png
    └── ...
```

### records.json（总索引，存在 storage_path 根目录）

```
{storage_path}/records.json

[
  {
    "id": "2026-08-01_143052_雨夜重逢",
    "project_dir": "2026-08-01_143052_雨夜重逢",
    "topic": "雨夜重逢",
    "style": "悬疑",
    "created_at": "2026-08-01T14:30:52",
    "shot_count": 4,
    "total_images": 7,
    "total_tokens": 8500
  }
]
```

### 技术实现

新增模块 `storage.py`：

```python
# storage.py

def init_storage():
    """创建 %APPDATA%/storyboard-ai/ 目录结构"""

def create_project(topic) -> str:
    """创建项目文件夹，返回文件夹名"""

def save_visual_setting(project_dir, visual_setting):
    """保存统一视觉设定 JSON"""

def save_storyboard(project_dir, storyboard_result):
    """保存文字分镜 JSON"""

def download_and_save_image(project_dir, filename, url):
    """从 OSS URL 下载图片，存到本地，返回本地路径"""

def append_record(project_id, metadata):
    """追加一条生成记录到 records.json"""

def get_records() -> list:
    """获取全部历史记录"""

def get_project(project_id) -> dict:
    """读取指定项目的完整数据"""
```

---

## 四、功能 3：历史记录浏览

主界面新增"历史记录"按钮，点击展开侧边栏：

```
┌─ 历史记录 ──────────────────────┐
│ 2026-08-01 14:30  雨夜重逢  4镜  │
│ 2026-08-01 12:15  外卖圣诞  6镜  │
│ ...                             │
└─────────────────────────────────┘
```

点击某条记录 → 加载该项目的 JSON + 本地图片 → 完整还原展示。

---

## 五、打包方案

### 工具：PyInstaller

```bash
pip install pyinstaller
pyinstaller --onefile --add-data "templates;templates" app.py
```

### 打包前准备

| # | 任务 |
|---|------|
| 1 | 从代码中移除所有硬编码的 API Key |
| 2 | 所有文件路径改用 `sys._MEIPASS`（PyInstaller 临时目录）兼容 |
| 3 | `%APPDATA%` 路径用 `os.environ["APPDATA"]` |
| 4 | 启动时自动打开浏览器 |
| 5 | 加 `--windowed` 参数隐藏命令行窗口 |

### 发布物

```bash
# 打包命令
pyinstaller --onefile \
    --name "storyboard-ai" \
    --add-data "templates;templates" \
    --hidden-import dashscope \
    --exclude-module matplotlib \
    --exclude-module numpy \
    --exclude-module pandas \
    --upx-dir upx \
    --windowed \
    app.py

# 预期输出
storyboard-ai.exe    ← 单文件，约 45-55MB（UPX 压缩后）
```

朋友拿到后双击运行，输入他的百炼 Key，勾选"记住"，就能生成。花他的钱。

---

## 六、文件改动清单

| # | 文件 | 改动 | 复杂度 |
|---|------|------|:--:|
| 1 | `storage.py` | **新建**：本地存储模块 | ⭐⭐⭐ |
| 2 | `app.py` | Key 管理 + 历史接口 + 打包兼容 | ⭐⭐⭐ |
| 3 | `templates/index.html` | 设置图标 + 历史侧边栏 + 图片改本地路径 | ⭐⭐ |
| 4 | `templates/settings.html` | **新建**：首次设置页面 | ⭐ |
| 5 | `image_gen.py` | 返回本地路径而非 OSS URL | ⭐ |
| 6 | `build.py` / `build.bat` | **新建**：打包脚本 | ⭐⭐ |
| 7 | `requirements.txt` | 加 `pyinstaller` | ⭐ |

---

## 七、实现顺序

| # | 任务 | 依赖 |
|---|------|------|
| 1 | `storage.py`：本地存储模块 | — |
| 2 | `app.py`：Key 管理 + 启动流程 + 历史接口 | 1 |
| 3 | `settings.html`：首次设置页 | 2 |
| 4 | `index.html`：设置图标 + 历史侧边栏 | 3 |
| 5 | `image_gen.py`：图片下载到本地 | 1 |
| 6 | `build.py` + PyInstaller 打包 | 2,4,5 |
| 7 | 端到端测试：EXE 双击 → 设置 Key → 生成 → 历史查看 | 6 |
