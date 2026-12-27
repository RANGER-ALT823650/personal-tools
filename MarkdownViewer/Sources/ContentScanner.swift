import Foundation

// MARK: - 检测结果

enum ContentMode: Equatable {
    /// 纯 Markdown,用 MarkdownUI 即可
    case plain
    /// 包含需要 WebView 渲染的内容(LaTeX 公式 / Mermaid 图表)
    case rich([RichFeature])
}

enum RichFeature: String {
    case blockMath     // $$...$$
    case inlineMath    // $...$
    case mermaid       // ```mermaid
}

// MARK: - 扫描器

struct ContentScanner {
    /// 检测 markdown 内容是否包含需要 WebView 渲染的特殊语法
    static func scan(_ content: String) -> ContentMode {
        // 1. 先提取所有围栏代码块,避免代码块内的 $ 或语言标识造成误判
        let codeBlocks = fencedCodeBlocks(from: content)
        let cleanContent = stripFencedCodeBlocks(from: content)

        var features: [RichFeature] = []

        // 2. 检测 Mermaid 代码块(从代码块语言标识检测)
        if codeBlocks.contains(where: { $0.language.lowercased() == "mermaid" }) {
            features.append(.mermaid)
        }

        // 3. 在去掉代码块后的内容中检测公式
        if cleanContent.contains("$$") {
            features.append(.blockMath)
        }
        if hasInlineMath(in: cleanContent) {
            features.append(.inlineMath)
        }

        if features.isEmpty {
            return .plain
        } else {
            return .rich(features)
        }
    }

    // MARK: - 私有检测方法

    /// 提取所有 ``` 代码块(仅返回其语言标识和代码)
    private static func fencedCodeBlocks(from content: String) -> [CodeBlock] {
        var blocks: [CodeBlock] = []
        let lines = content.components(separatedBy: "\n")
        var inBlock = false
        var currentLang = ""
        var currentLines: [String] = []

        for line in lines {
            if !inBlock {
                // 检测开头的 ```
                let trimmed = line.trimmingCharacters(in: .whitespaces)
                if trimmed.hasPrefix("```") {
                    inBlock = true
                    currentLang = String(trimmed.dropFirst(3)).trimmingCharacters(in: .whitespaces)
                    currentLines = []
                }
            } else {
                // 检测结尾的 ```
                let trimmed = line.trimmingCharacters(in: .whitespaces)
                if trimmed == "```" {
                    inBlock = false
                    blocks.append(CodeBlock(language: currentLang, code: currentLines.joined(separator: "\n")))
                } else {
                    currentLines.append(line)
                }
            }
        }

        return blocks
    }

    /// 去掉所有围栏代码块的内容,返回剩余文本(用于公式检测,避免代码块中的 $ 误判)
    private static func stripFencedCodeBlocks(from content: String) -> String {
        var result: [String] = []
        let lines = content.components(separatedBy: "\n")
        var inBlock = false

        for line in lines {
            if !inBlock {
                let trimmed = line.trimmingCharacters(in: .whitespaces)
                if trimmed.hasPrefix("```") {
                    inBlock = true
                    // 用空行替代代码块开始行
                    result.append("")
                } else {
                    result.append(line)
                }
            } else {
                let trimmed = line.trimmingCharacters(in: .whitespaces)
                if trimmed == "```" {
                    inBlock = false
                    // 用空行替代代码块结束行
                    result.append("")
                }
                // 代码块内容全部丢弃,用空行占位保持行号结构的完整性
            }
        }

        return result.joined(separator: "\n")
    }

    /// 检测行内公式 $...$(先去 $$,再看是否有 $...$ 配对)
    private static func hasInlineMath(in content: String) -> Bool {
        // 去掉 $$ 包围的块级公式,剩下的 $ 才可能是行内公式
        let withoutBlock = content.replacingOccurrences(of: "$$", with: "  ")
        let dollarCount = withoutBlock.filter { $0 == "$" }.count
        return dollarCount >= 2
    }
}

// MARK: - 辅助类型

private struct CodeBlock {
    let language: String
    let code: String
}
