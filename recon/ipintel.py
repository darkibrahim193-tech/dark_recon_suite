"""IP-INTEL: IP address information.

Offline: classifies an address (private/public/loopback/reserved) using the
standard library's `ipaddress` module, and attempts a reverse-DNS lookup
(the same PTR lookup any DNS resolver already performs).

Online (optional, best-effort): queries a free public JSON API
(ip-api.com) for geolocation/ISP/ASN — the same kind of information any
"what is my IP" website shows. This is read-only lookup of publicly
published registration data; it does not touch the target host at all.
"""
from __future__ import annotations

import ipaddress
import json
import socket
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from dataclasses import dataclass, field

ONLINE_ENDPOINT = (
    "http://ip-api.com/json/{target}"
    "?fields=status,message,query,country,regionName,city,zip,lat,lon,"
    "timezone,isp,org,as,reverse,mobile,proxy,hosting"
)
MY_PUBLIC_IP_ENDPOINT = "https://api.ipify.org?format=json"


@dataclass
class OfflineInfo:
    address: str
    version: int
    is_private: bool
    is_loopback: bool
    is_multicast: bool
    is_reserved: bool
    is_link_local: bool
    reverse_dns: str | None = None


@dataclass
class OnlineInfo:
    ok: bool
    country: str = ""
    region: str = ""
    city: str = ""
    zip_code: str = ""
    lat: float | None = None
    lon: float | None = None
    timezone: str = ""
    isp: str = ""
    org: str = ""
    asn: str = ""
    is_mobile: bool | None = None
    is_proxy: bool | None = None
    is_hosting: bool | None = None
    error: str = ""


@dataclass
class IpReport:
    target: str
    offline: OfflineInfo | None
    online: OnlineInfo | None
    online_attempted: bool


def reverse_dns(ip: str, timeout: float = 2.0) -> str | None:
    """PTR lookup with a hard timeout (socket.gethostbyaddr has none of its own)."""
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(socket.gethostbyaddr, ip)
        try:
            hostname, _, _ = future.result(timeout=timeout)
            return hostname
        except (FutureTimeout, OSError, socket.herror, socket.gaierror):
            return None


def classify(ip: str) -> OfflineInfo:
    addr = ipaddress.ip_address(ip)
    return OfflineInfo(
        address=str(addr),
        version=addr.version,
        is_private=addr.is_private,
        is_loopback=addr.is_loopback,
        is_multicast=addr.is_multicast,
        is_reserved=addr.is_reserved,
        is_link_local=addr.is_link_local,
        reverse_dns=reverse_dns(str(addr)),
    )


def _fetch_json(url: str, timeout: float) -> dict | None:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:  # noqa: S310 - fixed http(s) endpoints only
            return json.loads(resp.read().decode("utf-8", errors="replace"))
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
        return None


def my_public_ip(timeout: float = 4.0) -> str | None:
    data = _fetch_json(MY_PUBLIC_IP_ENDPOINT, timeout)
    return data.get("ip") if data else None


def online_lookup(ip: str, timeout: float = 4.0) -> OnlineInfo:
    data = _fetch_json(ONLINE_ENDPOINT.format(target=ip), timeout)
    if not data:
        return OnlineInfo(False, error="Lookup service unreachable (no internet, or request timed out).")
    if data.get("status") != "success":
        return OnlineInfo(False, error=data.get("message", "lookup failed"))
    return OnlineInfo(
        True,
        country=data.get("country", ""),
        region=data.get("regionName", ""),
        city=data.get("city", ""),
        zip_code=data.get("zip", ""),
        lat=data.get("lat"),
        lon=data.get("lon"),
        timezone=data.get("timezone", ""),
        isp=data.get("isp", ""),
        org=data.get("org", ""),
        asn=data.get("as", ""),
        is_mobile=data.get("mobile"),
        is_proxy=data.get("proxy"),
        is_hosting=data.get("hosting"),
    )


def lookup(target: str | None, allow_online: bool = True, timeout: float = 4.0) -> IpReport:
    """Build a full report for `target`. `target=None` means "my own public IP"."""
    if target is None:
        if not allow_online:
            raise ValueError("Determining your own public IP requires internet access (offline mode was requested).")
        resolved = my_public_ip(timeout)
        if not resolved:
            return IpReport("(unknown)", None, OnlineInfo(False, error="Could not determine your public IP."), True)
        target = resolved

    try:
        offline = classify(target)
    except ValueError:
        offline = None  # not a plain IP (e.g. a hostname) — online lookup can still resolve it

    online = online_lookup(target, timeout) if allow_online else None
    return IpReport(target=target, offline=offline, online=online, online_attempted=allow_online)
