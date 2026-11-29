"""NET-MONITOR: local network traffic monitoring.

This reports bandwidth use and open connections on *your own device* —
reading `/proc/net/dev` (interface byte counters, available to any user)
and `ss`/`netstat` (the same connection list any user can already see).
There is no packet capture and no sniffing of other devices' traffic; this
tool cannot see anything that isn't already visible to the OS itself.
"""
from __future__ import annotations

import time
import re
from dataclasses import dataclass

from .platform_utils import run

PROC_NET_DEV = "/proc/net/dev"


@dataclass
class InterfaceCounters:
    name: str
    rx_bytes: int
    tx_bytes: int
    rx_packets: int
    tx_packets: int


@dataclass
class InterfaceRate:
    name: str
    rx_bytes_per_sec: float
    tx_bytes_per_sec: float


@dataclass
class Connection:
    proto: str
    local: str
    remote: str
    state: str
    process: str = ""


def read_interfaces() -> dict[str, InterfaceCounters]:
    """Read interface counters from /proc/net/dev, with an ip -s link fallback."""
    interfaces: dict[str, InterfaceCounters] = {}

    try:
        with open(PROC_NET_DEV, encoding="utf-8") as fh:
            lines = fh.readlines()

        for line in lines[2:]:
            if ":" not in line:
                continue
            name, rest = line.split(":", 1)
            name = name.strip()
            fields = rest.split()
            if len(fields) < 16:
                continue

            interfaces[name] = InterfaceCounters(
                name=name,
                rx_bytes=int(fields[0]),
                rx_packets=int(fields[1]),
                tx_bytes=int(fields[8]),
                tx_packets=int(fields[9]),
            )

        if interfaces:
            return interfaces
    except (OSError, ValueError):
        pass

    # Fallback: some Android environments expose counters through ip.
    result = run(["ip", "-s", "link"], timeout=5)
    if not result.ok:
        return interfaces

    current = None
    section = None

    for line in result.stdout.splitlines():
        header = re.match(r"^\d+:\s+([^:@]+)", line)
        if header:
            current = header.group(1)
            section = None
            continue

        if current is None:
            continue

        stripped = line.strip().lower()
        if stripped.startswith("rx:"):
            section = "rx"
            continue
        if stripped.startswith("tx:"):
            section = "tx"
            continue

        fields = stripped.split()
        if section and len(fields) >= 2 and fields[0].isdigit():
            counters = interfaces.setdefault(
                current,
                InterfaceCounters(current, 0, 0, 0, 0)
            )
            if section == "rx":
                counters.rx_bytes = int(fields[0])
                counters.rx_packets = int(fields[1])
            else:
                counters.tx_bytes = int(fields[0])
                counters.tx_packets = int(fields[1])

    return interfaces


def sample_rates(interval: float = 1.0, iface_filter: str | None = None) -> list[InterfaceRate]:
    """Take two snapshots `interval` seconds apart and compute bytes/sec per interface."""
    interval = max(0.05, interval)
    before = read_interfaces()
    time.sleep(interval)
    after = read_interfaces()
    rates = []
    for name, counters_after in after.items():
        if iface_filter and name != iface_filter:
            continue
        if name == "lo":
            continue
        counters_before = before.get(name)
        if not counters_before:
            continue
        rx_delta = max(0, counters_after.rx_bytes - counters_before.rx_bytes)
        tx_delta = max(0, counters_after.tx_bytes - counters_before.tx_bytes)
        rates.append(InterfaceRate(name, rx_delta / interval, tx_delta / interval))
    return sorted(rates, key=lambda r: r.name)


def human_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f} {unit}/s"
        n /= 1024
    return f"{n:.1f} TB/s"


def _parse_ss_line(line: str) -> Connection | None:
    # ss -tunap output columns: Netid State Recv-Q Send-Q Local:Port Peer:Port [Process]
    parts = line.split()
    if len(parts) < 6 or parts[0] not in ("tcp", "udp"):
        return None
    proto, state = parts[0], parts[1]
    local, remote = parts[4], parts[5]
    process = ""
    if len(parts) > 6:
        joined = " ".join(parts[6:])
        if "users:" in joined:
            process = joined.split("users:", 1)[1].strip("()")
    return Connection(proto=proto, local=local, remote=remote, state=state, process=process)


def list_connections(limit: int = 50) -> tuple[list[Connection], str]:
    """List current TCP/UDP connections (same data `ss`/`netstat` already shows)."""
    result = run(["ss", "-tunap"], timeout=5)
    source = "ss -tunap"
    if not result.ok:
        result = run(["ss", "-tuna"], timeout=5)  # without -p (no root/CAP_SYS_PTRACE needed)
        source = "ss -tuna (process names need root)"
    if not result.ok:
        result = run(["netstat", "-tunap"], timeout=5)
        source = "netstat -tunap"
    if not result.ok:
        return [], f"No connection-listing tool available ({result.reason})"
    connections = []
    for line in result.stdout.splitlines()[1:]:
        conn = _parse_ss_line(line)
        if conn:
            connections.append(conn)
        if len(connections) >= limit:
            break
    return connections, source
