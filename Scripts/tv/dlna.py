"""Shared DLNA SOAP helpers for controlling a Samsung Tizen TV on the local network."""

import html
import os
import pathlib
import urllib.request


def load_config():
    """Read key=value settings from ~/.config/tv/config, falling back to ~/.config/gazzettino/config."""
    cfg = {}
    xdg = pathlib.Path(os.environ.get("XDG_CONFIG_HOME", pathlib.Path.home() / ".config"))
    for name in ("gazzettino", "tv"):
        path = xdg / name / "config"
        if path.exists():
            for line in path.read_text().splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    cfg[k.strip()] = v.strip().strip('"').strip("'")
    return cfg


def soap(tv_ip, path, service, action, body, timeout=8):
    """Send a SOAP action to the TV's UPnP control endpoint on port 9197."""
    xml = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
        's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
        f'<s:Body><u:{action} xmlns:u="{service}">{body}</u:{action}></s:Body>'
        "</s:Envelope>"
    ).encode()
    req = urllib.request.Request(
        f"http://{tv_ip}:9197{path}",
        data=xml,
        headers={
            "Content-Type": 'text/xml; charset="utf-8"',
            "SOAPAction": f'"{service}#{action}"',
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status


def dlna_play(tv_ip, media_url, title, mime, upnp_class="object.item.videoItem"):
    """Load media_url on the TV and start playback."""
    svc = "urn:schemas-upnp-org:service:AVTransport:1"
    meta = html.escape(
        '<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/">'
        '<item id="0" parentID="-1" restricted="1">'
        f"<dc:title>{html.escape(title)}</dc:title>"
        f"<upnp:class>{upnp_class}</upnp:class>"
        f'<res protocolInfo="http-get:*:{mime}:*">{html.escape(media_url)}</res>'
        "</item></DIDL-Lite>"
    )
    s1 = soap(
        tv_ip,
        "/upnp/control/AVTransport1",
        svc,
        "SetAVTransportURI",
        f"<InstanceID>0</InstanceID><CurrentURI>{html.escape(media_url)}</CurrentURI>"
        f"<CurrentURIMetaData>{meta}</CurrentURIMetaData>",
    )
    print(f"[DLNA] SetAVTransportURI: {s1}", flush=True)
    s2 = soap(tv_ip, "/upnp/control/AVTransport1", svc, "Play", "<InstanceID>0</InstanceID><Speed>1</Speed>")
    print(f"[DLNA] Play: {s2}", flush=True)


def dlna_stop(tv_ip):
    """Stop active DLNA playback on the TV."""
    return soap(tv_ip, "/upnp/control/AVTransport1", "urn:schemas-upnp-org:service:AVTransport:1", "Stop", "<InstanceID>0</InstanceID>")


def dlna_set_volume(tv_ip, volume):
    """Set the TV's master volume (0 to 100)."""
    return soap(
        tv_ip,
        "/upnp/control/RenderingControl1",
        "urn:schemas-upnp-org:service:RenderingControl:1",
        "SetVolume",
        f"<InstanceID>0</InstanceID><Channel>Master</Channel><DesiredVolume>{int(volume)}</DesiredVolume>",
    )
