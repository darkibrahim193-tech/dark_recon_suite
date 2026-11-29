"""Unit tests for DARK RECON SUITE. Run with: python3 -m unittest -v

Every external command and network call is mocked — these tests run the
same offline, on any platform, with no Wi-Fi hardware or internet needed.
"""
from __future__ import annotations

import contextlib
import io
import json
import socket
import unittest
from unittest import mock

import dark_recon_suite as cli
from recon import ipintel, netmon, platform_utils, wifi
from recon.platform_utils import CommandResult


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(list(argv))
    return code, out.getvalue(), err.getvalue()


# ==========================================================
#  platform_utils.py
# ==========================================================
class PlatformUtilsTests(unittest.TestCase):
    @mock.patch("shutil.which", return_value=None)
    def test_run_missing_binary(self, _mock_which):
        result = platform_utils.run(["nonexistent-binary"])
        self.assertFalse(result.ok)
        self.assertIn("not installed", result.reason)

    @mock.patch("shutil.which", return_value="/usr/bin/echo")
    @mock.patch("subprocess.run")
    def test_run_success(self, mock_run, _mock_which):
        mock_run.return_value = mock.Mock(returncode=0, stdout="hello\n", stderr="")
        result = platform_utils.run(["echo", "hello"])
        self.assertTrue(result.ok)
        self.assertEqual(result.stdout, "hello\n")

    @mock.patch("shutil.which", return_value="/usr/bin/sleep")
    @mock.patch("subprocess.run", side_effect=__import__("subprocess").TimeoutExpired("sleep", 1))
    def test_run_timeout(self, _mock_run, _mock_which):
        result = platform_utils.run(["sleep", "99"], timeout=1)
        self.assertFalse(result.ok)
        self.assertIn("timed out", result.reason)

    @mock.patch.dict("os.environ", {"TERMUX_VERSION": "0.118"})
    def test_detect_termux_via_env(self):
        self.assertEqual(platform_utils.detect_platform(), "termux")

    @mock.patch.dict("os.environ", {}, clear=True)
    @mock.patch("os.path.isdir", return_value=False)
    @mock.patch("builtins.open", mock.mock_open(read_data='ID=kali\nNAME="Kali"\n'))
    @mock.patch("subprocess.run")
    def test_detect_kali(self, mock_run, _mock_isdir):
        mock_run.return_value = mock.Mock(
            returncode=0, stdout="Linux test-kernel x86_64 GNU/Linux"
        )
        self.assertEqual(platform_utils.detect_platform(), "kali")

    @mock.patch.dict("os.environ", {}, clear=True)
    @mock.patch("os.path.isdir", return_value=False)
    @mock.patch("builtins.open", side_effect=OSError)
    @mock.patch("shutil.which", return_value="/usr/bin/nmcli")
    @mock.patch("subprocess.run")
    def test_detect_linux_fallback(self, mock_run, _mock_which, _mock_open, _mock_isdir):
        mock_run.return_value = mock.Mock(
            returncode=0, stdout="Linux test-kernel x86_64 GNU/Linux"
        )
        self.assertEqual(platform_utils.detect_platform(), "linux")


