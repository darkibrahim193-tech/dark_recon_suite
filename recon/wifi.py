"""WIFI-RECON: read-only Wi-Fi network information.

Everything here reads information your own device already has, or that is
publicly broadcast by nearby access points in their beacon frames (the
same data your phone's Wi-Fi picker shows you). There is no deauthentication,
no handshake capture, no password attack, and no connecting to networks you
don't already have credentials for.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from .platform_utils import detect_platform, run


@dataclass
class WifiInfo:
    connected: bool
    ssid: str | None = None
    bssid: str | None = None
    signal: str | None = None
    frequency: str | None = None
    channel: str | None = None
    security: str | None = None
    link_speed: str | None = None
    source: str = ""
    note: str = ""


@dataclass
class VisibleNetwork:
    ssid: str
    bssid: str = ""
    channel: str = ""
    signal: str = ""
    security: str = ""


def _current_termux() -> WifiInfo:
    result = run(["termux-wifi-connectioninfo"])
    if not result.ok:
        return WifiInfo(False, note=f"termux-api not available ({result.reason}). "
                                     "Install the Termux:API app and `pkg install termux-api`.")
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        return WifiInfo(False, note="Could not parse termux-wifi-connectioninfo output.")
    ssid = (data.get("ssid") or "").strip('"')
    if not ssid or ssid == "<unknown ssid>":
        return WifiInfo(False, note="Not connected to a Wi-Fi network.")
    return WifiInfo(
        True,
        ssid=ssid,
        bssid=data.get("bssid"),
        signal=f"{data.get('rssi')} dBm" if data.get("rssi") is not None else None,
        frequency=f"{data.get('frequency')} MHz" if data.get("frequency") else None,
        link_speed=f"{data.get('link_speed')} Mbps" if data.get("link_speed") else None,
        source="termux-wifi-connectioninfo",
    )


def _scan_termux(limit: int) -> tuple[list[VisibleNetwork], str]:
    result = run(["termux-wifi-scaninfo"], timeout=10)
    if not result.ok:
        return [], f"termux-api not available ({result.reason})"
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        return [], "Could not parse termux-wifi-scaninfo output."
    networks = []
    for entry in data[:limit]:
        networks.append(VisibleNetwork(
            ssid=(entry.get("ssid") or "(hidden)").strip('"'),
            bssid=entry.get("bssid", ""),
            channel=str(entry.get("channel_width", "")),
            signal=f"{entry.get('rssi')} dBm" if entry.get("rssi") is not None else "",
            security=entry.get("capabilities", ""),
        ))
    return networks, "termux-wifi-scaninfo"


def _current_nmcli() -> WifiInfo:
    result = run(["nmcli", "-t", "-f", "IN-USE,SSID,BSSID,CHAN,FREQ,RATE,SIGNAL,SECURITY", "dev", "wifi"])
    if not result.ok:
        return WifiInfo(False, note=f"nmcli not available ({result.reason}). "
                                     "Install NetworkManager, or try iwconfig as a fallback.")
    for line in result.stdout.splitlines():
        # nmcli escapes ':' inside BSSID as '\:', which also splits on our
        # delimiter — undo the escape first so split(":") stays correct.
        unescaped = line.replace("\\:", "\x00")
        parts = unescaped.split(":")
        if not parts or not parts[0].startswith("*"):
            continue
        parts = [p.replace("\x00", ":") for p in parts]
        if len(parts) < 8:
            continue
        _, ssid, bssid, chan, freq, rate, signal, security = parts[:8]
        return WifiInfo(
            True, ssid=ssid, bssid=bssid, channel=chan, frequency=freq,
            link_speed=rate, signal=f"{signal}%", security=security or "Open",
            source="nmcli",
        )
    return WifiInfo(False, note="nmcli reports no active Wi-Fi connection.")


def _scan_nmcli(limit: int) -> tuple[list[VisibleNetwork], str]:
    run(["nmcli", "dev", "wifi", "rescan"], timeout=8)  # best-effort refresh, ignore failure
    result = run(["nmcli", "-t", "-f", "SSID,BSSID,CHAN,SIGNAL,SECURITY", "dev", "wifi", "list"], timeout=8)
    if not result.ok:
        return [], f"nmcli not available ({result.reason})"
    networks = []
    for line in result.stdout.splitlines():
        unescaped = line.replace("\\:", "\x00")
        parts = [p.replace("\x00", ":") for p in unescaped.split(":")]
        if len(parts) < 5:
            continue
        ssid, bssid, chan, signal, security = parts[:5]
        networks.append(VisibleNetwork(
            ssid=ssid or "(hidden)", bssid=bssid, channel=chan,
            signal=f"{signal}%", security=security or "Open",
        ))
        if len(networks) >= limit:
            break
    return networks, "nmcli"


_IWCONFIG_SSID = re.compile(r'ESSID:"([^"]*)"')
_IWCONFIG_FREQ = re.compile(r"Frequency:([\d.]+ \wHz)")
_IWCONFIG_SIGNAL = re.compile(r"Signal level=(-?\d+ dBm)")
_IWCONFIG_BSSID = re.compile(r"Access Point: ([0-9A-Fa-f:]{17})")


def _current_iwconfig() -> WifiInfo:
    result = run(["iwconfig"], timeout=5)
    if not result.ok:
        return WifiInfo(False, note=f"iwconfig not available ({result.reason}).")
    ssid_match = _IWCONFIG_SSID.search(result.stdout)
    if not ssid_match or not ssid_match.group(1):
        return WifiInfo(False, note="iwconfig reports no associated Wi-Fi network.")
    freq = _IWCONFIG_FREQ.search(result.stdout)
    signal = _IWCONFIG_SIGNAL.search(result.stdout)
    bssid = _IWCONFIG_BSSID.search(result.stdout)
    return WifiInfo(
        True, ssid=ssid_match.group(1),
        frequency=freq.group(1) if freq else None,
        signal=signal.group(1) if signal else None,
        bssid=bssid.group(1) if bssid else None,
        source="iwconfig",
    )


def current_connection(platform_name: str | None = None) -> WifiInfo:
    platform_name = platform_name or detect_platform()
    if platform_name == "termux":
        return _current_termux()
    if platform_name == "android":
        return _current_termux()
    info = _current_nmcli()
    if info.connected or "not available" not in info.note:
        return info
    return _current_iwconfig()


def scan_networks(platform_name: str | None = None, limit: int = 20) -> tuple[list[VisibleNetwork], str]:
    platform_name = platform_name or detect_platform()
    if platform_name == "termux":
        return _scan_termux(limit)
    if platform_name == "android":
        return _scan_termux(limit)
    networks, source = _scan_nmcli(limit)
    if networks or "not available" not in source:
        return networks, source
    return [], ("Passive scanning needs nmcli (Linux) or the Termux:API app (Android). "
                "iwlist/iw scanning typically needs root and was intentionally not used here.")
