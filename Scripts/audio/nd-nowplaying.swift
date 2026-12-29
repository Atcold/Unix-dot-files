// nd-nowplaying: publish nd's current track and cover art to macOS Now Playing.
// Reads JSON lines on stdin:
//   {"cmd":"set","title":"...","artist":"...","album":"...","duration":240,"position":0,"playing":true,"art":"/path/cover.jpg"}
//   {"cmd":"state","playing":false,"position":12.5}
//   {"cmd":"clear"}
import AppKit
import Foundation
import MediaPlayer

let app = NSApplication.shared
app.setActivationPolicy(.prohibited)

let center = MPNowPlayingInfoCenter.default()
let commands = MPRemoteCommandCenter.shared()
var currentInfo: [String: Any] = [:]

func emit(_ word: String) {
    print(word)
    fflush(stdout)
}

func configureRemoteCommands() {
    commands.playCommand.isEnabled = true
    commands.pauseCommand.isEnabled = true
    commands.togglePlayPauseCommand.isEnabled = true
    commands.nextTrackCommand.isEnabled = true
    commands.previousTrackCommand.isEnabled = true

    commands.playCommand.addTarget { _ in emit("play"); return .success }
    commands.pauseCommand.addTarget { _ in emit("pause"); return .success }
    commands.togglePlayPauseCommand.addTarget { _ in emit("toggle"); return .success }
    commands.nextTrackCommand.addTarget { _ in emit("next"); return .success }
    commands.previousTrackCommand.addTarget { _ in emit("prev"); return .success }
}

func loadArtwork(path: String) -> MPMediaItemArtwork? {
    guard !path.isEmpty, let image = NSImage(contentsOfFile: path) else { return nil }
    let size = image.size
    return MPMediaItemArtwork(boundsSize: size) { _ in image }
}

func handle(_ line: String) {
    guard let data = line.data(using: .utf8),
          let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
          let cmd = obj["cmd"] as? String else { return }

    switch cmd {
    case "set":
        var info: [String: Any] = [:]
        if let title = obj["title"] as? String { info[MPMediaItemPropertyTitle] = title }
        if let artist = obj["artist"] as? String { info[MPMediaItemPropertyArtist] = artist }
        if let album = obj["album"] as? String { info[MPMediaItemPropertyAlbumTitle] = album }
        if let dur = obj["duration"] as? Double { info[MPMediaItemPropertyPlaybackDuration] = dur }
        let pos = (obj["position"] as? Double) ?? 0.0
        let playing = (obj["playing"] as? Bool) ?? true
        info[MPNowPlayingInfoPropertyElapsedPlaybackTime] = pos
        info[MPNowPlayingInfoPropertyPlaybackRate] = playing ? 1.0 : 0.0
        if let artPath = obj["art"] as? String, let art = loadArtwork(path: artPath) {
            info[MPMediaItemPropertyArtwork] = art
        }
        currentInfo = info
        center.nowPlayingInfo = info
        center.playbackState = playing ? .playing : .paused

    case "state":
        let playing = (obj["playing"] as? Bool) ?? true
        let pos = obj["position"] as? Double
        currentInfo[MPNowPlayingInfoPropertyPlaybackRate] = playing ? 1.0 : 0.0
        if let pos = pos {
            currentInfo[MPNowPlayingInfoPropertyElapsedPlaybackTime] = pos
        }
        center.nowPlayingInfo = currentInfo
        center.playbackState = playing ? .playing : .paused

    case "clear":
        currentInfo = [:]
        center.nowPlayingInfo = nil
        center.playbackState = .stopped
        exit(0)

    default:
        break
    }
}

configureRemoteCommands()

DistributedNotificationCenter.default().addObserver(
    forName: Notification.Name("com.atcold.nd.control"),
    object: nil,
    queue: .main
) { note in
    if let cmd = note.object as? String, ["prev", "toggle", "next", "play", "pause"].contains(cmd) {
        emit(cmd)
    }
}

DispatchQueue.global(qos: .userInitiated).async {
    while let line = readLine() {
        DispatchQueue.main.async { handle(line) }
    }
    DispatchQueue.main.async {
        center.nowPlayingInfo = nil
        center.playbackState = .stopped
        exit(0)
    }
}

app.run()
