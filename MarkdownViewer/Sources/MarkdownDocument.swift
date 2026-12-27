import SwiftUI
import UniformTypeIdentifiers

struct MarkdownDocument: FileDocument {
    var content: String
    /// 文件被谁引用打开(可能为空,比如用 Cmd+O 打开的面板)
    var fileURL: URL?

    static var readableContentTypes: [UTType] {
        [.plainText,
         UTType(filenameExtension: "md") ?? .plainText,
         UTType(filenameExtension: "markdown") ?? .plainText,
         UTType(filenameExtension: "mdown") ?? .plainText,
         UTType(filenameExtension: "mdwn") ?? .plainText,
         UTType(filenameExtension: "mkd") ?? .plainText]
    }

    init(content: String = "", fileURL: URL? = nil) {
        self.content = content
        self.fileURL = fileURL
    }

    init(configuration: ReadConfiguration) throws {
        guard let data = configuration.file.regularFileContents,
              let content = String(data: data, encoding: .utf8)
        else {
            throw CocoaError(.fileReadCorruptFile)
        }
        self.content = content
        self.fileURL = configuration.file.filename.flatMap { URL(fileURLWithPath: $0) }
    }

    func fileWrapper(configuration: WriteConfiguration) throws -> FileWrapper {
        // 只读查看器,不写回
        throw CocoaError(.fileWriteNoPermission)
    }
}
