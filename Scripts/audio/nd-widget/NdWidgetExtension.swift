import AppIntents
import AppKit
import SwiftUI
import WidgetKit

struct TrackInfo: Codable {
    let title: String
    let artist: String
    let album: String
    let coverPath: String
    let playing: Bool?
    let duration: Double?
    let position: Double?
    let updatedAt: Double?
}

struct NdControlIntent: AppIntent {
    static var title: LocalizedStringResource = "Control nd playback"

    @Parameter(title: "Action")
    var action: String

    init() { self.action = "toggle" }
    init(_ action: String) { self.action = action }

    func perform() async throws -> some IntentResult {
        let fm = FileManager.default
        if let support = fm.urls(for: .applicationSupportDirectory, in: .userDomainMask).first {
            try? fm.createDirectory(at: support, withIntermediateDirectories: true)
            let cmdURL = support.appendingPathComponent("nd-cmd")
            try? action.write(to: cmdURL, atomically: true, encoding: .utf8)
        }
        return .result()
    }
}

struct NdEntry: TimelineEntry {
    let date: Date
    let track: TrackInfo
    let image: NSImage?
}

struct NdProvider: TimelineProvider {
    private static let placeholderTrack = TrackInfo(
        title: "Nothing playing",
        artist: "nd",
        album: "",
        coverPath: "",
        playing: false,
        duration: nil,
        position: nil,
        updatedAt: nil
    )

    private func loadCurrent() -> NdEntry {
        let fm = FileManager.default
        let support = fm.urls(for: .applicationSupportDirectory, in: .userDomainMask).first
        let jsonURL = support?.appendingPathComponent("nd-nowplaying.json")
        var track = Self.placeholderTrack
        var img: NSImage? = nil

        if let jsonURL = jsonURL,
           let data = try? Data(contentsOf: jsonURL),
           let decoded = try? JSONDecoder().decode(TrackInfo.self, from: data) {
            track = decoded
            if !decoded.coverPath.isEmpty {
                img = NSImage(contentsOfFile: decoded.coverPath)
            }
        }
        if img == nil, let coverURL = support?.appendingPathComponent("cover.jpg") {
            img = NSImage(contentsOf: coverURL)
        }
        return NdEntry(date: Date(), track: track, image: img)
    }

    func placeholder(in context: Context) -> NdEntry {
        NdEntry(date: Date(), track: Self.placeholderTrack, image: nil)
    }

    func getSnapshot(in context: Context, completion: @escaping (NdEntry) -> Void) {
        completion(loadCurrent())
    }

    func getTimeline(in context: Context, completion: @escaping (Timeline<NdEntry>) -> Void) {
        let entry = loadCurrent()
        let next = Calendar.current.date(byAdding: .minute, value: 15, to: Date()) ?? Date().addingTimeInterval(900)
        completion(Timeline(entries: [entry], policy: .after(next)))
    }
}

struct NdWidgetView: View {
    @Environment(\.widgetFamily) var family
    var entry: NdEntry

    private var bg: Color {
        Color(red: 0.08, green: 0.08, blue: 0.10)
    }

    @ViewBuilder
    private var artwork: some View {
        if let img = entry.image {
            Image(nsImage: img)
                .resizable()
                .scaledToFit()
        } else {
            LinearGradient(
                colors: [Color(red: 0.18, green: 0.15, blue: 0.28), Color(red: 0.10, green: 0.10, blue: 0.14)],
                startPoint: .topLeading,
                endPoint: .bottomTrailing
            )
            .aspectRatio(1, contentMode: .fit)
            .overlay(
                Image(systemName: "music.note")
                    .font(.largeTitle)
                    .foregroundColor(.white.opacity(0.45))
            )
        }
    }

    @ViewBuilder
    private func labels(small: Bool = false) -> some View {
        VStack(alignment: .leading, spacing: small ? 1 : 2) {
            Text(entry.track.title)
                .font(small ? .caption2.bold() : .headline)
                .foregroundColor(.white)
                .lineLimit(small ? 1 : 2)
            if !entry.track.artist.isEmpty {
                Text(entry.track.artist)
                    .font(small ? .caption2 : .subheadline)
                    .foregroundColor(.white.opacity(0.8))
                    .lineLimit(1)
            }
            if !small && !entry.track.album.isEmpty {
                Text(entry.track.album)
                    .font(.caption)
                    .foregroundColor(.white.opacity(0.6))
                    .lineLimit(1)
            }
        }
    }

