import SwiftUI
@preconcurrency import MarkdownUI

// MARK: - 自定义文档主题(适配 MarkdownUI 2.4 API)

@MainActor
private func buildTheme() -> Theme {
    Theme()
        .text {
            FontSize(16)
            FontFamily(.custom("PingFang SC"))
            ForegroundColor(.primary)
        }
        .heading1 { config in
            config.label
                .font(.title)
                .fontWeight(.bold)
        }
        .heading2 { config in
            config.label
                .font(.title2)
                .fontWeight(.semibold)
        }
        .heading3 { config in
            config.label
                .font(.title3)
                .fontWeight(.medium)
        }
        .heading4 { config in
            config.label
                .font(.headline)
        }
        .heading5 { config in
            config.label
                .font(.subheadline)
        }
        .heading6 { config in
            config.label
                .font(.subheadline)
        }
        .paragraph { config in
            config.label
                .fixedSize(horizontal: false, vertical: true)
                .relativeLineSpacing(.em(0.35))
                .markdownMargin(top: .zero, bottom: .em(0.8))
        }
        .codeBlock { config in
            ScrollView(.horizontal) {
                config.label
                    .fixedSize(horizontal: false, vertical: true)
                    .relativePadding(.leading, length: .rem(1))
                    .relativePadding(.trailing, length: .rem(1))
                    .relativePadding(.vertical, length: .rem(0.75))
                    .markdownTextStyle {
                        FontFamilyVariant(.monospaced)
                        FontSize(.em(0.9))
                    }
            }
            .markdownMargin(top: .zero, bottom: .em(0.8))
        }
        .blockquote { config in
            config.label
                .relativePadding(.leading, length: .em(1.5))
                .relativePadding(.trailing, length: .em(0.5))
                .relativePadding(.vertical, length: .em(0.25))
                .markdownTextStyle {
                    FontStyle(.italic)
                }
        }
        .table { config in
            config.label
                .fixedSize(horizontal: false, vertical: true)
                .markdownMargin(top: .zero, bottom: .em(0.8))
        }
        .tableCell { config in
            config.label
                .markdownTextStyle {
                    if config.row == 0 {
                        FontWeight(.semibold)
                    }
                }
                .fixedSize(horizontal: false, vertical: true)
                .relativePadding(.horizontal, length: .em(0.7))
                .relativePadding(.vertical, length: .em(0.35))
        }
        .link {
            ForegroundColor(.blue)
        }
}

@MainActor
extension Theme {
    /// 专为中文文档阅读优化的自定义主题
    static let customDoc: Theme = buildTheme()
}
