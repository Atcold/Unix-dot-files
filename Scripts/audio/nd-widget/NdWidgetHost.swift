import AppKit
import Foundation
import WidgetKit

// Minimal host app for NdWidgetExtension.
// Run normally once to let macOS register the embedded WidgetKit extension.
// Run with --reload to refresh timelines from nd.py and exit.
let args = CommandLine.arguments
if args.contains("--reload") {
    WidgetCenter.shared.reloadTimelines(ofKind: "NdNowPlayingWidget")
    RunLoop.current.run(until: Date().addingTimeInterval(0.3))
    exit(0)
}

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
WidgetCenter.shared.reloadTimelines(ofKind: "NdNowPlayingWidget")

let alert = NSAlert()
alert.messageText = "nd Widget Registered"
alert.informativeText = "Swipe from the right edge to open Notification Center, click Edit Widgets, and add nd."
alert.addButton(withTitle: "OK")
alert.runModal()
