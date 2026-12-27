# 🎵 Browser Media Capture & Music Importer

<p align="center">
  <b>网页媒体安全捕获 & macOS Apple Music 自动导入工具集</b>
</p>

---

## 📖 简介

**Browser Media Capture** 是一个专为 macOS 用户打造的媒体自动化采集与本地音乐库同步工具。

当你遇到“浏览器里在线播放，但没有方便的下载按钮”的音频或视频时，本工具可以协助你从网页请求中捕获媒体流并安全下载（控制台日志会自动遮盖 Token 和私密 Cookie 等敏感信息）。

同时，针对音频资源，它提供了强大的 **macOS Music.app 智能同步** 功能：一键将音频导入 Apple Music，自动设置歌名、歌手、专辑信息，智能嵌入高清封面图片、同步写入歌词文本，并将其标记为“喜爱歌曲”（Favorited）。

---

## ✨ 核心特性

- 🛡️ **安全下载隐私保护**：在命令行与运行日志中自动隐藏 Access Token、CSRF 密钥、校验签名等敏感参数，防止分享日志时泄露个人账号隐私。
- 🎵 **Apple Music 深度集成**：使用 macOS 原生 AppleScript 与 Music.app 交互，导入后即刻在资料库中可见。
- ❤️ **自动收藏（Favorited）**：导入后自动将歌曲添加到 Music.app 的“喜爱歌曲”（Favorites）歌单中。
- 🖼️ **自动内嵌封面**：配合 `ffmpeg`，自动将网络/本地专辑封面图真正嵌入到 ID3 / MP4 标签中，即使通过 iCloud 音乐资料库多端同步，iPhone / iPad 端也能正常显示封面。
- 📝 **歌词自动清洗与写入**：支持 LRC 及纯文本歌词，默认自动去除 LRC 时间戳（如 `[00:12.34]`），在 Music 歌词面板展现清爽的阅读体验。
- 🔄 **智能幂等更新**：若之前已导入过同名歌曲，重新运行脚本不会重复生成多份音频文件，而是直接在已有曲目上更新封面与歌词等元数据。

---

## 🛠️ 环境要求

- **操作系统**：仅支持 **macOS**（音频导入功能依赖 AppleScript 与 macOS 原生 Music.app）。
- **Python 版本**：Python 3.8 或更高版本（**零第三方依赖**，纯 Python 标准库编写）。
- **推荐工具**：**FFmpeg**（强烈推荐安装，用于完美的音频元数据与封面内嵌）。
  ```bash
  brew install ffmpeg
  ```

---

## 📁 目录结构

```text
.
├── scripts/
│   ├── download_media_url.py         # 媒体资源安全下载脚本
│   └── import_to_music_favorites.py  # Music.app 自动导入与元数据注入脚本
├── SKILL.md                          # 供 AI 智能体（如 Antigravity / Claude）使用的 Skill 指引规范
├── README.md                         # 本新手指南
└── LICENSE                           # MIT 开源许可证
```

---

## 🚀 快速上手新手指南

全流程分为简单的 **3 个步骤**：

```text
[浏览器播放] ──(1. 复制链接)──> [脱敏下载] ──(2. 本地文件)──> [导入 Music.app]
```

### 第一步：获取播放请求 URL

1. 在浏览器（Chrome / Edge / Safari）中打开包含音频的页面。
2. 按快捷键 `F12` 或 `Option + Command + I` 打开**开发者工具 (DevTools)**。
3. 切换至 **网络 (Network)** 标签页，在筛选框中输入 `media`、`.mp3` 或 `.m4a`。
4. 刷新页面并点击播放，在列表中找到音频传输对应的网络请求。
5. 右键选择 **复制链接地址 (Copy link address)**。

---

### 第二步：下载媒体文件到本地

运行 `scripts/download_media_url.py` 脚本：

```bash
python3 scripts/download_media_url.py \
  "https://media.example.com/audio/track.mp3?token=abcdef123" \
  --output-dir "~/Downloads" \
  --filename "The Chainsmokers - See You Again.mp3"
```

> 💡 **小贴士**：控制台输出的日志会自动将 `token=abcdef123` 替换为 `token=<redacted>`，极大程度保证安全性！

**防盗链网站处理**：如果遇到某些限制 Referer 的平台，加入 `--referer` 参数即可：
```bash
python3 scripts/download_media_url.py \
  "https://media.example.com/audio/track.mp3" \
  --output-dir "~/Downloads" \
  --filename "Song.mp3" \
  --referer "https://music.example.com/song/123"
```

---

### 第三步：导入 Music.app 并标记喜爱

运行 `scripts/import_to_music_favorites.py` 脚本：

```bash
python3 scripts/import_to_music_favorites.py \
  --file "~/Downloads/The Chainsmokers - See You Again.mp3" \
  --title "See You Again" \
  --artist "The Chainsmokers / ILLENIUM / Carlie Hanson" \
  --album "See You Again" \
  --artwork-url "https://p2.music.126.net/aud9qRgh-7l2i5h7FMMPbQ==/109951168692120848.jpg" \
  --lyrics-url "https://music.163.com/api/song/lyric?id=2056399805"
```

#### 参数详解

| 参数 | 说明 | 是否必填 |
| :--- | :--- | :--- |
| `--file` | 本地音频文件路径 | **是** |
| `--title` | 歌曲名称 | **是** |
| `--artist` | 歌手/艺术家名称 | **是** |
| `--album` | 专辑名称 | 否 |
| `--artwork-file` | 本地封面图文件路径（如 `.jpg` / `.png`） | 否 |
| `--artwork-url` | 网络封面图地址（自动下载并嵌入） | 否 |
| `--lyrics-file` | 本地 LRC / 文本歌词文件路径 | 否 |
| `--lyrics-url` | 网络歌词 URL | 否 |
| `--no-favorite` | 若加上此参数，将取消自动标记为“喜爱” | 否 |

---

## ❓ 常见问题与技巧 (FAQ)

<details>
<summary><b>1. 为什么导入后的歌曲在 Music 中显示为 "Unknown Artist"？</b></summary>
<br>
这是由于早期导入时未设置歌曲元数据标签导致。在运行 <code>import_to_music_favorites.py</code> 时，务必指定 <code>--title</code> 与 <code>--artist</code> 参数。脚本会自动修正已有歌曲的元数据。
</details>

<details>
<summary><b>2. 歌词时间戳（如 [00:12.34]）会被保留吗？</b></summary>
<br>
默认情况下，脚本会自动过滤掉 LRC 时间戳（<code>--strip-lrc-timestamps</code>），以确保在 Music.app 的歌词面板中获得干净整洁的阅读效果。如果你想强制保留时间戳，可以加上 <code>--keep-lrc-timestamps</code> 参数。
</details>

<details>
<summary><b>3. 封面图在 iPhone / iPad 端同步后不显示？</b></summary>
<br>
如果仅使用 AppleScript 附加封面，有时候 iCloud 音乐资料库无法正确推送到其他设备。强烈建议在 Mac 上通过 Homebrew 安装 <code>ffmpeg</code>（<code>brew install ffmpeg</code>）。本脚本检测到 <code>ffmpeg</code> 后，会自动将封面真正写入音频文件的二进制 ID3 Header 中，这样就能完美同步到 iPhone/iPad 端。
</details>

---

## 📄 开源协议

本项目采用 [MIT License](LICENSE) 开源。
