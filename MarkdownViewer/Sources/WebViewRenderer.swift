import SwiftUI
import WebKit

// MARK: - WebView HTML 渲染器

struct WebViewRenderer: NSViewRepresentable {
    let markdown: String
    @Binding var isLoading: Bool

    func makeNSView(context: Context) -> WKWebView {
        let config = WKWebViewConfiguration()
        config.preferences.setValue(true, forKey: "developerExtrasEnabled")

        // 注册渲染完成回调:页面 JS 调用 window.webkit.messageHandlers.renderDone.postMessage()
        let handler = RenderMessageHandler()
        handler.coordinator = context.coordinator
        config.userContentController.add(handler, name: "renderDone")

        let webView = WKWebView(frame: .zero, configuration: config)
        webView.navigationDelegate = context.coordinator
        context.coordinator.webView = webView

        context.coordinator.lastLoadedMarkdown = markdown
        loadContent(into: webView)

        return webView
    }

    func updateNSView(_ webView: WKWebView, context: Context) {
        // 只有内容真正变化时才重新加载,避免 loading 状态循环
        guard markdown != context.coordinator.lastLoadedMarkdown else { return }
        context.coordinator.lastLoadedMarkdown = markdown

        loadContent(into: webView)
    }

    /// 把生成的 HTML 写入可写的 Caches 目录(bundle 只读不可写),
    /// 并从同目录加载本地 vendor JS,使 <script src="vendor/..."> 离线可用、加载更快、更省内存
    private func loadContent(into webView: WKWebView) {
        let html = buildHTML(from: markdown, isDark: effectiveAppearanceIsDark(webView))

        guard let renderDir = WebViewRenderer.ensureRenderDirectory() else {
            // 兜底:无法准备本地资源时退回内联加载(至少显示文本)
            webView.loadHTMLString(html, baseURL: nil)
            return
        }

        let htmlURL = renderDir.appendingPathComponent("render.html")
        do {
            try html.write(to: htmlURL, atomically: true, encoding: .utf8)
            webView.loadFileURL(htmlURL, allowingReadAccessTo: renderDir)
        } catch {
            webView.loadHTMLString(html, baseURL: nil)
        }
    }

    /// 准备渲染工作目录:在 Caches 下创建 MarkdownViewer/render,并把 bundle 里的
    /// vendor JS 同步过去(按文件大小判断,已存在且大小一致则跳过,避免每次拷贝)
    private static func ensureRenderDirectory() -> URL? {
        let fm = FileManager.default
        guard let caches = fm.urls(for: .cachesDirectory, in: .userDomainMask).first,
              let bundleVendor = Bundle.main.url(forResource: "vendor", withExtension: nil)
        else { return nil }

        let renderDir = caches.appendingPathComponent("MarkdownViewer/render", isDirectory: true)
        let vendorDst = renderDir.appendingPathComponent("vendor", isDirectory: true)

        do {
            try fm.createDirectory(at: vendorDst, withIntermediateDirectories: true)

            let jsFiles = (try? fm.contentsOfDirectory(at: bundleVendor,
                                                        includingPropertiesForKeys: [.fileSizeKey])) ?? []
            for src in jsFiles where src.pathExtension == "js" {
                let dst = vendorDst.appendingPathComponent(src.lastPathComponent)
                // 已存在且大小相同则跳过拷贝
                let srcSize = (try? src.resourceValues(forKeys: [.fileSizeKey]).fileSize) ?? -1
                let dstSize = (try? dst.resourceValues(forKeys: [.fileSizeKey]).fileSize) ?? -2
                if srcSize != dstSize {
                    try? fm.removeItem(at: dst)
                    try fm.copyItem(at: src, to: dst)
                }
            }
            return renderDir
        } catch {
            return nil
        }
    }

    func makeCoordinator() -> Coordinator {
        Coordinator(isLoading: $isLoading)
    }

    // MARK: - 检测深色模式

    private func effectiveAppearanceIsDark(_ webView: WKWebView) -> Bool {
        if let view = webView.window?.contentView {
            return view.effectiveAppearance.name == .darkAqua
                || view.effectiveAppearance.name == .vibrantDark
        }
        return NSApp.effectiveAppearance.name == .darkAqua
            || NSApp.effectiveAppearance.name == .vibrantDark
    }

    // MARK: - 构建完整 HTML