# ==========================================================
#  wifi.py
# ==========================================================
class WifiTests(unittest.TestCase):
    @mock.patch("recon.wifi.run")
    def test_termux_connected(self, mock_run):
        mock_run.return_value = CommandResult(
            True, stdout=json.dumps({"ssid": '"HomeNet"', "bssid": "aa:bb", "rssi": -55, "frequency": 5180})
        )
        info = wifi._current_termux()
        self.assertTrue(info.connected)
        self.assertEqual(info.ssid, "HomeNet")
        self.assertEqual(info.signal, "-55 dBm")

    @mock.patch("recon.wifi.run")
    def test_termux_not_connected(self, mock_run):
        mock_run.return_value = CommandResult(True, stdout=json.dumps({"ssid": "<unknown ssid>"}))
        info = wifi._current_termux()
        self.assertFalse(info.connected)

    @mock.patch("recon.wifi.run")
    def test_termux_api_missing(self, mock_run):
        mock_run.return_value = CommandResult(False, reason="'termux-wifi-connectioninfo' is not installed")
        info = wifi._current_termux()
        self.assertFalse(info.connected)
        self.assertIn("Termux:API", info.note)

    @mock.patch("recon.wifi.run")
    def test_nmcli_current_connection_parses_active_line(self, mock_run):
        line = "*:MyWifi:AA\\:BB\\:CC\\:DD\\:EE\\:FF:6:2437 MHz:130 Mbit/s:78:WPA2"
        mock_run.return_value = CommandResult(True, stdout=line)
        info = wifi._current_nmcli()
        self.assertTrue(info.connected)
        self.assertEqual(info.ssid, "MyWifi")
        self.assertEqual(info.bssid, "AA:BB:CC:DD:EE:FF")
        self.assertEqual(info.signal, "78%")

    @mock.patch("recon.wifi.run")
    def test_nmcli_no_active_connection(self, mock_run):
        mock_run.return_value = CommandResult(True, stdout="")
        info = wifi._current_nmcli()
        self.assertFalse(info.connected)

    @mock.patch("recon.wifi.run")
    def test_nmcli_not_installed(self, mock_run):
        mock_run.return_value = CommandResult(False, reason="'nmcli' is not installed")
        info = wifi._current_nmcli()
        self.assertFalse(info.connected)
        self.assertIn("nmcli not available", info.note)

    def test_iwconfig_parses_ssid(self):
        sample = (
            'wlan0     IEEE 802.11  ESSID:"CoffeeShop"  \n'
            '          Access Point: 11:22:33:44:55:66   \n'
            '          Frequency:2.437 GHz\n'
            '          Signal level=-62 dBm\n'
        )
        with mock.patch("recon.wifi.run", return_value=CommandResult(True, stdout=sample)):
            info = wifi._current_iwconfig()
        self.assertTrue(info.connected)
        self.assertEqual(info.ssid, "CoffeeShop")
        self.assertEqual(info.bssid, "11:22:33:44:55:66")
        self.assertEqual(info.signal, "-62 dBm")

    @mock.patch("recon.wifi._scan_nmcli", return_value=([], "nmcli not available (missing)"))
    def test_scan_networks_no_backend(self, _mock_scan):
        networks, source = wifi.scan_networks("linux", limit=5)
        self.assertEqual(networks, [])
        self.assertIn("Passive scanning needs", source)

    @mock.patch("recon.wifi.run")
    def test_scan_nmcli_respects_limit(self, mock_run):
        lines = "\n".join(f"AP{i}:AA:BB:CC:DD:EE:0{i}:6:70:WPA2" for i in range(5))
        mock_run.side_effect = [CommandResult(True, stdout=""), CommandResult(True, stdout=lines)]
        networks, source = wifi._scan_nmcli(limit=3)
        self.assertEqual(len(networks), 3)
        self.assertEqual(source, "nmcli")


# ==========================================================
#  netmon.py
# ==========================================================
PROC_NET_DEV_SAMPLE = """\
Inter-|   Receive                                                |  Transmit
 face |bytes    packets errs drop fifo frame compressed multicast|bytes    packets errs drop fifo colls carrier compressed
    lo:  100       1    0    0    0     0          0         0      100       1    0    0    0     0       0          0
  eth0: 2000      20    0    0    0     0          0         0     1000      10    0    0    0     0       0          0
"""


