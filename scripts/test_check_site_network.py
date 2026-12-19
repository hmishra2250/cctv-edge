import unittest
from unittest.mock import patch

import check_site_network as net


class NetworkCheck(unittest.TestCase):
    @patch("check_site_network.port_status")
    @patch("check_site_network.socket.gethostbyname")
    def test_gate_before_dns(self, dns, port):
        for output, status in [(None, "ssid-unconfirmed"), ("*:Other", "ssid-mismatch")]:
            with patch.object(net, "command", return_value=output) as cmd:
                self.assertEqual(net.check("recorder.internal", "Camera")["status"], status)
                self.assertEqual(cmd.call_args.args[-2:], ("--rescan", "no"))
        dns.assert_not_called()
        port.assert_not_called()

    @patch("check_site_network.command", return_value=None)
    @patch("check_site_network.port_status")
    def test_invalid_targets(self, port, cmd):
        for target in ("127.0.0.1", "8.8.8.8", "192.168.50.255", "10.10.0.0/16", "rtsp://user:pw@rec"):
            self.assertEqual(net.check(target)["status"], "invalid-target")
        with patch.object(net.socket, "gethostbyname", return_value="203.0.113.2"):
            self.assertEqual(net.check("rec.example")["status"], "invalid-target")
        port.assert_not_called()

    @patch("check_site_network.port_status", side_effect=["open", "refused"])
    def test_escaped_and_stale(self, port):
        with patch.object(net, "command", side_effect=[r"*:Cam\:A\\B", "dev wl0", "dev wl0 STALE"]):
            report = net.check("192.168.50.10", r"Cam:A\B")
        self.assertEqual(report["status"], "rtsp-tcp-open")
        self.assertEqual(report["neighbour"], "STALE")
        self.assertEqual([x.args[1] for x in port.call_args_list], [554, 80])

    @patch("check_site_network.command", return_value="")
    @patch("check_site_network.port_status", return_value="timeout")
    def test_no_association_required_on_wired(self, port, cmd):
        report = net.check("10.0.0.2")
        self.assertEqual(report["status"], "rtsp-tcp-failed")
        self.assertEqual(report["neighbour"], "uncached")
