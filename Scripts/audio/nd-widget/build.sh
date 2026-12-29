#!/usr/bin/env bash
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="${1:-$HERE/build}"
APP="$OUT/NdWidget.app"
APPEX="$APP/Contents/PlugIns/NdWidgetExtension.appex"

rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APPEX/Contents/MacOS"

SDK="$(xcrun --sdk macosx --show-sdk-path)"
TARGET="arm64-apple-macos14.0"

echo "Building NdWidgetExtension..."
printf '["AppIntent","Widget","WidgetBundle","StaticConfiguration"]\n' > "$OUT/protocols.json"
xcrun swiftc -O -sdk "$SDK" -target "$TARGET" \
    -parse-as-library \
    -application-extension \
    -module-name NdWidgetExtension \
    -Xfrontend -const-gather-protocols-file -Xfrontend "$OUT/protocols.json" \
    -emit-const-values-path "$OUT/NdWidgetExtension.swiftconstvalues" \
    -c "$HERE/NdWidgetExtension.swift" \
    -o "$OUT/NdWidgetExtension.o"
xcrun swiftc -O -sdk "$SDK" -target "$TARGET" \
    -application-extension \
    -framework SwiftUI -framework WidgetKit -framework AppKit -framework AppIntents \
    -Xlinker -e -Xlinker _NSExtensionMain \
    "$OUT/NdWidgetExtension.o" \
    -o "$APPEX/Contents/MacOS/NdWidgetExtension"

echo "Extracting AppIntents metadata..."
mkdir -p "$APPEX/Contents/Resources"
XCODE_VER="$(xcodebuild -version | awk '/Build version/{print $3}')"
printf '%s\n' "$HERE/NdWidgetExtension.swift" > "$OUT/sources.txt"
printf '%s\n' "$OUT/NdWidgetExtension.swiftconstvalues" > "$OUT/constvalues.txt"
xcrun appintentsmetadataprocessor \
    --toolchain-dir "$(dirname "$(dirname "$(xcrun --find swiftc)")")" \
    --module-name NdWidgetExtension \
    --sdk-root "$SDK" \
    --xcode-version "$XCODE_VER" \
    --platform-family macOS \
    --deployment-target 14.0 \
    --source-file-list "$OUT/sources.txt" \
    --swift-const-vals-list "$OUT/constvalues.txt" \
    --output "$APPEX/Contents/Resources" \
    --binary-file "$APPEX/Contents/MacOS/NdWidgetExtension" \
    --target-triple "$TARGET" \
    --no-app-shortcuts-localization \
    --force-metadata-output

echo "Building NdWidget host..."
xcrun swiftc -O -sdk "$SDK" -target "$TARGET" \
    -framework AppKit -framework WidgetKit \
    "$HERE/NdWidgetHost.swift" \
    -o "$APP/Contents/MacOS/NdWidget"

cp "$HERE/App-Info.plist" "$APP/Contents/Info.plist"
cp "$HERE/Widget-Info.plist" "$APPEX/Contents/Info.plist"

echo "Ad-hoc signing..."
codesign --force --sign - --entitlements "$HERE/Widget.entitlements" "$APPEX"
codesign --force --sign - "$APP"

echo "Built: $APP"
