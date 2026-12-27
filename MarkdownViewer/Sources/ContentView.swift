import SwiftUI
@preconcurrency import MarkdownUI

struct ContentView: View {
    let document: MarkdownDocument
    let fileURL: URL?

    /// 只在文档确定时扫描一次,避免每次 body 求值重复扫描
    private var isRich: Bool {
        if case .rich = ContentScanner.scan(document.content) { return true }
        return false
    }

    @State private var webViewLoading = true

    var body: some View {
        // 用 if/else 而非 Group{switch}:确保 .plain 分支不会实例化 WebViewRenderer,
        // 避免纯文本文档白白拉起一个 WKWebView(WebContent 进程)
        if isRich {
            richBody
        } else {
            plainBody
        }
    }

    private var plainBody: some View {
        ScrollView(.vertical) {
            Markdown(document.content)
                .markdownTheme(.customDoc)
                .markdownImageProvider(LocalImageProvider(fileURL: fileURL))
                .padding(.horizontal, 48)
                .padding(.vertical, 32)
                .frame(maxWidth: 800)
                .frame(maxWidth: .infinity)
        }
        .background(Color(nsColor: .textBackgroundColor))
    }

    private var richBody: some View {
        ZStack {
            WebViewRenderer(markdown: document.content, isLoading: $webViewLoading)

            if webViewLoading {
                VStack(spacing: 12) {
                    ProgressView().scaleEffect(0.8)
                    Text("正在渲染…")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
                .frame(width: 120, height: 80)
                .background(
                    RoundedRectangle(cornerRadius: 12)
                        .fill(.regularMaterial)
                )
            }
        }
    }
}

// MARK: - 相对路径图片 Provider

struct LocalImageProvider: ImageProvider {
    let fileURL: URL?

    func makeImage(url: URL?) -> some View {
        guard let url = url else {
            return AnyView(EmptyView())
        }

        if url.isFileURL || url.scheme != nil {
            return AnyView(asyncImage(from: url))
        }

        if let baseURL = fileURL?.deletingLastPathComponent() {
            let resolvedURL = baseURL.appendingPathComponent(url.relativePath)
            if FileManager.default.fileExists(atPath: resolvedURL.path) {
                return AnyView(asyncImage(from: resolvedURL))
            }
        }

        return AnyView(EmptyView())
    }

    private func asyncImage(from url: URL) -> some View {
        AsyncImage(url: url) { phase in
            switch phase {
            case .success(let image):
                image
                    .resizable()
                    .aspectRatio(contentMode: .fit)
                    .clipShape(RoundedRectangle(cornerRadius: 8))
            case .failure:
                placeholderImage
            case .empty:
                ProgressView()
                    .frame(height: 80)
            @unknown default:
                placeholderImage
            }
        }
    }

    private var placeholderImage: some View {
        HStack {
            Spacer()
            VStack(spacing: 8) {
                Image(systemName: "photo")
                    .font(.title2)
                    .foregroundStyle(.tertiary)
                Text("图片加载失败")
                    .font(.caption)
                    .foregroundStyle(.tertiary)
            }
            .padding(.vertical, 32)
            Spacer()
        }
        .background(
            RoundedRectangle(cornerRadius: 8)
                .fill(Color(nsColor: .controlBackgroundColor))
        )
    }
}