    @ViewBuilder
    private func progressBar() -> some View {
        Group {
            if let dur = entry.track.duration, dur > 0 {
                let pos = min(max(entry.track.position ?? 0, 0), dur)
                let updated = entry.track.updatedAt ?? entry.date.timeIntervalSince1970
                let isPlaying = entry.track.playing ?? true
                if isPlaying {
                    let start = Date(timeIntervalSince1970: updated - pos)
                    let end = start.addingTimeInterval(dur)
                    ProgressView(timerInterval: start...end, countsDown: false) {
                        EmptyView()
                    } currentValueLabel: {
                        EmptyView()
                    }
                    .progressViewStyle(.linear)
                    .tint(.white.opacity(0.85))
                } else {
                    ProgressView(value: pos, total: dur)
                        .progressViewStyle(.linear)
                        .tint(.white.opacity(0.6))
                }
            }
        }
        .frame(height: 8)
    }

    @ViewBuilder
    private func controls(small: Bool = false) -> some View {
        let iconFont: Font = small ? .caption : .title3
        let box: CGFloat = small ? 18 : 26
        let playIcon = (entry.track.playing ?? true) ? "pause.fill" : "play.fill"
        HStack(spacing: small ? 14 : 24) {
            Button(intent: NdControlIntent("prev")) {
                Image(systemName: "backward.fill")
                    .font(iconFont)
                    .foregroundColor(.white)
                    .frame(width: box, height: box)
            }
            .buttonStyle(.plain)

            Button(intent: NdControlIntent("toggle")) {
                Image(systemName: playIcon)
                    .font(iconFont)
                    .foregroundColor(.white)
                    .frame(width: box, height: box)
            }
            .buttonStyle(.plain)

            Button(intent: NdControlIntent("next")) {
                Image(systemName: "forward.fill")
                    .font(iconFont)
                    .foregroundColor(.white)
                    .frame(width: box, height: box)
            }
            .buttonStyle(.plain)
        }
        .frame(maxWidth: .infinity)
    }

    var body: some View {
        Group {
            switch family {
            case .systemSmall:
                VStack(spacing: 0) {
                    artwork
                        .frame(maxWidth: .infinity, maxHeight: .infinity)
                        .clipped()
                    VStack(spacing: 4) {
                        Text(entry.track.title)
                            .font(.caption2.bold())
                            .foregroundColor(.white)
                            .lineLimit(1)
                        controls(small: true)
                    }
                    .frame(maxWidth: .infinity)
                    .padding(.horizontal, 8)
                    .padding(.vertical, 6)
                    .background(bg)
                }
            case .systemMedium:
                HStack(spacing: 14) {
                    artwork
                        .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                    VStack(alignment: .leading, spacing: 8) {
                        labels()
                        Spacer(minLength: 0)
                        controls()
                        progressBar()
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                }
                .padding(14)
            default:
                ZStack(alignment: .bottom) {
                    artwork
                        .frame(maxWidth: .infinity, maxHeight: .infinity)
                        .clipped()
                    HStack(spacing: 16) {
                        Text(entry.track.title)
                            .font(.subheadline.bold())
                            .foregroundColor(.white)
                            .lineLimit(1)
                            .frame(maxWidth: .infinity, alignment: .leading)
                        controls()
                    }
                    .padding(.horizontal, 14)
                    .padding(.vertical, 9)
                    .background(
                        Capsule()
                            .fill(.black.opacity(0.48))
                            .background(.ultraThinMaterial, in: Capsule())
                    )
                    .padding(12)
                }
            }
        }
        .containerBackground(bg, for: .widget)
    }
}

@main
struct NdNowPlayingWidgetBundle: WidgetBundle {
    var body: some Widget {
        NdNowPlayingWidget()
    }
}

struct NdNowPlayingWidget: Widget {
    let kind: String = "NdNowPlayingWidget"

    var body: some WidgetConfiguration {
        StaticConfiguration(kind: kind, provider: NdProvider()) { entry in
            NdWidgetView(entry: entry)
        }
        .configurationDisplayName("nd Now Playing")
        .description("Shows the current album cover, track, and artist from nd.")
        .supportedFamilies([.systemSmall, .systemMedium, .systemLarge])
        .contentMarginsDisabled()
    }
}