class NetMonTests(unittest.TestCase):
    def test_read_interfaces_parses_proc_net_dev(self):
        with mock.patch("builtins.open", mock.mock_open(read_data=PROC_NET_DEV_SAMPLE)):
            interfaces = netmon.read_interfaces()
        self.assertIn("eth0", interfaces)
        self.assertEqual(interfaces["eth0"].rx_bytes, 2000)
        self.assertEqual(interfaces["eth0"].tx_bytes, 1000)
        self.assertIn("lo", interfaces)

    def test_read_interfaces_missing_file_returns_empty(self):
        with mock.patch("builtins.open", side_effect=OSError), \
             mock.patch("recon.netmon.run", return_value=CommandResult(False, reason="not installed")):
            self.assertEqual(netmon.read_interfaces(), {})

    def test_read_interfaces_ip_link_fallback(self):
        ip_sample = (
            "1: lo: <LOOPBACK,UP> mtu 65536 qdisc noqueue state UNKNOWN\n"
            "    link/loopback 00:00:00:00:00:00 brd 00:00:00:00:00:00\n"
            "    RX: bytes  packets  errors  dropped overrun mcast\n"
            "    100  1  0  0  0  0\n"
            "    TX: bytes  packets  errors  dropped carrier collsns\n"
            "    200  2  0  0  0  0\n"
            "2: eth0: <BROADCAST,MULTICAST,UP> mtu 1500 qdisc fq_codel state UP\n"
            "    link/ether aa:bb:cc:dd:ee:ff brd ff:ff:ff:ff:ff:ff\n"
            "    RX: bytes  packets  errors  dropped overrun mcast\n"
            "    5000  50  0  0  0  0\n"
            "    TX: bytes  packets  errors  dropped carrier collsns\n"
            "    3000  30  0  0  0  0\n"
        )
        with mock.patch("builtins.open", side_effect=OSError), \
             mock.patch("recon.netmon.run", return_value=CommandResult(True, stdout=ip_sample)):
            interfaces = netmon.read_interfaces()
        self.assertEqual(interfaces["eth0"].rx_bytes, 5000)
        self.assertEqual(interfaces["eth0"].tx_bytes, 3000)
        self.assertEqual(interfaces["eth0"].rx_packets, 50)
        self.assertEqual(interfaces["lo"].rx_bytes, 100)
        self.assertEqual(interfaces["lo"].tx_bytes, 200)

    def test_sample_rates_computes_delta_and_excludes_loopback(self):
        before = {
            "eth0": netmon.InterfaceCounters("eth0", 1000, 500, 10, 5),
            "lo": netmon.InterfaceCounters("lo", 100, 100, 1, 1),
        }
        after = {
            "eth0": netmon.InterfaceCounters("eth0", 3000, 1500, 20, 10),
            "lo": netmon.InterfaceCounters("lo", 200, 200, 2, 2),
        }
        with mock.patch("recon.netmon.read_interfaces", side_effect=[before, after]), \
             mock.patch("time.sleep"):
            rates = netmon.sample_rates(interval=1.0)
        self.assertEqual(len(rates), 1)  # lo excluded
        self.assertEqual(rates[0].name, "eth0")
        self.assertEqual(rates[0].rx_bytes_per_sec, 2000.0)
        self.assertEqual(rates[0].tx_bytes_per_sec, 1000.0)

    def test_sample_rates_filters_by_interface(self):
        before = {"eth0": netmon.InterfaceCounters("eth0", 0, 0, 0, 0),
                  "wlan0": netmon.InterfaceCounters("wlan0", 0, 0, 0, 0)}
        after = {"eth0": netmon.InterfaceCounters("eth0", 100, 50, 1, 1),
                 "wlan0": netmon.InterfaceCounters("wlan0", 200, 100, 2, 2)}
        with mock.patch("recon.netmon.read_interfaces", side_effect=[before, after]), \
             mock.patch("time.sleep"):
            rates = netmon.sample_rates(interval=1.0, iface_filter="wlan0")
        self.assertEqual([r.name for r in rates], ["wlan0"])

    def test_sample_rates_zero_interval_does_not_crash(self):
        before = {"eth0": netmon.InterfaceCounters("eth0", 0, 0, 0, 0)}
        after = {"eth0": netmon.InterfaceCounters("eth0", 100, 50, 1, 1)}
        with mock.patch("recon.netmon.read_interfaces", side_effect=[before, after]), \
             mock.patch("time.sleep"):
            rates = netmon.sample_rates(interval=0)
        self.assertEqual(len(rates), 1)
        self.assertEqual(rates[0].name, "eth0")

    def test_human_bytes_scales_units(self):
        self.assertEqual(netmon.human_bytes(500), "500.0 B/s")
        self.assertIn("KB/s", netmon.human_bytes(2048))
        self.assertIn("MB/s", netmon.human_bytes(5 * 1024 * 1024))

    def test_parse_ss_line_extracts_fields(self):
        line = 'tcp   ESTAB 0 0 10.0.0.5:22 10.0.0.9:51234 users:(("sshd",pid=123,fd=4))'
        conn = netmon._parse_ss_line(line)
        self.assertEqual(conn.proto, "tcp")
        self.assertEqual(conn.state, "ESTAB")
        self.assertIn("sshd", conn.process)

    def test_parse_ss_line_ignores_header(self):
        self.assertIsNone(netmon._parse_ss_line("Netid State Recv-Q Send-Q Local Peer"))

    @mock.patch("recon.netmon.run")
    def test_list_connections_falls_back_without_root(self, mock_run):
        mock_run.side_effect = [
            CommandResult(False, reason="permission denied"),
            CommandResult(True, stdout="Netid State Recv-Q Send-Q Local Peer\ntcp ESTAB 0 0 1.1.1.1:80 2.2.2.2:443"),
        ]
        connections, source = netmon.list_connections()
        self.assertEqual(len(connections), 1)
        self.assertIn("without root", source) if False else self.assertIn("ss -tuna", source)

    @mock.patch("recon.netmon.run")
    def test_list_connections_no_tool_available(self, mock_run):
        mock_run.return_value = CommandResult(False, reason="not installed")
        connections, source = netmon.list_connections()
        self.assertEqual(connections, [])
        self.assertIn("No connection-listing tool", source)


