"""Small, dependency-free parsers for the show outputs the toolkit needs.

Each parser is a pure function (text in, dict/list out) so it is easy to test
against captured output and easy to extend to another platform.
"""

from __future__ import annotations

import re


def _first(pattern: str, text: str, flags: int = re.M) -> str:
    m = re.search(pattern, text, flags)
    return m.group(1).strip() if m else ""


def _xe_canonical(version: str) -> str:
    """IOSd banner '26.02.1' / '17.3.8a' -> '26.02.01' / '17.03.08a', the form IOS-XE uses elsewhere.

    Without this, one release reads differently on IOL-XE and on a Catalyst 8000v and
    the approved-version check flags a device that is in fact on standard.
    """
    m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(\w*)", version)
    if not m:
        return version
    major, minor, rebuild, suffix = m.groups()
    return f"{major}.{int(minor):02d}.{int(rebuild):02d}{suffix}"


def _nxos_uptime(text: str) -> str:
    """'1 day(s), 2 hour(s), 7 minute(s), 33 second(s)' -> '1d 2h 7m' (seconds dropped)."""
    parts = dict((unit, int(n)) for n, unit in re.findall(r"(\d+) (day|hour|minute)\(s\)", text))
    if not parts:
        return text
    return f"{parts.get('day', 0)}d {parts.get('hour', 0)}h {parts.get('minute', 0)}m"


# --------------------------------------------------------------------- facts
def parse_facts(platform: str, outputs: dict[str, str]) -> dict[str, str]:
    """Return hostname, model, serial, version and uptime from facts commands."""
    if platform == "cisco_xe":
        t = outputs["show version"]
        model = _first(r"^cisco (\S+) .*processor", t, re.M | re.I)
        if not model and re.search(r"^Linux Unix \(\S+\) processor", t, re.M):
            # IOL / IOL-XE (CML, Linux-hosted IOS) has no 'cisco <model>' line.
            model = "IOL-XE" if "[IOSXE]" in t else "IOL"
        return {
            "hostname": _first(r"^(\S+) uptime is", t),
            "model": model,
            "serial": _first(r"^Processor board ID (\S+)", t),
            # Physical/virtual IOS-XE prints a dedicated line; IOL-XE only has the IOSd banner.
            "version": _first(r"Cisco IOS XE Software, Version (\S+)", t)
            or _xe_canonical(_first(r"^Cisco IOS Software \[\w+\], .*?, Version ([^,\s]+)", t)),
            "uptime": _first(r"uptime is (.+)$", t),
        }
    if platform == "cisco_nxos":
        t = outputs["show version"]
        return {
            "hostname": _first(r"^\s*Device name:\s*(\S+)", t),
            "model": _first(r"cisco Nexus9000 (\S+) Chassis", t),
            "serial": _first(r"Processor Board ID (\S+)", t),
            "version": _first(r"NXOS: version (\S+)", t),
            "uptime": _nxos_uptime(_first(r"Kernel uptime is (.+)$", t)),
        }
    if platform == "huawei":
        t = outputs["display version"]
        return {
            "hostname": "",
            "model": _first(r"^HUAWEI (\S+) (?:Routing Switch|Router)", t),
            "serial": _first(r"ESN of (?:slot|device)\s*\S*:\s*(\S+)", outputs.get("display esn", "")),
            "version": _first(r"Version \S+ \(\S+ (V\S+)\)", t),
            "uptime": _first(r"uptime is (.+)$", t),
        }
    if platform == "fortinet":
        t = outputs["get system status"]
        return {
            "hostname": _first(r"^Hostname:\s*(\S+)", t),
            "model": _first(r"^Version:\s*(\S+) v", t),
            "serial": _first(r"^Serial-Number:\s*(\S+)", t),
            "version": _first(r"^Version:\s*\S+ v([\d.]+)", t),
            "uptime": "",
        }
    raise ValueError(f"no facts parser for {platform}")


# ---------------------------------------------------------------- interfaces
def parse_interfaces(platform: str, text: str) -> dict[str, str]:
    """Return {interface: 'up' | 'down' | 'admin-down'}."""
    result: dict[str, str] = {}
    if platform == "cisco_xe":
        # Interface  IP-Address  OK? Method Status Protocol
        for m in re.finditer(r"^(\S+)\s+\S+\s+(?:YES|NO)\s+\S+\s+(.+?)\s+(up|down)\s*$", text, re.M):
            name, status, proto = m.groups()
            if "administratively" in status:
                result[name] = "admin-down"
            else:
                result[name] = "up" if status.strip() == "up" and proto == "up" else "down"
    elif platform == "cisco_nxos":
        # Vlan10   192.0.2.1   protocol-up/link-up/admin-up
        for m in re.finditer(r"^(\S+)\s+\S+\s+protocol-(\w+)/link-(\w+)/admin-(\w+)", text, re.M):
            name, proto, link, admin = m.groups()
            result[name] = "admin-down" if admin == "down" else ("up" if proto == link == "up" else "down")
    elif platform == "huawei":
        # GigabitEthernet0/0/1  up  up  ...   (*down = admin down)
        for m in re.finditer(r"^(\S+?)\s+(\*down|up|down|\^down)\s+(up|down|up\(s\)|\*down)\b", text, re.M):
            name, phy, proto = m.groups()
            if name in ("Interface", "PHY:"):
                continue
            if phy == "*down":
                result[name] = "admin-down"
            else:
                result[name] = "up" if phy == "up" and proto.startswith("up") else "down"
    else:
        raise ValueError(f"no interface parser for {platform}")
    return result


# ----------------------------------------------------------------------- bgp
def parse_bgp(platform: str, text: str) -> dict[str, dict]:
    """Return {neighbor: {"asn": int, "state": str, "prefixes": int}}.

    A numeric last column means Established with that many prefixes received.
    """
    peers: dict[str, dict] = {}
    if platform in ("cisco_xe", "cisco_nxos"):
        # State/PfxRcd may be a number or a state with a note, e.g. "Idle (Admin)".
        rx = re.compile(r"^(\d+\.\d+\.\d+\.\d+)\s+4\s+(\d+)\s+(?:\S+\s+){5}(\S+)\s+(\S+(?: \(\w+\))?)\s*$", re.M)
    elif platform == "huawei":
        rx = re.compile(r"^\s*(\d+\.\d+\.\d+\.\d+)\s+4\s+(\d+)\s+(?:\S+\s+){3}(\S+)\s+(\S+)\s+(\d+)\s*$", re.M)
    else:
        raise ValueError(f"no BGP parser for {platform}")

    for m in rx.finditer(text):
        if platform == "huawei":
            ip, asn, _updown, state, pfx = m.groups()
            peers[ip] = {"asn": int(asn), "state": state, "prefixes": int(pfx) if state == "Established" else 0}
        else:
            ip, asn, _updown, last = m.groups()
            if last.isdigit():
                peers[ip] = {"asn": int(asn), "state": "Established", "prefixes": int(last)}
            else:
                peers[ip] = {"asn": int(asn), "state": last, "prefixes": 0}
    return peers
