#!/usr/bin/env python3
"""Check one private IPv4 recorder, optionally gated on the expected Wi-Fi."""
import argparse
import errno
import ipaddress
import json
import re
import socket
import subprocess

LAN = tuple(map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


def command(*args):
    try:
        return subprocess.check_output(args, text=True, timeout=4, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return None


def connected():
    data = command("nmcli", "-t", "-e", "yes", "-f", "IN-USE,SSID",
                   "device", "wifi", "list", "--rescan", "no")
    return [re.sub(r"\\([\\:])", r"\1", line[2:]) for line in (data or "").splitlines()
            if line.startswith("*:") and line[2:]]


def private_ip(target):
    name = target.rstrip(".")
    if len(name) > 253 or not all(re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", part)
                                  for part in name.split(".")):
        raise ValueError("invalid target")
    try:
        ip = ipaddress.IPv4Address(name)
    except ValueError:
        if re.fullmatch(r"[.0-9]+", name):
            raise ValueError("invalid IPv4")
        ip = ipaddress.IPv4Address(socket.gethostbyname(target))
    if not any(ip in net for net in LAN) or ip.packed[-1] == 255:
        raise ValueError("use an individual private IPv4 recorder")
    return str(ip)


def port_status(ip, port, timeout):
    try:
        with socket.create_connection((ip, port), timeout):
            return "open"
    except ConnectionRefusedError:
        return "refused"
    except (socket.timeout, TimeoutError):
        return "timeout"
    except OSError as error:
        return "unreachable" if error.errno in (errno.EHOSTUNREACH, errno.ENETUNREACH) else "error"


def check(target, expected=None, timeout=3):
    ssids = connected()
    result = {"wifi": ssids, "expected": expected}
    if expected is not None and expected not in ssids:
        return dict(result, status="ssid-mismatch" if ssids else "ssid-unconfirmed")
    try:
        ip = private_ip(target)
    except ValueError:
        return dict(result, status="invalid-target")
    except OSError:
        return dict(result, status="dns-failed")
    route = command("ip", "-4", "route", "get", ip)
    ports = {str(p): port_status(ip, p, timeout) for p in (554, 80)}
    neighbour = command("ip", "-4", "neigh", "show", "to", ip)
    # Report state only, never the hardware address.
    state = "unavailable" if neighbour is None else "uncached"
    if neighbour and neighbour.strip():
        state = neighbour.splitlines()[0].split()[-1]
    return dict(result, ip=ip, route=route.splitlines()[0] if route else "unavailable",
                neighbour=state, ports=ports,
                status="rtsp-tcp-open" if ports["554"] == "open" else "rtsp-tcp-failed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", required=True)
    parser.add_argument("--expected-ssid")
    parser.add_argument("--timeout", type=float, default=3)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if not 0 < args.timeout <= 30:
        parser.error("timeout must be positive and at most 30 seconds")
    report = check(args.target, args.expected_ssid, args.timeout)
    print(json.dumps(report, ensure_ascii=False) if args.json else
          "\n".join(f"{k} = {v}" for k, v in report.items()))
    return 0 if report["status"] == "rtsp-tcp-open" else 1


if __name__ == "__main__":
    raise SystemExit(main())
