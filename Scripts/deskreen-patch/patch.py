"""Patch an extracted Deskreen CE app.asar tree in place.

Usage: python3 patch.py <extracted-app-dir>

Reads the names from the environment, as build.sh sets them from its config file:
SHARER (the Mac running Deskreen), HOST (its address as the viewer sees it),
VIEWER (the Mac showing the stream), VIEWER_IP (the viewer's address), and optionally
CAPTURE_SCALE (pixels captured per point, default 2).
"""
import glob
import os
import sys

root = sys.argv[1]
SHARER, HOST, VIEWER, VIEWER_IP = (os.environ[k] for k in ("SHARER", "HOST", "VIEWER", "VIEWER_IP"))
SCALE = os.environ.get("CAPTURE_SCALE", "2")
SEND = os.environ.get("SEND_SCALE", SCALE)
assets = os.path.join(root, "out/renderer/assets")


def patch(path, pairs):
    s = open(path, encoding="utf-8").read()
    for old, new in pairs:
        n = s.count(old)
        if n == 0:
            sys.exit(f"not found in {os.path.basename(path)}: {old[:60]!r}")
        s = s.replace(old, new)
    open(path, "w", encoding="utf-8").write(s)


# 1. Capture at SCALE pixels per point instead of one.
helper = glob.glob(os.path.join(assets, "helperRenderer-*.js"))[0]
patch(helper, [
    ("minWidth: width * minSizeMultiplier,", "minWidth: width * minSizeMultiplier * " + SCALE + ","),
    ("maxWidth: width * maxSizeMultiplier,", "maxWidth: width * maxSizeMultiplier * " + SCALE + ","),
    ("minHeight: height * minSizeMultiplier,", "minHeight: height * minSizeMultiplier * " + SCALE + ","),
    ("maxHeight: height * maxSizeMultiplier,", "maxHeight: height * maxSizeMultiplier * " + SCALE + ","),
])

# 1b. Send SEND pixels per point: redraw each captured frame into a smaller canvas with the
# high-quality filter, on the GPU, and stream the canvas. Chromium's own scaling is cruder.
if float(SEND) < float(SCALE):
    patch(helper, [
        ("async function getStreamWithSource(chromeMediaSource,",
         """async function getStreamWithSource(chromeMediaSource, sourceID, width, height, ...rest) {
  const stream = await getStreamWithSourceAtCapture(chromeMediaSource, sourceID, width, height, ...rest);
  if (!width || !height) return stream;
  const video = document.createElement("video");
  video.muted = true;
  video.srcObject = stream;
  await video.play();
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(width * """ + SEND + """);
  canvas.height = Math.round(height * """ + SEND + """);
  const ctx = canvas.getContext("2d", { alpha: false });
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = "high";
  const draw = () => {
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    video.requestVideoFrameCallback(draw);
  };
  video.requestVideoFrameCallback(draw);
  const out = canvas.captureStream(60);
  const track = out.getVideoTracks()[0];
  track.contentHint = "detail";
  track.addEventListener("ended", () => stream.getTracks().forEach((t) => t.stop()));
  const stop = track.stop.bind(track);
  track.stop = () => { stream.getTracks().forEach((t) => t.stop()); stop(); };
  window.__alfShrink = { video, canvas };
  return out;
}
async function getStreamWithSourceAtCapture(chromeMediaSource,"""),
    ])

# 2. Main window: title, fixed host address, and texts for the viewer.
main = [f for f in glob.glob(os.path.join(assets, "index-*.js"))
        if "Deskreen Community Edition" in open(f, encoding="utf-8").read()][0]
patch(main, [
    ('H3, { children: "Deskreen Community Edition" }', 'H3, { children: "Deskreen" }'),
    ("return `http://${LOCAL_LAN_IP}${portString}${roomPath}`;",
     "return `http://" + HOST + "${portString}${roomPath}`;"),
    ('"Make sure your computer and screen viewing device are connected to same Wi-Fi"',
     '"On ' + VIEWER + ', open this address in Safari, then click ⛶ for full screen"'),
    ('"Scan the QR code to connect"', '""'),
    ('"Enter the following address in browser address bar on any device"', '""'),
    ('"Deskreen CE allows only one client viewing device connected at the same time."', '""'),
    ('"More than one devices connection option will be available only in Pro version."', '""'),
    # Screen picker header: hard-coded light grey, which the dark theme cannot override.
    ('backgroundColor: "#f6f7f9"', 'backgroundColor: "transparent"'),
    ('"One viewing client is connected already."', '"' + VIEWER + ' is connected."'),
])

# 2b. Connect step while the viewer is already connected: drop the address instruction.
import re
s = open(main, encoding="utf-8").read()
s, n = re.subn(r'children: t\(\s*"make-sure-your-computer-and-screen-viewing-device-are-connected-to-same-wi-fi"\s*\)',
               'children: isQrInteractive ? t("make-sure-your-computer-and-screen-viewing-device-are-connected-to-same-wi-fi") : ""', s)
if n != 1:
    sys.exit(f"instruction line matched {n} times")
# 2c. Connection prompt: one line naming the viewer, no Wi-Fi icon.
s, n = re.subn(r'icon: "feed",(\s*)intent: Intent\.DANGER,', r'intent: Intent.PRIMARY,', s)
if n != 1:
    sys.exit(f"prompt icon matched {n} times")
s = s.replace('jsx(H4, { children: t("someone-is-trying-to-connect-do-you-allow") })',
              'jsx(H4, { children: `${device?.deviceIP === "' + VIEWER_IP + '" ? "' + VIEWER + '" : "A device"} wants to connect (${device?.deviceIP})` })', 1)
open(main, "w", encoding="utf-8").write(s)

# 3. Hide the upsell, help, tutorial, and device-list buttons, and the QR code.
here = os.path.dirname(os.path.abspath(__file__))
css = open(os.path.join(here, "alf.css")).read()
open(os.path.join(assets, "alf.css"), "w").write(css)
html = os.path.join(root, "out/renderer/index.html")
patch(html, [
    ("</head>", '  <link rel="stylesheet" href="./assets/alf.css">\n  </head>'),
    ("<body>", '<body class="bp6-dark">'),
])

# 4. Viewer page: dark bar with only Pause, settings, and full screen.
viewer = os.path.join(root, "out/client-viewer")
open(os.path.join(viewer, "assets/alf-viewer.css"), "w").write(open(os.path.join(here, "viewer.css")).read())
patch(os.path.join(viewer, "index.html"), [
    ("</head>", '  <link rel="stylesheet" href="/assets/alf-viewer.css">\n  </head>'),
])
# 5. Viewer's disconnect text, in English.
en = os.path.join(viewer, "locales/en/translation.json")
patch(en, [('"You were disconnected": "You were disconnected"',
            '"You were disconnected": "Disconnected. Open the new address shown on ' + SHARER + '."')])
print("patched")
