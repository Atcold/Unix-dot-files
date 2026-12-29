#!/usr/bin/env python3
"""Check and configure direct Mac-to-Mac links (Cable, Wi-Fi, and Tailnet)."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import os
import re
import shlex
import subprocess
import sys


USE_COLOR = sys.stdout.isatty() and "NO_COLOR" not in os.environ


def c(text: str, code: str) -> str:
    return f"\033[{code}m{text}\033[0m" if USE_COLOR else text


def bold(text: str) -> str:
    return c(text, "1")


def cyan(text: str) -> str:
    return c(text, "1;36")


def green(text: str) -> str:
    return c(text, "32")


def yellow(text: str) -> str:
    return c(text, "33")


def red(text: str) -> str:
    return c(text, "31")


def dim(text: str) -> str:
    return c(text, "2")


def run(cmd: list[str], timeout: int = 8) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return proc.returncode, (proc.stdout + proc.stderr).strip()
    except subprocess.TimeoutExpired:
        return 124, "timed out"
    except OSError as exc:
        return 127, str(exc)


def ssh_run(host: str, command: str, timeout: int = 8) -> tuple[int, str]:
    return run(
        ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=4", host, command],
        timeout=timeout,
    )


def parse_direct_interfaces(ifconfig_text: str) -> list[dict[str, str]]:
    """Return non-Wi-Fi, non-bridge interfaces with an IPv4 address or USB Ethernet type."""
    found: list[dict[str, str]] = []
    cur: dict[str, str] | None = None
    for line in ifconfig_text.splitlines():
        m_if = re.match(r"^([a-z0-9]+): flags=", line)
        if m_if:
            if cur and cur["name"].startswith("en") and cur["type"] != "Wi-Fi":
                if cur["ip"] or cur["type"] == "USB Ethernet":
                    found.append(cur)
            cur = {"name": m_if.group(1), "ip": "", "type": "", "media": "", "status": ""}
            continue
        if cur is None:
            continue
        m_ip = re.search(r"\binet (\d+\.\d+\.\d+\.\d+)\b", line)
        if m_ip:
            cur["ip"] = m_ip.group(1)
        m_type = re.search(r"\btype: (.+)$", line)
        if m_type:
            cur["type"] = m_type.group(1).strip()
        m_media = re.search(r"\bmedia: (.+)$", line)
        if m_media:
            cur["media"] = m_media.group(1).strip()
        m_status = re.search(r"\bstatus: (.+)$", line)
        if m_status:
            cur["status"] = m_status.group(1).strip()
    if cur and cur["name"].startswith("en") and cur["type"] != "Wi-Fi":
        if cur["ip"] or cur["type"] == "USB Ethernet":
            found.append(cur)
    return found


def parse_ip_by_kind(ifconfig_text: str) -> dict[str, str]:
    """Extract Wi-Fi and Tailnet (100.64.0.0/10 CGNAT) IPv4 addresses."""
    result: dict[str, str] = {"wifi": "", "tailnet": ""}
    cur_name = ""
    cur_type = ""
    for line in ifconfig_text.splitlines():
        m_if = re.match(r"^([a-z0-9]+): flags=", line)
        if m_if:
            cur_name = m_if.group(1)
            cur_type = ""
            continue
        m_type = re.search(r"\btype: (.+)$", line)
        if m_type:
            cur_type = m_type.group(1).strip()
        m_ip = re.search(r"\binet (\d+\.\d+\.\d+\.\d+)\b", line)
        if not m_ip:
            continue
        ip = m_ip.group(1)
        if cur_type == "Wi-Fi" or (not cur_type and cur_name == "en0"):
            result["wifi"] = ip
        elif cur_name.startswith("utun") and ip.startswith("100."):
            octets = [int(p) for p in ip.split(".")]
            if 64 <= octets[1] <= 127:
                result["tailnet"] = ip
    return result


def parse_service_by_device(order_out: str) -> dict[str, str]:
    """Map BSD device names (e.g. en4, bridge0) to macOS network service names."""
    mapping: dict[str, str] = {}
    cur_service = ""
    for line in order_out.splitlines():
        m_svc = re.match(r"^\(\d+\)\s+(.+)$", line.strip())
        if m_svc:
            cur_service = m_svc.group(1).strip()
            continue
        m_dev = re.search(r"Device:\s*([a-z0-9]+)\)", line)
        if m_dev and cur_service:
            mapping[m_dev.group(1)] = cur_service
            cur_service = ""
    return mapping


def parse_bridge(ifconfig_out: str, netsetup_out: str) -> dict[str, str]:
    m_status = re.search(r"^\s*status:\s*(.+)$", ifconfig_out, re.M)
    m_active_ip = re.search(r"\binet (\d+\.\d+\.\d+\.\d+)\b", ifconfig_out)
    m_cfg_ip = re.search(r"^IP address:\s*(.+)$", netsetup_out, re.M)
    m_mode = re.search(r"^(\S+ Configuration)", netsetup_out, re.M)
    return {
        "status": m_status.group(1).strip() if m_status else "unknown",
        "active_ip": m_active_ip.group(1).strip() if m_active_ip else "none",
        "configured_ip": m_cfg_ip.group(1).strip() if m_cfg_ip else "none",
        "mode": m_mode.group(1).lower() if m_mode else "unknown",
    }


def count_tb_devices(tb_out: str) -> int:
    return sum(
        1
        for line in tb_out.splitlines()
        if re.match(r"^\s+Status:\s+", line) and "No device connected" not in line
    )


def format_iface(iface: dict[str, str]) -> str:
    ip_txt = bold(iface["ip"]) if iface["ip"] else dim("(no IP)")
    kind = iface["type"]
    kind_txt = yellow(kind) if kind == "USB Ethernet" else green(kind) if kind else ""
    status = iface["status"]
    status_txt = green(status) if status == "active" else dim(status) if status else ""
    bits = [bold(iface["name"]), ip_txt]
    if kind_txt:
        bits.append(kind_txt)
    if iface["media"]:
        bits.append(iface["media"])
    if status_txt:
        bits.append(status_txt)
    return "  ".join(bits)


def print_side(label: str, br: dict[str, str], ifaces: list[dict[str, str]], tb_count: int | None) -> None:
    tb_txt = (
        green(f"tb_devices={tb_count}")
        if tb_count
        else yellow(f"tb_devices={tb_count}")
        if tb_count is not None
        else ""
    )
    br_status = green(br["status"]) if br["status"] == "active" else yellow(br["status"])
    active_ip = bold(br["active_ip"]) if br["active_ip"] != "none" else dim("none")
    detail = f"{br['mode']}, {tb_txt}" if tb_txt else br["mode"]
    print(cyan(label))
    print(
        f"  {bold('bridge0')}: {br_status}  "
        f"{dim('active_ip=')}{active_ip}  "
        f"{dim('configured_ip=')}{br['configured_ip']} {dim(f'({detail})')}"
    )
    if ifaces:
        for iface in ifaces:
            print(f"  {format_iface(iface)}")
    else:
        print(dim("  (no direct USB/Ethernet IPv4 interface)"))


def parse_ping_ms(out: str) -> str | None:
    m = re.search(r"round-trip [^=]+=\s*[\d.]+/([\d.]+)/", out)
    return f"{m.group(1)} ms" if m else None


def ping_rtt_local(target_ip: str) -> str | None:
    rc, out = run(["ping", "-c", "1", "-t", "1", target_ip], timeout=3)
    return parse_ping_ms(out) if rc == 0 else None


def fetch_peer_bundle(peer: str, include_tb: bool) -> tuple[int, dict[str, str]]:
    sep = "__MACLINK_SEP__"
    parts = [
        "scutil --get LocalHostName",
        "ifconfig -v",
        "ifconfig bridge0",
        'networksetup -getinfo "Thunderbolt Bridge"',
    ]
    if include_tb:
        parts.append("system_profiler SPThunderboltDataType")
    script = f"; echo {sep}; ".join(parts)
    rc, out = ssh_run(peer, script, timeout=12)
    if rc != 0 and sep not in out:
        return rc, {"error": out}
    chunks = [chunk.strip() for chunk in out.split(sep)]
    data = {
        "name": chunks[0] if len(chunks) > 0 else peer,
        "ifconfig": chunks[1] if len(chunks) > 1 else "",
        "bridge_if": chunks[2] if len(chunks) > 2 else "",
        "bridge_ns": chunks[3] if len(chunks) > 3 else "",
        "tb": chunks[4] if len(chunks) > 4 else "",
    }
    return 0, data


def valid_ipv4(ip: str) -> bool:
    parts = ip.split(".")
    if len(parts) != 4:
        return False
    return all(p.isdigit() and 0 <= int(p) <= 255 for p in parts)


def cmd_status(peer: str | None, detail: bool) -> int:
    _, l_name = run(["scutil", "--get", "LocalHostName"])
    _, l_if = run(["ifconfig", "-v"])
    _, l_br_if = run(["ifconfig", "bridge0"])
    _, l_br_ns = run(["networksetup", "-getinfo", "Thunderbolt Bridge"])
    l_tb_count: int | None = None
    if detail:
        _, l_tb = run(["system_profiler", "SPThunderboltDataType"])
        l_tb_count = count_tb_devices(l_tb)

    l_br = parse_bridge(l_br_if, l_br_ns)
    l_ifaces = parse_direct_interfaces(l_if)
    l_ips = parse_ip_by_kind(l_if)

    if not peer:
        print_side(l_name or "local", l_br, l_ifaces, l_tb_count)
        if l_ips["wifi"]:
            print(f"  {bold('Wi-Fi')}    {bold(l_ips['wifi'])}")
        if l_ips["tailnet"]:
            print(f"  {bold('Tailnet')}  {bold(l_ips['tailnet'])}")
        return 0

    rc, peer_data = fetch_peer_bundle(peer, include_tb=detail)
    if rc != 0:
        print(f"{red('FAIL')} Cannot SSH to {peer} ({peer_data.get('error', '')})")
        return 1

    p_name = peer_data["name"]
    p_br = parse_bridge(peer_data["bridge_if"], peer_data["bridge_ns"])
    p_ifaces = parse_direct_interfaces(peer_data["ifconfig"])
    p_tb_count = count_tb_devices(peer_data["tb"]) if detail else None
    p_ips = parse_ip_by_kind(peer_data["ifconfig"])

    if detail:
        print_side(l_name or "local", l_br, l_ifaces, l_tb_count)
        print()
        print_side(p_name or peer, p_br, p_ifaces, p_tb_count)
        print()

    # Determine targets and ping all three links in parallel.
    cable_mode = "none"
    cable_src = "-"
    cable_dst = "-"
    cable_note = ""
    if l_br["status"] == "active" and p_br["status"] == "active" and l_br["active_ip"] != "none":
        cable_mode = "tb"
        cable_src = l_br["active_ip"]
        cable_dst = p_br["active_ip"]
    else:
        l_ll = [i for i in l_ifaces if i["ip"].startswith("169.254.")]
        p_ll = [i for i in p_ifaces if i["ip"].startswith("169.254.")]
        if l_ll and p_ll:
            cable_mode = "eth"
            cable_src = l_ll[0]["ip"]
            cable_dst = p_ll[0]["ip"]
            speed = l_ll[0]["media"].split()[0] if l_ll[0]["media"] else ""
            expected = f"TB off, expected {l_br['configured_ip']} <-> {p_br['configured_ip']}"
            cable_note = f"{speed} ({expected})" if speed else expected

    ping_targets: dict[str, str] = {}
    if cable_mode in ("tb", "eth"):
        ping_targets["cable"] = cable_dst
    if l_ips["wifi"] and p_ips["wifi"]:
        ping_targets["wifi"] = p_ips["wifi"]
    if l_ips["tailnet"] and p_ips["tailnet"]:
        ping_targets["tailnet"] = p_ips["tailnet"]

    rtts: dict[str, str | None] = {}
    if ping_targets:
        with ThreadPoolExecutor(max_workers=3) as pool:
            futures = {k: pool.submit(ping_rtt_local, ip) for k, ip in ping_targets.items()}
            rtts = {k: f.result() for k, f in futures.items()}

    rows: list[tuple[str, str, str, str, str, str]] = []
    if cable_mode == "tb":
        rtt = rtts.get("cable")
        rows.append(("OK" if rtt else "FAIL", "TB", cable_src, cable_dst, rtt or "no ping", ""))
    elif cable_mode == "eth":
        rtt = rtts.get("cable")
        rows.append(("WARN" if rtt else "FAIL", "Ethernet", cable_src, cable_dst, rtt or "no ping", cable_note if rtt else ""))
    else:
        rows.append(("FAIL", "TB", "-", "-", "no link", ""))

    if "wifi" in ping_targets:
        rtt = rtts.get("wifi")
        rows.append(("OK" if rtt else "FAIL", "Wi-Fi", l_ips["wifi"], p_ips["wifi"], rtt or "no ping", ""))
    else:
        rows.append(("FAIL", "Wi-Fi", "-", "-", "unavailable", ""))

    if "tailnet" in ping_targets:
        rtt = rtts.get("tailnet")
        rows.append(("OK" if rtt else "FAIL", "Tailnet", l_ips["tailnet"], p_ips["tailnet"], rtt or "no ping", ""))
    else:
        rows.append(("FAIL", "Tailnet", "-", "-", "unavailable", ""))

    src_w = max(len(r[2]) for r in rows)
    dst_w = max(len(r[3]) for r in rows)
    rtt_w = max(len(r[4]) for r in rows)

    print(f"{cyan(l_name or 'local')} {dim('<->')} {cyan(p_name or peer)}")
    for status, label, src_ip, dst_ip, rtt_str, note in rows:
        st_pad = f"{status:<4}"
        st_col = green(st_pad) if status == "OK" else yellow(st_pad) if status == "WARN" else red(st_pad)
        lb_col = f"{label:<8}"
        src_col = bold(f"{src_ip:<{src_w}}") if src_ip != "-" else dim(f"{src_ip:<{src_w}}")
        dst_col = bold(f"{dst_ip:<{dst_w}}") if dst_ip != "-" else dim(f"{dst_ip:<{dst_w}}")
        rtt_pad = f"{rtt_str:>{rtt_w}}"
        rtt_col = green(rtt_pad) if rtt_str.endswith("ms") else red(rtt_pad)
        print(f"  {st_col}  {lb_col}  {src_col} {dim('<->')} {dst_col}  {rtt_col}")
        if " (" in note:
            speed_part, _, exp_part = note.partition(" (")
            print(f"        {yellow(speed_part)} {dim('(' + exp_part)}")
        elif note:
            print(f"        {dim(note)}")

    return 0


def valid_hostname(name: str) -> bool:
    return bool(re.match(r"^[a-zA-Z0-9][a-zA-Z0-9.-]*$", name))


def update_etc_hosts_script() -> str:
    return (
        "import pathlib, sys; "
        "ip, name = sys.argv[1], sys.argv[2]; "
        "p = pathlib.Path('/etc/hosts'); "
        "lines = [l for l in p.read_text().splitlines() "
        "if name not in l.split('#', 1)[0].split()[1:]]; "
        "lines.append(f'{ip}\\t{name}'); "
        "p.write_text('\\n'.join(lines) + '\\n')"
    )


def set_hosts_entry_local(ip: str, name: str) -> tuple[int, str]:
    proc = subprocess.run(
        ["sudo", "python3", "-c", update_etc_hosts_script(), ip, name],
        check=False,
    )
    return proc.returncode, "" if proc.returncode == 0 else f"exit {proc.returncode}"


def set_hosts_entry_remote(peer: str, ip: str, name: str) -> tuple[int, str]:
    remote_cmd = (
        f"sudo python3 -c {shlex.quote(update_etc_hosts_script())} "
        f"{shlex.quote(ip)} {shlex.quote(name)}"
    )
    proc = subprocess.run(["ssh", "-t", peer, remote_cmd], check=False)
    return proc.returncode, "" if proc.returncode == 0 else f"exit {proc.returncode}"


def cmd_set_tb(
    local_ip: str,
    peer: str,
    peer_ip: str,
    mask: str,
    hosts: bool,
    local_name: str | None,
    peer_name: str | None,
) -> int:
    for ip in (local_ip, peer_ip, mask):
        if not valid_ipv4(ip):
            print(f"{red('FAIL')} Invalid IPv4 address: {ip}")
            return 2

    _, l_name = run(["scutil", "--get", "LocalHostName"])
    rc_l, out_l = run(["networksetup", "-setmanual", "Thunderbolt Bridge", local_ip, mask])
    if rc_l != 0:
        print(f"{red('FAIL')} {l_name}: {out_l}")
        return 1
    print(f"{green('OK  ')} {cyan(l_name)} Thunderbolt Bridge -> {bold(local_ip)} ({mask})")

    remote_cmd = (
        f"networksetup -setmanual 'Thunderbolt Bridge' "
        f"{shlex.quote(peer_ip)} {shlex.quote(mask)}"
    )
    rc_p, out_p = ssh_run(peer, remote_cmd)
    if rc_p != 0:
        print(f"{red('FAIL')} {peer}: {out_p}")
        return 1
    print(f"{green('OK  ')} {cyan(peer)} Thunderbolt Bridge -> {bold(peer_ip)} ({mask})")

    if hosts:
        _, p_host = ssh_run(peer, "scutil --get LocalHostName")
        l_alias = local_name or f"{l_name.lower()}-tb"
        p_alias = peer_name or f"{(p_host or peer).lower()}-tb"
        for alias in (l_alias, p_alias):
            if not valid_hostname(alias):
                print(f"{red('FAIL')} Invalid hostname: {alias}")
                return 2
        rc_hl, err_hl = set_hosts_entry_local(peer_ip, p_alias)
        if rc_hl != 0:
            print(f"{red('FAIL')} {l_name} /etc/hosts ({p_alias}): {err_hl}")
            return 1
        print(f"{green('OK  ')} {cyan(l_name)} /etc/hosts -> {bold(peer_ip)} {p_alias}")
        rc_hp, err_hp = set_hosts_entry_remote(peer, local_ip, l_alias)
        if rc_hp != 0:
            print(f"{red('FAIL')} {peer} /etc/hosts ({l_alias}): {err_hp}")
            return 1
        print(f"{green('OK  ')} {cyan(peer)} /etc/hosts -> {bold(local_ip)} {l_alias}")

    print()
    return cmd_status(peer, detail=False)


def cmd_set_usb(local_ip: str, peer: str, peer_ip: str, mask: str) -> int:
    for ip in (local_ip, peer_ip, mask):
        if not valid_ipv4(ip):
            print(f"{red('FAIL')} Invalid IPv4 address: {ip}")
            return 2

    _, l_name = run(["scutil", "--get", "LocalHostName"])
    _, l_if = run(["ifconfig", "-v"])
    _, l_ord = run(["networksetup", "-listnetworkserviceorder"])
    l_usb = [i for i in parse_direct_interfaces(l_if) if i["type"] == "USB Ethernet" and i["ip"]]
    if not l_usb:
        print(f"{red('FAIL')} {l_name}: no active USB Ethernet interface found")
        return 1
    l_dev = l_usb[0]["name"]
    l_svc = parse_service_by_device(l_ord).get(l_dev)
    if not l_svc:
        print(f"{red('FAIL')} {l_name}: no macOS network service exists for {l_dev}")
        print(dim(f"       Add it in System Settings -> Network, or use a Thunderbolt cable."))
        return 1

    rc_p, p_if = ssh_run(peer, "ifconfig -v")
    if rc_p != 0:
        print(f"{red('FAIL')} Cannot SSH to {peer}: {p_if}")
        return 1
    _, p_ord = ssh_run(peer, "networksetup -listnetworkserviceorder")
    p_usb = [i for i in parse_direct_interfaces(p_if) if i["type"] == "USB Ethernet" and i["ip"]]
    if not p_usb:
        print(f"{red('FAIL')} {peer}: no active USB Ethernet interface found")
        return 1
    p_dev = p_usb[0]["name"]
    p_svc = parse_service_by_device(p_ord).get(p_dev)
    if not p_svc:
        print(f"{red('FAIL')} {peer}: no macOS network service exists for {p_dev}")
        print(dim(f"       Add it in System Settings -> Network, or use a Thunderbolt cable."))
        return 1

    rc_l, out_l = run(["networksetup", "-setmanual", l_svc, local_ip, mask])
    if rc_l != 0:
        print(f"{red('FAIL')} {l_name} ({l_svc}): {out_l}")
        return 1
    print(f"{green('OK  ')} {cyan(l_name)} {l_svc} ({l_dev}) -> {bold(local_ip)} ({mask})")

    remote_cmd = (
        f"networksetup -setmanual {shlex.quote(p_svc)} "
        f"{shlex.quote(peer_ip)} {shlex.quote(mask)}"
    )
    rc_p, out_p = ssh_run(peer, remote_cmd)
    if rc_p != 0:
        print(f"{red('FAIL')} {peer} ({p_svc}): {out_p}")
        return 1
    print(f"{green('OK  ')} {cyan(peer)} {p_svc} ({p_dev}) -> {bold(peer_ip)} ({mask})")
    print()
    return cmd_status(peer, detail=False)


def main() -> int:
    argv = sys.argv[1:]
    if argv and argv[0] in ("set-tb", "set-usb"):
        parser = argparse.ArgumentParser(prog=f"maclink {argv[0]}")
        parser.add_argument("cmd", choices=("set-tb", "set-usb"))
        parser.add_argument("local_ip", help="Manual IPv4 address for this Mac.")
        parser.add_argument("peer", help="SSH host alias for the other Mac.")
        parser.add_argument("peer_ip", help="Manual IPv4 address for the other Mac.")
        parser.add_argument("--mask", default="255.255.255.0", help="Subnet mask (default: 255.255.255.0).")
        if argv[0] == "set-tb":
            parser.add_argument(
                "--hosts",
                action="store_true",
                help="Also update /etc/hosts on both Macs with <localhost>-tb aliases (uses sudo).",
            )
            parser.add_argument("--local-name", help="Override this Mac's /etc/hosts alias.")
            parser.add_argument("--peer-name", help="Override the peer Mac's /etc/hosts alias.")
        args = parser.parse_args(argv)
        if args.cmd == "set-tb":
            return cmd_set_tb(
                args.local_ip,
                args.peer,
                args.peer_ip,
                args.mask,
                args.hosts,
                args.local_name,
                args.peer_name,
            )
        return cmd_set_usb(args.local_ip, args.peer, args.peer_ip, args.mask)

    sub_lines = [
        ("maclink [peer] [--detail]", "check TB/Ethernet, Wi-Fi, and Tailnet"),
        ("maclink set-tb <local-ip> <peer> <peer-ip> [--hosts]", "set Thunderbolt Bridge IPs (and /etc/hosts)"),
        ("maclink set-usb <local-ip> <peer> <peer-ip>", "set manual USB Ethernet IPs"),
    ]
    sub_w = max(len(cmd) for cmd, _ in sub_lines)
    epilog_rows = []
    for cmd, desc in sub_lines:
        padded = f"{cmd:<{sub_w}}"
        if padded.startswith("maclink set-tb"):
            styled = f"{bold('maclink')} {yellow('set-tb')}{padded[len('maclink set-tb'):]}"
        elif padded.startswith("maclink set-usb"):
            styled = f"{bold('maclink')} {yellow('set-usb')}{padded[len('maclink set-usb'):]}"
        else:
            styled = f"{bold('maclink')}{padded[len('maclink'):]}"
        epilog_rows.append(f"  {styled}  {dim(desc)}")

    parser = argparse.ArgumentParser(
        prog="maclink",
        description="Check TB/Ethernet, Wi-Fi, and Tailnet links between two Macs, or set manual link IPs.",
        epilog=f"{cyan('Subcommands:')}\n" + "\n".join(epilog_rows),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("peer", nargs="?", help="Optional SSH host alias for the other Mac.")
    parser.add_argument("--detail", action="store_true", help="Show full interface and bridge details.")
    args = parser.parse_args(argv)
    return cmd_status(args.peer, args.detail)


if __name__ == "__main__":
    sys.exit(main())
