# Checking the installer network

Use the NVR hostname or private IPv4 address supplied for the installation. The example values below are fictional. This check needs Python 3 and uses the Linux `nmcli` and `ip` tools when available. The CLI accepts an individual RFC 1918 address or hostname. It conservatively rejects addresses ending in .255. Exit status 0 means TCP port 554 opened, 1 means the check could not confirm it. It needs no Python packages, administrator privileges, credentials, or network changes.

```sh
python3 scripts/check_site_network.py --target 192.168.50.10 --expected-ssid 'Camera WiFi'
python3 scripts/check_site_network.py --target recorder.example.internal --expected-ssid 'Camera WiFi' --timeout 2 --json
```

Supply `--expected-ssid` when checking a Wi-Fi installation. An SSID match is useful evidence that the installer joined the expected network, but identical SSID names can exist at different sites. Confirm the installation identity separately. Omitting the expected SSID cannot prove the installer joined the correct network and is intended for an explicitly configured Ethernet or routed connection.

The checker reads the current Wi-Fi association from NetworkManager's cached access-point list. A mismatch or an association that cannot be confirmed stops the target checks before DNS resolution or TCP connections. Join the installation Wi-Fi using the normal operating-system controls and run the command again. The checker does not switch Wi-Fi or change routes, firewall rules, services, or camera settings.

After the SSID gate passes, the checker resolves the configured hostname if needed, validates its private address, reads the route and cached neighbour entry for that target, and attempts TCP connections to ports 554 and 80 only. It sends no RTSP or HTTP requests and supplies no camera credentials. Hostname resolution can contact the configured DNS service. TCP connection attempts can cause the operating system's normal ARP or neighbour discovery for that target or its gateway. There is no subnet scan, ping sweep, port range scan, camera discovery, or requested Wi-Fi scan.

Interpret results conservatively.

| Observation | Next check |
| --- | --- |
| SSID mismatch | Join the documented installation Wi-Fi and rerun. |
| SSID cannot be determined | Check Wi-Fi association in the operating system. NetworkManager may be absent, inaccessible, or managing no connected Wi-Fi adapter. |
| Hostname cannot be resolved | Confirm the configured name and the site's DNS settings. A documented numeric private IP avoids DNS ambiguity. |
| No usable route | Confirm the documented Ethernet, Wi-Fi, VLAN, subnet, or VPN connection. |
| No cached neighbour entry | This alone does not prove failure. An unused target may have no entry; a routed target normally uses a gateway's neighbour entry. |
| Neighbour state `STALE` | This is a cached entry awaiting normal validation, not proof that the recorder is down. |
| TCP connection refused | A device actively rejected that port. Check the documented service and port configuration. |
| TCP timeout or unreachable | Check power, cabling, Wi-Fi client isolation, VLAN routing, and firewall rules through the site's normal support process. |
| Port 554 opens | TCP RTSP port is reachable. This does not verify an RTSP path, authentication, codec, recording, or working video. |
| Port 80 opens | TCP web port is reachable. This does not verify the web application or HTTPS. A recorder with only HTTPS enabled can legitimately reject port 80. |

A recorder using custom RTSP or web ports needs its documented stream configuration checked separately. These fixed-port checks are deliberately narrow. VPN and Tailscale subnet routes can affect which interface carries the connection; inspect the reported route rather than assuming that matching Wi-Fi means all traffic uses it.

JSON output can contain the supplied target, SSID, IP address, and local interface details. Treat a saved report as installation information and redact it before sharing outside the support team. Passwords, RTSP URLs containing credentials, public targets, and address ranges are not valid target inputs.

## Implementation references

The NetworkManager [nmcli manual](https://networkmanager.dev/docs/api/latest/nmcli.html) documents that `device wifi list` normally refreshes stale scan results. The checker must use `--rescan no` to disable that behavior, and terse output escapes both colons and backslashes in SSIDs. It must not use `wifi rescan`, `wifi connect`, `show-password`, or `--show-secrets`.

The iproute2 [route manual](https://man7.org/linux/man-pages/man8/ip-route.8.html) documents `ip route get ADDRESS` for the kernel's route to one destination. The [neighbour manual](https://man7.org/linux/man-pages/man8/ip-neighbour.8.html) documents `ip neighbour show to ADDRESS`, cached states such as `STALE` and `FAILED`, and why a missing or stale entry is not a complete application-health test. These are status reads; modifying commands are outside this checker.

References checked on 2026-12-20 against the upstream current NetworkManager manual and maintained iproute2 manual pages. Older distributions may lack JSON output support in `ip`; a missing or unsupported system tool should produce an unavailable diagnostic rather than trigger installation or configuration changes.
