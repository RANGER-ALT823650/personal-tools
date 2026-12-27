# 🛠️ MarkdownViewer — 极致轻量省内存的 macOS Markdown 查看器

[![macOS](https://img.shields.io/badge/macOS-15.0%2B-blue.svg)](https://apple.com)
[![Swift](https://img.shields.io/badge/Swift-6.0-orange.svg)](https://swift.org)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

**MarkdownViewer** 是一款专为 macOS 打造的高性能、极致轻量级的 Markdown 预览工具。

在传统的 Markdown 查看器中，大多采用全量 WebView（如 Electron 或 WKWebView）来渲染所有文档，这会导致打开一个简单的纯文本文档也会强制拉起数百兆内存的 WebKit 渲染引擎。**MarkdownViewer 独创双引擎按需路由架构**，让日常 90% 的普通文档运行在极低开销的原生 View 下，做到真正的轻量、低噪与省电。

---

## ✨ 核心特点 (Core Features)

### 1. ⚡️ 极致轻量省内存（Smart Dual-Engine Architecture）
- **原生 Native 引擎优先**：对常规 Markdown 文本、代码块、列表、表格等，直接使用 100% 原生 SwiftUI (`swift-markdown-ui`) 渲染，**完全零 WebKit / WebContent 进程开销**。
- **富文本按需唤醒**：内置轻量级 `ContentScanner` 语法扫描器，仅在检测到复杂 LaTeX 数学公式（`$...$` / `$$...$$`）或 Mermaid 流程图（` ```mermaid `）时，才会动态切换至 WebView 进行增强渲染。

### 2. 🚀 启动与会话优化
- **关闭状态恢复（Persistence Disable）**：禁用系统默认的会话恢复机制，避免启动时静默重开旧文档而额外驻留后台进程。
- **离线与高性能资源加载**：WebView 渲染所需静态脚本（KaTeX / Mermaid）全部离线化并写入本地 Caches 缓存目录，无需联网，即开即呈现。

### 3. 🎨 完美视觉体验
- **原生暗黑模式**：自动无缝适配 macOS Light / Dark 主题外观。
- **中文排版优化**：针对中文行高、段落间距与字体族（PingFang SC / SF Pro）进行了深度视效微调。

---

## 📊 真实内存占用实测报告 (Memory Usage Benchmark)

我们在 macOS 环境下使用真实编译产物对 **基础 Native View 模式** 与 **WebView 模式** 进行了 Resident Set Size (RSS) 物理内存实测对比，结果如下：

| 渲染模式 | 触发场景 | 主进程内存 (RSS) | WebContent 进程内存 (WebKit) | 总物理内存占用 | 内存省电效益 |
| :--- | :--- | :---: | :---: | :---: | :---: |
| 🟢 **基础 Native View 模式** | 普通 Markdown 文本、代码、表格 | **~105 MB** | **0 MB (未启动 WebKit)** | **~105 MB** | **基准（省内存 ~60%）** |
| 🔵 **WebView 引擎模式** | 包含 LaTeX 公式 / Mermaid 图表 | ~107 MB | ~151 MB | **~258 MB** | 完整功能支持 |

> 💡 **测试结论**：
> 在 90% 以上的日常 Markdown 阅读场景中，MarkdownViewer 可为你**节省约 153.8 MB (降低 59.4%)** 的物理内存开销，并显著降低 CPU 占用与电池消耗！

---

## 🚀 新手快速上手 (Getting Started)

### 1. 软件要求
- **操作系统**：macOS 15.0 或更高版本
- **开发工具**：Xcode 16.0+

### 2. 获取代码与编译
如果你是开发者，可以通过 Xcode 轻松编译本项目：

```bash
# 1. 克隆本仓库
git clone https://github.com/RANGER-ALT823650/MarkdownViewer.git
cd MarkdownViewer

# 2. 用 Xcode 打开项目
open MarkdownViewer.xcodeproj
```

在 Xcode 中选择 `MarkdownViewer` Scheme，按下 `Cmd + R` 即可编译并运行！

### 3. 设置为默认 Markdown 查看器
1. 编译生成 `MarkdownViewer.app` 后，将其拖入 `/Applications`（应用程序）文件夹。
2. 在任意 `.md` 文件上右键点击 -> 选择 **显示简介** (Get Info)。
3. 在“打开方式”中选择 **MarkdownViewer**，并点击 **全部更改...**。

---

## 🛠️ 项目架构与技术栈 (Tech Stack)

```
Sources/
├── MarkdownViewerApp.swift   # 应用入口与 App/Session 内存保护策略
├── ContentView.swift           # 双引擎智能路由视图 (Native vs WebView)
├── ContentScanner.swift        # AST/语法轻量级前置扫描器
├── WebViewRenderer.swift       # WKWebView 桥接与 KaTeX / Mermaid 本地渲染引擎
├── Theme.swift                 # 原生 SwiftUI 视觉主题定义
└── MarkdownDocument.swift      # Swift Package / UTType 文档模型
```

- **GUI 框架**：SwiftUI (macOS Native)
- **纯文本 Markdown 渲染器**：[swift-markdown-ui](https://github.com/gonzalezreal/swift-markdown-ui)
- **GFM 标准解析引擎**：[cmark-gfm](https://github.com/swiftlang/swift-cmark)
- **富文本脚本**：KaTeX (LaTeX 公式) + Mermaid.js (流程图/时序图)

---

## 📄 开源协议 (License)

本项目基于 [MIT License](LICENSE) 开源。欢迎提交 PR 和 Issue！