    private func buildHTML(from markdown: String, isDark: Bool) -> String {
        let themeCSS = isDark ? darkThemeCSS : lightThemeCSS
        let bodyHTML = MarkdownToHTMLConverter.convert(markdown)

        return """
        <!DOCTYPE html>
        <html lang="zh-CN">
        <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <style>
        \(commonCSS)
        \(themeCSS)
        </style>
        <script>
        window.MathJax = {
          tex: {
            inlineMath: [['$', '$'], ['\\\\(', '\\\\)']],
            displayMath: [['$$', '$$'], ['\\\\[', '\\\\]']],
            processEscapes: true
          },
          options: { ignoreHtmlClass: 'no-mathjax' }
        };
        </script>
        <script id="MathJax-script" async src="vendor/tex-svg.js">
        </script>
        <script src="vendor/mermaid.min.js">
        </script>
        <script>
        // 渲染完成后通知 Swift 隐藏 loading(取代固定延迟)
        function notifyRenderDone() {
          try {
            window.webkit.messageHandlers.renderDone.postMessage(true);
          } catch (e) {}
        }

        // cmark 把 ```mermaid 输出为 <pre><code class="language-mermaid">,
        // 需转换为 Mermaid 识别的 <div class="mermaid">,并用 textContent 取回被转义的原文
        document.addEventListener('DOMContentLoaded', function () {
          var mermaidDone = Promise.resolve();

          if (typeof mermaid !== 'undefined') {
            mermaid.initialize({ startOnLoad: false, theme: '\(isDark ? "dark" : "default")' });

            var blocks = document.querySelectorAll('pre > code.language-mermaid');
            for (var i = 0; i < blocks.length; i++) {
              var code = blocks[i];
              var div = document.createElement('div');
              div.className = 'mermaid';
              div.textContent = code.textContent;
              var pre = code.parentNode;
              pre.parentNode.replaceChild(div, pre);
            }
            if (blocks.length > 0) {
              try {
                mermaidDone = mermaid.run({ querySelector: '.mermaid' });
              } catch (e) {
                console.error('Mermaid render error:', e);
              }
            }
          }

          // MathJax 异步加载,等其 startup 完成;无 MathJax 时直接 resolve
          var mathDone = (window.MathJax && window.MathJax.startup && window.MathJax.startup.promise)
            ? window.MathJax.startup.promise
            : Promise.resolve();

          Promise.all([mermaidDone, mathDone]).then(notifyRenderDone).catch(notifyRenderDone);
        });
        </script>
        </head>
        <body>
        \(bodyHTML)
        </body>
        </html>
        """
    }

    // MARK: - CSS

    private let commonCSS = """
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: "PingFang SC", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      font-size: 16px;
      line-height: 1.75;
      padding: 32px 48px;
      max-width: 800px;
      margin: 0 auto;
    }
    h1 { font-size: 2em; font-weight: 700; margin-top: 1.5em; margin-bottom: 0.5em; }
    h2 { font-size: 1.5em; font-weight: 600; margin-top: 1.5em; margin-bottom: 0.5em; }
    h3 { font-size: 1.17em; font-weight: 600; margin-top: 1.2em; margin-bottom: 0.4em; }
    h4 { font-size: 1em; font-weight: 600; margin-top: 1.1em; margin-bottom: 0.3em; }
    h5, h6 { font-size: 0.9em; font-weight: 600; margin-top: 1em; margin-bottom: 0.3em; }
    p { margin-bottom: 0.8em; line-height: 1.75; }
    a { color: #2563eb; text-decoration: none; }
    a:hover { text-decoration: underline; }
    blockquote {
      border-left: 3px solid #d1d5db;
      padding-left: 1em;
      margin: 0.8em 0;
      font-style: italic;
    }
    pre {
      border-radius: 6px;
      padding: 12px 16px;
      overflow-x: auto;
      margin: 0.8em 0;
      font-family: "SF Mono", "Menlo", "Monaco", monospace;
      font-size: 0.9em;
      line-height: 1.5;
    }
    code {
      font-family: "SF Mono", "Menlo", "Monaco", monospace;
      font-size: 0.9em;
    }
    :not(pre) > code {
      border-radius: 3px;
      padding: 1px 4px;
    }
    table {
      border-collapse: collapse;
      width: 100%;
      margin: 0.8em 0;
    }
    th, td {
      border: 1px solid;
      padding: 6px 12px;
      text-align: left;
    }
    th { font-weight: 600; }
    ul, ol { padding-left: 1.5em; margin-bottom: 0.8em; }
    li { margin-bottom: 0.2em; }
    img { max-width: 100%; border-radius: 6px; }
    hr { border: none; border-top: 1px solid; margin: 2em 0; }
    .task-list-item { list-style: none; margin-left: -1.5em; }
    .task-list-item input { margin-right: 0.5em; }
    .mermaid { margin: 1em 0; text-align: center; background: transparent; }
    .mermaid svg { max-width: 100%; height: auto; }
    """

