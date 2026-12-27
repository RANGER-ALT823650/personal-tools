# personal-tools

个人效率工具、浏览器扩展、AI Agent 辅助脚本与 Web 交互实验合集（Monorepo）。

## 项目目录

### AI 与对话导出工具
| 目录 | 简介 | 技术栈 |
| :--- | :--- | :--- |
| [`colab-qwen4`](./colab-qwen4) | Google Colab 一键私有加密 SSH 隧道启动 `Qwen4-35B-A3B` 及本地终端对话 / 零明文手记分析工具 | Shell / Python |
| [`AI-chat-history-export`](./AI-chat-history-export) | Chrome / Edge / Safari 浏览器扩展：导出 ChatGPT、Claude、Gemini、Grok、DeepSeek、豆包对话为 Markdown | JavaScript |
| [`opencode-chat-exporter`](./opencode-chat-exporter) | OpenCode AI 编程助手对话历史导出工具（Markdown / 纯文本 / JSON） | Python |
| [`opencode-watch-notify`](./opencode-watch-notify) | OpenCode / MiMoCode 任务完成后经 macOS 提醒事项同步到 Apple Watch 震动通知 | JavaScript / Shell |
| [`readable-maintainable-code`](./readable-maintainable-code) | 面向 AI 编程助手的可读可维护代码注释规范 Skill | Markdown / Swift |

### 桌面与日常效率工具
| 目录 | 简介 | 技术栈 |
| :--- | :--- | :--- |
| [`MarkdownViewer`](./MarkdownViewer) | 极致轻量、低内存占用的原生 macOS Markdown 查看器 | Swift / SwiftUI |
| [`Campus-Real-Run`](./Campus-Real-Run) | 交互式 iOS 操场 GPS 路线模拟回放（随机速度与抖动、参数持久化、临时 GPX 自动清理） | Python |
| [`browser-media-capture`](./browser-media-capture) | 网页媒体安全捕获与 macOS Apple Music 自动导入工具集 | Python |
| [`mooc-edge-grader-extension`](./mooc-edge-grader-extension) | 中国大学 MOOC 多模态视觉大模型自动互评辅助扩展 | JavaScript |
| [`realtime-whiteboard`](./realtime-whiteboard) | 本地 Excalidraw 实时白板与脚本增量绘图工具 | React / Vite / Node |

### 视觉与配色小工具
| 目录 | 简介 | 技术栈 |
| :--- | :--- | :--- |
| [`gesture-particle-lab`](./gesture-particle-lab) | 仅靠浏览器与摄像头即可用双手手势控制的 3D 粒子宇宙 | JavaScript / Three.js |
| [`ios26-rainbow-wallpaper-colors`](./ios26-rainbow-wallpaper-colors) | 提取专辑封面/图片主色调并映射到 iOS 彩虹壁纸调色板 | Python |

---

> 每个子目录保留各自独立的 `README.md` 与说明文档，按需进入对应目录即可使用。
