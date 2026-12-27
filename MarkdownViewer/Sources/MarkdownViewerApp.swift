import SwiftUI

@main
struct MarkdownViewerApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) var appDelegate

    var body: some Scene {
        DocumentGroup(viewing: MarkdownDocument.self) { file in
            ContentView(document: file.document, fileURL: file.fileURL)
        }
        .defaultSize(width: 800, height: 1200)
        .windowStyle(.titleBar)
        .windowToolbarStyle(.unified)
        // 关闭场景恢复:作为查看器,启动时只显示用户当前打开的文档,
        // 不自动重开上次会话的文档窗口(否则会额外拉起 WebContent 进程、徒增内存)
        .restorationBehavior(.disabled)
        .commands {
            CommandGroup(replacing: .appInfo) {
                Button("关于 MarkdownViewer") {
                    NSApp.orderFrontStandardAboutPanel(options: [
                        NSApplication.AboutPanelOptionKey.applicationName: "MarkdownViewer"
                    ])
                }
            }
        }
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    override init() {
        super.init()
        // 关闭 Cocoa 自动持久化(Application Persistence):
        // 作为查看器,启动时不应自动恢复上次会话的文档窗口。
        // 该机制独立于 SwiftUI 的 restorationBehavior,需在启动早期用代码关闭,
        // 否则会额外重开旧文档窗口、多拉起一个 WebContent 进程、徒增内存。
        UserDefaults.standard.register(defaults: ["ApplePersistenceIgnoreState": true])
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        // 确保不被自动关闭
        NSApp.windows.forEach { window in
            window.tabbingMode = .disallowed
        }
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        false
    }
}
