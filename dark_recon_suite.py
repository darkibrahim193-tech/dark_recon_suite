#!/usr/bin/env python3
"""
DARK RECON SUITE - Wi-Fi info, local traffic monitoring & IP intelligence.

Everything in this suite is read-only reconnaissance of information your
own device already has, or that is publicly available:
  - WIFI-RECON reads your current Wi-Fi connection and nearby beacon
    broadcasts (the same data your OS's Wi-Fi picker shows).
  - NET-MONITOR reads your own device's interface counters and connection
    list (no packet capture, no sniffing other devices' traffic).
  - IP-INTEL classifies an address and optionally queries a public
    geolocation service (the same kind of lookup any "what is my IP"
    website performs).

Copyright (c) 2026 DARK IBRAHIM. Released under the MIT License (see LICENSE).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from recon import __version__  # noqa: E402
from recon import ipintel, netmon, wifi  # noqa: E402
from recon.platform_utils import detect_platform  # noqa: E402

__author__ = "DARK IBRAHIM"
__title__ = "Cyber Security Expert"

EXIT_OK, EXIT_ERROR, EXIT_INTERRUPTED = 0, 1, 130

EXAMPLES = """\
examples:
  dark_recon_suite.py wifi
  dark_recon_suite.py wifi --scan --limit 10
  dark_recon_suite.py netmon --duration 5
  dark_recon_suite.py netmon --connections
  dark_recon_suite.py ip 8.8.8.8
  dark_recon_suite.py ip --me
  dark_recon_suite.py ip 192.168.1.1 --offline