# ==========================================================
#  ipintel.py
# ==========================================================
class IpIntelTests(unittest.TestCase):
    def test_classify_public_ip(self):
        # classify() does a real reverse_dns call internally; patch it out.
        with mock.patch("recon.ipintel.reverse_dns", return_value=None):
            info = ipintel.classify("8.8.8.8")
        self.assertEqual(info.version, 4)
        self.assertFalse(info.is_private)
        self.assertFalse(info.is_loopback)

    def test_classify_private_ip(self):
        with mock.patch("recon.ipintel.reverse_dns", return_value=None):
            info = ipintel.classify("192.168.1.5")
        self.assertTrue(info.is_private)

    def test_classify_loopback(self):
        with mock.patch("recon.ipintel.reverse_dns", return_value="localhost"):
            info = ipintel.classify("127.0.0.1")
        self.assertTrue(info.is_loopback)
        self.assertEqual(info.reverse_dns, "localhost")

    def test_classify_invalid_ip_raises(self):
        with self.assertRaises(ValueError):
            ipintel.classify("not-an-ip")

    def test_reverse_dns_timeout_returns_none(self):
        def slow(*_args):
            import time
            time.sleep(5)

        with mock.patch("socket.gethostbyaddr", side_effect=slow):
            result = ipintel.reverse_dns("8.8.8.8", timeout=0.05)
        self.assertIsNone(result)

    def test_reverse_dns_success(self):
        with mock.patch("socket.gethostbyaddr", return_value=("dns.google", [], ["8.8.8.8"])):
            result = ipintel.reverse_dns("8.8.8.8", timeout=1)
        self.assertEqual(result, "dns.google")

    def test_reverse_dns_herror_returns_none(self):
        with mock.patch("socket.gethostbyaddr", side_effect=socket.herror):
            self.assertIsNone(ipintel.reverse_dns("1.2.3.4", timeout=1))

    @mock.patch("recon.ipintel._fetch_json")
    def test_online_lookup_success(self, mock_fetch):
        mock_fetch.return_value = {
            "status": "success", "query": "8.8.8.8", "country": "United States",
            "regionName": "California", "city": "Mountain View", "isp": "Google LLC",
            "org": "Google", "as": "AS15169 Google LLC",
        }
        info = ipintel.online_lookup("8.8.8.8")
        self.assertTrue(info.ok)
        self.assertEqual(info.country, "United States")
        self.assertEqual(info.isp, "Google LLC")

    @mock.patch("recon.ipintel._fetch_json", return_value=None)
    def test_online_lookup_unreachable(self, _mock_fetch):
        info = ipintel.online_lookup("8.8.8.8")
        self.assertFalse(info.ok)
        self.assertIn("unreachable", info.error)

    @mock.patch("recon.ipintel._fetch_json", return_value={"status": "fail", "message": "invalid query"})
    def test_online_lookup_api_failure(self, _mock_fetch):
        info = ipintel.online_lookup("not-an-ip")
        self.assertFalse(info.ok)
        self.assertEqual(info.error, "invalid query")

    @mock.patch("recon.ipintel.my_public_ip", return_value="203.0.113.9")
    @mock.patch("recon.ipintel.online_lookup")
    @mock.patch("recon.ipintel.reverse_dns", return_value=None)
    def test_lookup_me_resolves_public_ip_first(self, _mock_rdns, mock_online, mock_my_ip):
        mock_online.return_value = ipintel.OnlineInfo(True, country="Testland")
        report = ipintel.lookup(None, allow_online=True)
        self.assertEqual(report.target, "203.0.113.9")
        mock_my_ip.assert_called_once()

    def test_lookup_me_offline_raises(self):
        with self.assertRaises(ValueError):
            ipintel.lookup(None, allow_online=False)

    @mock.patch("recon.ipintel.reverse_dns", return_value=None)
    def test_lookup_offline_skips_online(self, _mock_rdns):
        report = ipintel.lookup("8.8.8.8", allow_online=False)
        self.assertIsNone(report.online)
        self.assertFalse(report.online_attempted)

    @mock.patch("recon.ipintel.online_lookup")
    def test_lookup_hostname_has_no_offline_classification(self, mock_online):
        mock_online.return_value = ipintel.OnlineInfo(True, country="X")
        report = ipintel.lookup("example.com", allow_online=True)
        self.assertIsNone(report.offline)
        self.assertTrue(report.online.ok)