    private let lightThemeCSS = """
    body { color: #1f2937; background-color: #ffffff; }
    a { color: #2563eb; }
    blockquote { border-left-color: #d1d5db; color: #4b5563; }
    pre { background-color: #f3f4f6; color: #1f2937; }
    :not(pre) > code { background-color: #f3f4f6; color: #1f2937; }
    th, td { border-color: #d1d5db; }
    th { background-color: #f9fafb; }
    hr { border-top-color: #e5e7eb; }
    """

    private let darkThemeCSS = """
    body { color: #e5e7eb; background-color: #1e1e1e; }
    a { color: #60a5fa; }
    blockquote { border-left-color: #4b5563; color: #9ca3af; }
    pre { background-color: #2d2d2d; color: #e5e7eb; }
    :not(pre) > code { background-color: #2d2d2d; color: #e5e7eb; }
    th, td { border-color: #4b5563; }
    th { background-color: #2d2d2d; }
    hr { border-top-color: #374151; }
    """

    // MARK: - Coordinator

    class Coordinator: NSObject, WKNavigationDelegate {
        @Binding var isLoading: Bool
        weak var webView: WKWebView?

        /// 记录上次已加载的 markdown,避免 updateNSView 中的重复加载触发 loading 循环
        var lastLoadedMarkdown: String?

        /// 超时兜底:本地加载很快,5 秒足够;防止某文档渲染异常时 loading 卡住
        private var timeoutWorkItem: DispatchWorkItem?

        init(isLoading: Binding<Bool>) {
            self._isLoading = isLoading
        }

        func webView(_ webView: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) {
            timeoutWorkItem?.cancel()
            let workItem = DispatchWorkItem { [weak self] in
                self?.setLoading(false)
            }
            timeoutWorkItem = workItem
            DispatchQueue.main.asyncAfter(deadline: .now() + 5, execute: workItem)

            setLoading(true)
        }

        func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
            // 等待页面 JS 通过 message handler 主动通知渲染完成(见 buildHTML 中的 renderDone)。
            // 若页面无脚本(纯文本走不到这里)或未触发,由 5 秒兜底兜住。
        }

        func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
            timeoutWorkItem?.cancel()
            timeoutWorkItem = nil
            setLoading(false)
        }

        /// 由页面 JS 渲染完成时调用
        func finishLoading() {
            timeoutWorkItem?.cancel()
            timeoutWorkItem = nil
            setLoading(false)
        }

        private func setLoading(_ value: Bool) {
            DispatchQueue.main.async {
                self.isLoading = value
            }
        }
    }

    // MARK: - JS 渲染完成回调

    /// 接收页面渲染完成的通知,精确隐藏 loading(取代固定延迟)
    final class RenderMessageHandler: NSObject, WKScriptMessageHandler {
        weak var coordinator: Coordinator?
        func userContentController(_ controller: WKUserContentController,
                                   didReceive message: WKScriptMessage) {
            coordinator?.finishLoading()
        }
    }
}

// MARK: - Markdown → HTML 转换(基于 cmark-gfm)

import cmark_gfm
import cmark_gfm_extensions

struct MarkdownToHTMLConverter {
    /// GFM 扩展只需注册一次(线程安全的全局注册)
    private static let registerOnce: Void = {
        cmark_gfm_core_extensions_ensure_registered()
    }()

    static func convert(_ markdown: String) -> String {
        _ = registerOnce

        let options = CMARK_OPT_DEFAULT

        guard let parser = cmark_parser_new(options) else {
            return "<p>转换失败</p>"
        }
        defer { cmark_parser_free(parser) }

        // 挂载 GFM 扩展:表格、删除线、自动链接、任务列表
        for name in ["table", "strikethrough", "autolink", "tasklist"] {
            if let ext = cmark_find_syntax_extension(name) {
                cmark_parser_attach_syntax_extension(parser, ext)
            }
        }

        cmark_parser_feed(parser, markdown, markdown.utf8.count)
        guard let document = cmark_parser_finish(parser) else {
            return "<p>转换失败</p>"
        }
        defer { cmark_node_free(document) }

        let extensions = cmark_parser_get_syntax_extensions(parser)
        guard let html = cmark_render_html(document, options, extensions) else {
            return "<p>转换失败</p>"
        }
        defer { free(html) }
        return String(cString: html)
    }
}