"""

# ==========================================================
#  THEME
# ==========================================================
GREEN, CYAN, PINK = 46, 51, 201
RED, ORANGE, YELLOW, WHITE, GRAY, BLUE = 196, 208, 226, 255, 244, 33
WIDTH = 66
GRADIENT = [51, 50, 49, 48, 47, 46]

ANSI_RE = re.compile(r"\033\[[0-9;]*m")
USE_COLOR = False


def init_color(force_off: bool = False) -> None:
    global USE_COLOR
    USE_COLOR = sys.stdout.isatty() and "NO_COLOR" not in os.environ and not force_off
    if USE_COLOR and os.name == "nt":
        os.system("")


def paint(text: str, color: int | None = None, bold: bool = False) -> str:
    if not USE_COLOR:
        return text
    codes = "\033[1m" if bold else ""
    if color is not None:
        codes += f"\033[38;5;{color}m"
    return f"{codes}{text}\033[0m"


def visible_len(text: str) -> int:
    return len(ANSI_RE.sub("", text))


def term_width() -> int:
    return shutil.get_terminal_size((80, 24)).columns


def is_compact() -> bool:
    return term_width() < WIDTH + 2


FONT = {
    "D": ["██████╗ ", "██╔══██╗", "██║  ██║", "██║  ██║", "██████╔╝", "╚═════╝ "],
    "A": [" █████╗ ", "██╔══██╗", "███████║", "██╔══██║", "██║  ██║", "╚═╝  ╚═╝"],
    "R": ["██████╗ ", "██╔══██╗", "██████╔╝", "██╔══██╗", "██║  ██║", "╚═╝  ╚═╝"],
    "K": ["██╗  ██╗", "██║ ██╔╝", "█████╔╝ ", "██╔═██╗ ", "██║  ██╗", "╚═╝  ╚═╝"],
}


def render_word(word: str) -> list[str]:
    return ["".join(FONT[ch][i] for ch in word) for i in range(6)]


def box_row(content: str = "", center: bool = False) -> str:
    pad = WIDTH - visible_len(content)
    left = pad // 2 if center else 1
    right = max(pad - left, 0)
    edge = paint("│", CYAN)
    return f"{edge}{' ' * left}{content}{' ' * right}{edge}"


def banner(module_tag: str | None = None) -> None:
    tag = f" · {module_tag}" if module_tag else ""
    if is_compact():
        rule = paint("─" * max(10, min(term_width() - 4, 38)), GRAY)
        print(f"  {paint('◆ DARK RECON SUITE ◆', GREEN, bold=True)}{paint(tag, PINK, bold=True)}")
        print(f"  {paint('WIFI-RECON · NET-MONITOR · IP-INTEL', CYAN)}")
        print(f"  {paint(__author__ + ' — ' + __title__, GRAY)}")
        print(f"  {paint('v' + __version__ + ' · MIT', GRAY)}")
        print(f"  {rule}\n")
        return

    print(paint("╭" + "─" * WIDTH + "╮", CYAN))
    print(box_row())
    for i, line in enumerate(render_word("DARK")):
        print(box_row(paint(line, GRADIENT[i], bold=True), center=True))
    print(box_row())
    print(box_row(paint("R E C O N   S U I T E", CYAN, bold=True), center=True))
    print(box_row(paint("WIFI-RECON  ·  NET-MONITOR  ·  IP-INTEL", GRAY), center=True))
    print(box_row(paint("─ ◆ ─", GRAY), center=True))
    print(paint("├" + "─" * WIDTH + "┤", CYAN))
    info = [
        ("AUTHOR", __author__, GREEN),
        ("ROLE", __title__, GREEN),
        ("VERSION", "v" + __version__, CYAN),
        ("LICENSE", "MIT", CYAN),
        ("MODULE", module_tag or "—", PINK),
    ]
    for key, value, color in info:
        label = paint(f"{key:<8}", GRAY)
        line = f"{paint('◈', PINK)} {label} {paint(':', GRAY)} {paint(value, color, bold=True)}"
        print(box_row(line))
    print(paint("╰" + "─" * WIDTH + "╯", CYAN))
    print()


def success(message: str) -> None:
    print(f"  {paint('✔', GREEN, bold=True)} {paint(message, WHITE)}")


def warn(message: str) -> None:
    print(f"  {paint('!', YELLOW, bold=True)} {paint(message, YELLOW)}")


def error(message: str) -> None:
    print(f"\n  {paint('✖', RED, bold=True)} {paint(message, RED, bold=True)}\n", file=sys.stderr)


def field_row(label: str, value: str | None, color: int = WHITE) -> None:
    shown = value if value not in (None, "") else paint("—", GRAY)
    print(f"    {paint(label + ':', GRAY):<22} {paint(str(shown), color) if value else shown}")


def panel(title: str) -> None:
    print(paint(f"\n  ╭─── {title} " + "─" * max(2, WIDTH - 9 - len(title)), CYAN))


def panel_end() -> None:
    print(paint("  ╰" + "─" * (WIDTH - 4), CYAN))


# ==========================================================
#  WIFI-RECON command
# ==========================================================
def cmd_wifi(args: argparse.Namespace) -> int:
    platform_name = detect_platform()
    output = {"platform": platform_name}

    quiet = args.raw or args.json
    info = wifi.current_connection(platform_name)
    if not quiet:
        panel("CURRENT CONNECTION")
        if info.connected:
            field_row("SSID", info.ssid, GREEN)
            field_row("BSSID", info.bssid)
            field_row("Signal", info.signal)
            field_row("Frequency", info.frequency)
            field_row("Channel", info.channel)
            field_row("Link speed", info.link_speed)
            field_row("Security", info.security)
            field_row("Source", info.source, GRAY)
        else:
            warn(info.note or "Not connected to Wi-Fi.")
        panel_end()
    output["connection"] = vars(info)

    if args.scan:
        networks, source = wifi.scan_networks(platform_name, limit=args.limit)
        if not quiet:
            panel(f"NEARBY NETWORKS ({source})")
            if networks:
                for n in networks:
                    print(f"    {paint(n.ssid or '(hidden)', GREEN, bold=True):<26} "
                          f"{paint(n.signal, CYAN):<10} ch{n.channel:<4} {paint(n.security, GRAY)}")
            else:
                warn(source if isinstance(source, str) and not networks else "No networks found.")
            panel_end()
        output["scan_source"] = source
        output["networks"] = [vars(n) for n in networks]

    if args.json:
        print(json.dumps(output, indent=2, default=str))
    elif args.raw:
        print(f"CONNECTED\t{info.connected}\t{info.ssid or ''}\t{info.signal or ''}")
        for n in output.get("networks", []):
            print(f"AP\t{n['ssid']}\t{n['bssid']}\t{n['signal']}\t{n['security']}")
    return EXIT_OK


# ==========================================================
#  NET-MONITOR command
# ==========================================================
def cmd_netmon(args: argparse.Namespace) -> int:
    if args.connections:
        connections, source = netmon.list_connections(limit=args.limit)
        if args.raw:
            for c in connections:
                print(f"{c.proto}\t{c.state}\t{c.local}\t{c.remote}\t{c.process}")
        else:
            panel(f"ACTIVE CONNECTIONS ({source})")
            if connections:
                for c in connections:
                    proc = f"  {paint(c.process, GRAY)}" if c.process else ""
                    print(f"    {paint(c.proto, CYAN):<5} {c.state:<12} {c.local:<22} -> {c.remote:<22}{proc}")
            else:
                warn(source)
            panel_end()
        return EXIT_OK

    interval = max(args.interval, 0.05)
    rounds = max(1, int(args.duration // interval)) if args.duration else 1
    for i in range(rounds):
        rates = netmon.sample_rates(interval=interval, iface_filter=args.interface)
        if args.raw:
            for r in rates:
                print(f"{r.name}\t{r.rx_bytes_per_sec:.0f}\t{r.tx_bytes_per_sec:.0f}")
        else:
            panel(f"TRAFFIC ({time.strftime('%H:%M:%S')})")
            if rates:
                for r in rates:
                    print(f"    {paint(r.name, GREEN, bold=True):<12} "
                          f"{paint('↓ ' + netmon.human_bytes(r.rx_bytes_per_sec), CYAN):<22} "
                          f"{paint('↑ ' + netmon.human_bytes(r.tx_bytes_per_sec), PINK)}")
            else:
                warn("No active network interfaces found (or /proc/net/dev unavailable).")
            panel_end()
        if i < rounds - 1:
            continue
    return EXIT_OK


# ==========================================================
#  IP-INTEL command
# ==========================================================
def cmd_ip(args: argparse.Namespace) -> int:
    target = None if args.me else args.target
    if target is None and not args.me:
        error("Provide an IP/host, or use --me to look up your own public IP.")
        return EXIT_ERROR
    try:
        report = ipintel.lookup(target, allow_online=not args.offline, timeout=args.timeout)
    except ValueError as exc:
        error(str(exc))
        return EXIT_ERROR

    if args.json:
        data = {
            "target": report.target,
            "offline": vars(report.offline) if report.offline else None,
            "online": vars(report.online) if report.online else None,
        }
        print(json.dumps(data, indent=2, default=str))
        return EXIT_OK

    if args.raw:
        off = report.offline
        on = report.online
        print(f"TARGET\t{report.target}")
        if off:
            print(f"PRIVATE\t{off.is_private}")
            print(f"REVERSE_DNS\t{off.reverse_dns or ''}")
        if on and on.ok:
            print(f"COUNTRY\t{on.country}")
            print(f"CITY\t{on.city}")
            print(f"ISP\t{on.isp}")
            print(f"ASN\t{on.asn}")
        return EXIT_OK

    panel(f"IP-INTEL: {report.target}")
    off = report.offline
    if off:
        kind = "Private / internal" if off.is_private else "Public"
        if off.is_loopback:
            kind = "Loopback (this device)"
        field_row("Type", f"IPv{off.version} · {kind}", GREEN)
        field_row("Reverse DNS", off.reverse_dns)
    else:
        warn("Not a plain IP address — showing online lookup only (if available).")

    on = report.online
    if report.online_attempted:
        if on and on.ok:
            field_row("Country", on.country)
            field_row("Region/City", f"{on.region} / {on.city}" if on.region or on.city else None)
            field_row("ISP", on.isp)
            field_row("Organization", on.org)
            field_row("ASN", on.asn)
            field_row("Timezone", on.timezone)
            if on.lat is not None and on.lon is not None:
                field_row("Coordinates", f"{on.lat}, {on.lon}")
            flags = []
            if on.is_mobile:
                flags.append("mobile network")
            if on.is_proxy:
                flags.append("known proxy/VPN")
            if on.is_hosting:
                flags.append("hosting/datacenter")
            if flags:
                field_row("Flags", ", ".join(flags), YELLOW)
        else:
            warn(f"Online lookup unavailable: {on.error if on else 'unknown error'}")
    else:
        warn("Online lookup skipped (--offline).")
    panel_end()
    return EXIT_OK


# ==========================================================
#  CLI
# ==========================================================
def build_parser() -> argparse.ArgumentParser:
    # A shared parent so --no-banner/--no-color work whether given before or
    # after the subcommand (argparse subparsers don't inherit the parent's
    # own arguments unless explicitly added via `parents=`).
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--no-banner", action="store_true", help="hide the banner")
    common.add_argument("--no-color", action="store_true", help="disable colors")

    parser = argparse.ArgumentParser(
        prog="dark_recon_suite",
        description="Wi-Fi info, local traffic monitoring, and IP intelligence.",
        epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        parents=[common],
    )
    parser.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command")

    p_wifi = sub.add_parser("wifi", parents=[common], help="WIFI-RECON: current connection + nearby networks")
    p_wifi.add_argument("--scan", action="store_true", help="also list visible nearby networks")
    p_wifi.add_argument("--limit", type=int, default=20, metavar="N", help="max networks to list (default: 20)")
    p_wifi.add_argument("--json", action="store_true", help="output JSON")
    p_wifi.add_argument("--raw", action="store_true", help="minimal tab-separated output")
    p_wifi.set_defaults(func=cmd_wifi, module_tag="WIFI-RECON")

    p_net = sub.add_parser("netmon", parents=[common], help="NET-MONITOR: local bandwidth and connections")
    p_net.add_argument("-i", "--interface", metavar="IFACE", help="only show this interface")
    p_net.add_argument("--interval", type=float, default=1.0, metavar="SEC", help="sample interval in seconds (default: 1)")
    p_net.add_argument("--duration", type=int, default=0, metavar="SEC", help="keep sampling for SEC seconds (default: one sample)")
    p_net.add_argument("--connections", action="store_true", help="list active connections instead of bandwidth")
    p_net.add_argument("--limit", type=int, default=50, metavar="N", help="max connections to list (default: 50)")
    p_net.add_argument("--raw", action="store_true", help="minimal tab-separated output")
    p_net.set_defaults(func=cmd_netmon, module_tag="NET-MONITOR")

    p_ip = sub.add_parser("ip", parents=[common], help="IP-INTEL: classify and look up an IP address")
    p_ip.add_argument("target", nargs="?", help="IP address or hostname to look up")
    p_ip.add_argument("--me", action="store_true", help="look up your own public IP")
    p_ip.add_argument("--offline", action="store_true", help="skip the online geolocation lookup")
    p_ip.add_argument("-t", "--timeout", type=float, default=4.0, metavar="SEC", help="online lookup timeout (default: 4)")
    p_ip.add_argument("--json", action="store_true", help="output JSON")
    p_ip.add_argument("--raw", action="store_true", help="minimal tab-separated output")
    p_ip.set_defaults(func=cmd_ip, module_tag="IP-INTEL")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    argv = sys.argv[1:] if argv is None else argv

    if not argv:
        init_color()
        banner()
        parser.print_help()
        return EXIT_OK

    args = parser.parse_args(argv)
    init_color(force_off=getattr(args, "no_color", False) or getattr(args, "raw", False))

    if not getattr(args, "command", None):
        banner()
        parser.print_help()
        return EXIT_OK

    if not getattr(args, "raw", False) and not getattr(args, "json", False) and not args.no_banner:
        banner(getattr(args, "module_tag", None))

    try:
        return args.func(args)
    except KeyboardInterrupt:
        raise
    except Exception as exc:  # last-resort guard so the CLI never stack-traces at the user
        error(f"Unexpected error: {exc}")
        return EXIT_ERROR


def _use_utf8_streams() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


if __name__ == "__main__":
    _use_utf8_streams()
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n  Interrupted by user.", file=sys.stderr)
        sys.exit(EXIT_INTERRUPTED)
    except BrokenPipeError:
        sys.exit(EXIT_OK)
