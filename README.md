<div align="center">

<img src="logo.jpg" alt="DARK IBRAHIM Logo" width="400">

# DARK RECON SUITE v4.0.4

**Cyber Security Expert & Bug Hunter**

![Python](https://img.shields.io/badge/python-3.8%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Version](https://img.shields.io/badge/version-4.0.4-orange)
![Role](https://img.shields.io/badge/Cyber%20Security%20Expert%20%26%20Bug%20Hunter-red)
[![GitHub](https://img.shields.io/badge/GitHub-darkibrahim193--tech-black?logo=github)](https://github.com/darkibrahim193-tech)
[![Facebook](https://img.shields.io/badge/Facebook-DARK%20IBRAHIM-blue?logo=facebook)](https://www.facebook.com/profile.php?id=61580661413217)

```
Developer : DARK IBRAHIM
Title     : Cyber Security Expert & Bug Hunter
GitHub    : https://github.com/darkibrahim193-tech
Facebook  : https://www.facebook.com/profile.php?id=61580661413217
```

</div>

**DARK RECON SUITE** is a single, professional command-line toolkit bundling three read-only reconnaissance modules, built to run identically on **Termux, rootless NetHunter, Kali Linux, and Arch Linux (ARM64/AMD64)**.

| Module | What it does |
| --- | --- |
| **WIFI-RECON** | Shows your current Wi-Fi connection and (optionally) nearby visible networks |
| **NET-MONITOR** | Shows your own device's bandwidth use and active connections |
| **IP-INTEL** | Classifies an IP address and optionally looks up its geolocation/ISP |

## Why this is safe to run anywhere

Every module is strictly **read-only** and only looks at information that is already visible to your own device, or publicly broadcast/published:

- **WIFI-RECON** reads beacon frames nearby access points already broadcast to everyone (the same list your phone's Wi-Fi picker shows) and your own connection details. No deauthentication, no handshake capture, no password attacks, no connecting to networks you don't have credentials for.
- **NET-MONITOR** reads `/proc/net/dev` (interface byte counters) and your OS's own connection list (`ss`/`netstat`) — the same data any user on the device can already see. No packet capture, no sniffing of other devices' traffic.
- **IP-INTEL** classifies an address locally (`ipaddress` module) and does a reverse-DNS lookup (a normal DNS PTR query). The optional online step queries a free public API (`ip-api.com`) for the same kind of geolocation data any "what is my IP" website shows — it never touches the target host itself.

## Requirements

- Python 3.8 or newer. No third-party Python packages — standard library only.
- Optional external tools (each module falls back and explains what's missing if absent):
  - `nmcli` (NetworkManager) for WIFI-RECON on Linux — or the **Termux:API** app on Android.
  - `ss` (iproute2) or `netstat` (net-tools) for NET-MONITOR's connection list.
  - An internet connection for IP-INTEL's optional online lookup (works fully offline otherwise).

## Installation

```bash
git clone https://github.com/darkibrahim193-tech/dark_recon_suite.git
cd dark_recon_suite
chmod +x install.sh run.sh
./install.sh
```

`install.sh` detects your platform and installs Python plus the optional helper tools with the right package manager (`pkg` for Termux/NetHunter, `apt` for Kali/Debian, `pacman` for Arch).

## Quick start

```bash
# WIFI-RECON: current connection
./run.sh wifi

# WIFI-RECON: also list nearby networks, as JSON
./run.sh wifi --scan --json

# NET-MONITOR: one bandwidth sample per interface
./run.sh netmon

# NET-MONITOR: sample every 2s for 10s on one interface
./run.sh netmon --interface wlan0 --interval 2 --duration 10

# NET-MONITOR: list active connections
./run.sh netmon --connections

# IP-INTEL: look up an address (online + offline)
./run.sh ip 8.8.8.8

# IP-INTEL: your own public IP
./run.sh ip --me

# IP-INTEL: offline only, no network request
./run.sh ip 192.168.1.1 --offline
```

## Usage

```
dark_recon_suite.py [--no-banner] [--no-color] [-V] {wifi,netmon,ip} ...
```

### `wifi` — WIFI-RECON

| Option | Description |
| --- | --- |
| `--scan` | Also list visible nearby networks |
| `--limit N` | Max networks to list (default: 20) |
| `--json` | Output JSON |
| `--raw` | Minimal tab-separated output |

### `netmon` — NET-MONITOR

| Option | Description |
| --- | --- |
| `-i`, `--interface IFACE` | Only show this interface |
| `--interval SEC` | Sample interval in seconds (default: 1) |
| `--duration SEC` | Keep sampling for SEC seconds (default: one sample) |
| `--connections` | List active connections instead of bandwidth |
| `--limit N` | Max connections to list (default: 50) |
| `--raw` | Minimal tab-separated output |

### `ip` — IP-INTEL

| Option | Description |
| --- | --- |
| `target` | IP address or hostname to look up |
| `--me` | Look up your own public IP |
| `--offline` | Skip the online geolocation lookup |
| `-t`, `--timeout SEC` | Online lookup timeout (default: 4) |
| `--json` | Output JSON |
| `--raw` | Minimal tab-separated output |

Global flags (`--no-banner`, `--no-color`, `-V`/`--version`) work both before and after the subcommand name.

## Example output

```
╭──────────────────────────────────────────────────────────────────╮
│                 ██████╗  █████╗ ██████╗ ██╗  ██╗                 │
│                 ██╔══██╗██╔══██╗██╔══██╗██║ ██╔╝                 │
│                 ██║  ██║███████║██████╔╝█████╔╝                  │
│                 ██║  ██║██╔══██║██╔══██╗██╔═██╗                  │
│                 ██████╔╝██║  ██║██║  ██║██║  ██╗                 │
│                 ╚═════╝ ╚═╝  ╚═╝╚═╝  ╚═╝╚═╝  ╚═╝                 │
│                      R E C O N   S U I T E                       │
│             WIFI-RECON  ·  NET-MONITOR  ·  IP-INTEL              │
├──────────────────────────────────────────────────────────────────┤
│ ◈ AUTHOR   : DARK IBRAHIM                                        │
│ ◈ ROLE     : Cyber Security Expert                               │
│ ◈ VERSION  : v4.0.4                                              │
│ ◈ LICENSE  : MIT                                                 │
│ ◈ MODULE   : IP-INTEL                                            │
╰──────────────────────────────────────────────────────────────────╯

  ╭─── IP-INTEL: 8.8.8.8 ──────────────────────────────────────────
    Type:                  IPv4 · Public
    Reverse DNS:           dns.google
    Country:               United States
    ISP:                   Google LLC
    ASN:                   AS15169 Google LLC
  ╰─────────────────────────────────────────────────────────────
```

## Project layout

```
dark_recon_suite/
├── dark_recon_suite.py       # CLI entry point, banner, subcommands
├── logo.jpg                  # DARK IBRAHIM banner / logo
├── recon/
│   ├── __init__.py            # version + package info
│   ├── platform_utils.py     # platform detection + safe subprocess runner
│   ├── wifi.py                # WIFI-RECON
│   ├── netmon.py              # NET-MONITOR
│   └── ipintel.py             # IP-INTEL
├── test_dark_recon_suite.py   # 56 tests, fully mocked (no real network/Wi-Fi needed)
├── install.sh
├── run.sh
├── LICENSE
└── README.md
```

## Running the tests

```bash
python3 -m unittest -v
```

All tests mock every subprocess call, socket call, and HTTP request — they run the same with no Wi-Fi hardware, no root, and no internet connection.

## License and disclaimer

Released under the [MIT License](LICENSE).

This tool is strictly for educational purposes and authorized penetration testing only. DARK IBRAHIM is not responsible for any misuse.

---

<div align="center">

Made by **DARK IBRAHIM** - Cyber Security Expert & Bug Hunter - [GitHub](https://github.com/darkibrahim193-tech) - [Facebook](https://www.facebook.com/profile.php?id=61580661413217)

</div>
