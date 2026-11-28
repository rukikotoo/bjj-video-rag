# 🥋 BJJ Video RAG Toolkit — 200-Hour Instructional Local Knowledge Base

> Turn 200+ hours of long-form Brazilian Jiu-Jitsu (BJJ) video instructionals into a **33 MB local bilingual RAG dictionary** with **exact-second video deep links** — zero 100 GB video hoarding, zero cloud ASR bills.

[English](#english-overview) | [简体中文](#简体中文说明)

---

## 简体中文说明

### 为什么做这个项目？

像 John Danaher《Enter The System》这类顶级巴西柔术教学，单套往往 8–12 小时、全套超过 **200 小时**：
- **不可能当连续剧从头刷到尾**：没有对应实战卡点硬看 10 小时微操细节，两天就忘，还会导致实战选择瘫痪。
- **把视频全下载到本地极占硬盘**：200 小时视频动辄 100+ GB。
- **真正高效的学习方式是「当字典查」**：道馆实战被某种防守卡住 → 10 秒查出大师原话与核心原理 → **直接点击精确到秒的视频直链**看那 3 分钟示范动作！

### 核心特性

- **极简空间占用（实测 199.4 小时 / 164 集 / 8,448 切片 → 仅 33.1 MB）**：采用滚动缓冲流水线，仅拉取纯音频（本地临时上限 ≤ 8 个文件 / ~500 MB），本地 GPU（`faster-whisper-small`, RTX 4060 实测 ~24–30× 倍速）转录后**实时写入 SQLite FTS5 数据库并立刻删除音频**，硬盘零视频囤积。
- **中英双语柔术检索**：内置巴西柔术中英专业术语同义词扩展（如搜 `达斯绞` 自动扩展匹配 `darce / inverted kata-gatame`；搜 `骑乘位 棘轮` 精准命中 `mount + ratchet`），支持纯中文直接检索英文原稿。
- **精确到秒的视频直链**：每条检索结果自动生成带时间戳的跳转链接（如 `...?p=20&t=3084`），点开即跳到对应示范那一秒。
- **隐私与版权友好架构（可查不露源）**：
  - 公开仓库**仅包含开源代码、术语表与工具链，不包含任何版权课程原始逐字稿或 `.db` 文件**；
  - 内置只读 **Web 搜索界面 & 限流 API**（`app.py`）：默认以 SQLite 只读模式挂载、开启单 IP 限流并仅返回精简上下文摘要 + 时间戳链接，方便你把私有数据库安全托管在云端（如 Hugging Face Spaces / Cloudflare D1）供他人查询而不泄露原始数据库。
- **附赠工具**：
  - B站自动双语字幕浏览器扩展（`extension/bili_bjj_subtitles/`）
  - 完整巴西柔术学习路线图（`docs/roadmap.md`）

### 系统架构

```mermaid
flowchart LR
    V["长视频源 (B站 / 本地音频)"] -->|"仅拉取纯音频 (≤8文件缓冲)"| DL["kb_audio_dl.py"]
    DL -->|"RTX GPU 25x 实时转录"| ASR["kb_audio_asr.py (faster-whisper)"]
    ASR -->|"立刻删除临时音频"| DEL["0 GB 视频残留"]
    ASR -->|"~95s 语义切片入库"| DB[("SQLite FTS5<br/>danaher_kb.db (33.1MB)")]
    DB --> CLI["命令行检索 (kb_tool.py)"]
    DB --> WEB["只读限流 Web 搜索 UI (app.py)"]
    DB --> AI["AI Agent / LLM 问答 + 秒级视频直链"]
```

### 快速上手

#### 1. 安装依赖（需本机已有 Python 3.10+ 与 FFmpeg）
```bash
pip install -r requirements.txt
```

#### 2. 检索本地知识库（CLI）
```bash
# 查看库内课程与时长统计
python scripts/kb_tool.py stats

# 中英双语检索（自动返回精确到秒的视频直链）
python scripts/kb_tool.py search "骑乘位 十字固 棘轮" --top 5
python scripts/kb_tool.py search "侧控 逃脱 虾行" --top 5
```

#### 3. 启动本地 Web 搜索界面
```bash
# 默认读取 ./kb/danaher_kb.db，也可通过环境变量指定路径
# Windows PowerShell:
$env:BJJ_KB_PATH="d:\bjj\kb\danaher_kb.db"
python app.py
# 打开浏览器访问 http://127.0.0.1:5050
```

#### 4. 用自己的视频构建知识库
```bash
# 1) 查看任意 B站视频/合集分 P 信息
python scripts/bili_info.py <BVID>

# 2) 配置 scripts/fetch_manifest.py 中的 BVID 列表并生成清单
python scripts/fetch_manifest.py

# 3) 双终端并行启动「纯音频滚动下载」+「本地 GPU 转录实时入库」
python scripts/kb_audio_dl.py
python scripts/kb_audio_asr.py
```

---

## English Overview

**BJJ Video RAG Toolkit** converts ~200 hours of long-form grappling / BJJ instructional videos into a lightweight **33 MB SQLite FTS5 searchable knowledge base** (benchmarked: 21 courses / 164 episodes / 199.4 hours / 8,448 chunks) with exact-second timestamp deep links.

- **Zero video hoarding**: Rolling-buffer audio-only downloader + local CUDA `faster-whisper` transcription (~25× realtime on an RTX 4060) → live SQLite FTS5 ingestion → instant audio deletion.
- **Bilingual EN/ZH BJJ Search**: Built-in BJJ terminology synonym expansion lets you query in Chinese or English across English transcripts.
- **Safe Read-Only Web UI & Rate-Limited API (`app.py`)**: Opens SQLite in read-only mode, applies per-IP rate limiting, and returns concise snippets + timestamp links without exposing full raw transcripts.

---

## Disclaimer / 版权声明

This repository contains **only open-source software tools, schemas, and study methodology**. It does **not** host, distribute, or include any copyrighted video files, audio tracks, or third-party instructional transcripts. Please use this toolkit strictly with legally obtained media and personal study notes.

## License

MIT License