# ==========================================================
#  CLI
# ==========================================================
class CliTests(unittest.TestCase):
    def test_no_args_shows_banner_and_help(self):
        code, out, _ = run_cli()
        self.assertEqual(code, cli.EXIT_OK)
        self.assertIn("usage:", out)

    def test_no_subcommand_shows_help(self):
        code, out, _ = run_cli("--no-color")
        self.assertEqual(code, cli.EXIT_OK)
        self.assertIn("usage:", out)

    def test_version_flag(self):
        with self.assertRaises(SystemExit) as ctx:
            run_cli("-V")
        self.assertEqual(ctx.exception.code, 0)

    def test_no_color_works_after_subcommand(self):
        """Regression test: --no-color used to be rejected after the subcommand name."""
        with mock.patch("dark_recon_suite.wifi.current_connection") as mock_conn:
            mock_conn.return_value = wifi.WifiInfo(False, note="no wifi")
            code, out, err = run_cli("wifi", "--no-color")
        self.assertEqual(code, cli.EXIT_OK)
        self.assertEqual(err, "")
        self.assertNotIn("\x1b[", out)  # no ANSI escape codes leaked through

    def test_wifi_connected_text_output(self):
        info = wifi.WifiInfo(True, ssid="HomeNet", signal="-50 dBm", source="nmcli")
        with mock.patch("dark_recon_suite.wifi.current_connection", return_value=info):
            code, out, _ = run_cli("wifi", "--no-color", "--no-banner")
        self.assertEqual(code, cli.EXIT_OK)
        self.assertIn("HomeNet", out)

    def test_wifi_json_output(self):
        info = wifi.WifiInfo(True, ssid="HomeNet")
        with mock.patch("dark_recon_suite.wifi.current_connection", return_value=info):
            code, out, _ = run_cli("wifi", "--json")
        self.assertEqual(code, cli.EXIT_OK)
        # Regression: cmd_wifi used to print the human-readable panel even
        # with --json, corrupting the output with text before the JSON.
        data = json.loads(out)  # fails immediately if any extra text leaked in
        self.assertEqual(data["connection"]["ssid"], "HomeNet")

    def test_wifi_json_output_has_no_panel_text(self):
        info = wifi.WifiInfo(True, ssid="HomeNet")
        with mock.patch("dark_recon_suite.wifi.current_connection", return_value=info):
            code, out, _ = run_cli("wifi", "--json")
        self.assertEqual(code, cli.EXIT_OK)
        self.assertNotIn("CURRENT CONNECTION", out)
        self.assertTrue(out.strip().startswith("{"))

    def test_wifi_scan_includes_networks(self):
        info = wifi.WifiInfo(False)
        nets = [wifi.VisibleNetwork(ssid="CafeWifi", bssid="aa:bb", channel="6", signal="-60 dBm", security="WPA2")]
        with mock.patch("dark_recon_suite.wifi.current_connection", return_value=info), \
             mock.patch("dark_recon_suite.wifi.scan_networks", return_value=(nets, "nmcli")):
            code, out, _ = run_cli("wifi", "--scan", "--raw")
        self.assertEqual(code, cli.EXIT_OK)
        self.assertIn("CafeWifi", out)

    def test_netmon_duration_rounds(self):
        # Regression: --duration used to crash with
        # "TypeError: 'float' object cannot be interpreted as an integer"
        # because duration // interval yields a float.
        rates = [netmon.InterfaceRate("eth0", 1000.0, 500.0)]
        with mock.patch("dark_recon_suite.netmon.sample_rates", return_value=rates) as mock_sample:
            code, out, _ = run_cli("netmon", "--duration", "5", "--raw")
        self.assertEqual(code, cli.EXIT_OK)
        self.assertEqual(mock_sample.call_count, 5)

    def test_netmon_bandwidth_raw_output(self):
        rates = [netmon.InterfaceRate("eth0", 1000.0, 500.0)]
        with mock.patch("dark_recon_suite.netmon.sample_rates", return_value=rates):
            code, out, _ = run_cli("netmon", "--raw")
        self.assertEqual(code, cli.EXIT_OK)
        self.assertIn("eth0\t1000\t500", out)

    def test_netmon_connections_output(self):
        conns = [netmon.Connection("tcp", "ESTAB", "1.1.1.1:80", "2.2.2.2:443", "curl")]
        # Connection dataclass field order is proto, local, remote, state, process —
        # construct explicitly to avoid positional mix-ups in the test itself.
        conns = [netmon.Connection(proto="tcp", local="1.1.1.1:80", remote="2.2.2.2:443", state="ESTAB", process="curl")]
        with mock.patch("dark_recon_suite.netmon.list_connections", return_value=(conns, "ss -tunap")):
            code, out, _ = run_cli("netmon", "--connections", "--raw")
        self.assertEqual(code, cli.EXIT_OK)
        self.assertIn("curl", out)

    def test_ip_requires_target_or_me(self):
        code, _, err = run_cli("ip", "--no-color")
        self.assertEqual(code, cli.EXIT_ERROR)
        self.assertIn("--me", err)

    def test_ip_offline_output(self):
        report = ipintel.IpReport(
            target="8.8.8.8",
            offline=ipintel.OfflineInfo("8.8.8.8", 4, False, False, False, False, False, None),
            online=None,
            online_attempted=False,
        )
        with mock.patch("dark_recon_suite.ipintel.lookup", return_value=report):
            code, out, _ = run_cli("ip", "8.8.8.8", "--offline", "--raw")
        self.assertEqual(code, cli.EXIT_OK)
        self.assertIn("PRIVATE\tFalse", out)

    def test_ip_json_output(self):
        report = ipintel.IpReport(
            target="8.8.8.8",
            offline=ipintel.OfflineInfo("8.8.8.8", 4, False, False, False, False, False, "dns.google"),
            online=ipintel.OnlineInfo(True, country="US"),
            online_attempted=True,
        )
        with mock.patch("dark_recon_suite.ipintel.lookup", return_value=report):
            code, out, _ = run_cli("ip", "8.8.8.8", "--json")
        data = json.loads(out)
        self.assertEqual(data["online"]["country"], "US")

    def test_ip_me_flag_passes_none_as_target(self):
        report = ipintel.IpReport(target="203.0.113.9", offline=None, online=None, online_attempted=True)
        with mock.patch("dark_recon_suite.ipintel.lookup", return_value=report) as mock_lookup:
            code, _, _ = run_cli("ip", "--me", "--raw")
        self.assertEqual(code, cli.EXIT_OK)
        mock_lookup.assert_called_once()
        self.assertIsNone(mock_lookup.call_args.args[0])

    def test_ip_offline_mode_rejects_bad_target_gracefully(self):
        with mock.patch("dark_recon_suite.ipintel.lookup", side_effect=ValueError("needs internet")):
            code, _, err = run_cli("ip", "--me", "--offline", "--no-color")
        self.assertEqual(code, cli.EXIT_ERROR)
        self.assertIn("needs internet", err)


if __name__ == "__main__":
    unittest.main()
