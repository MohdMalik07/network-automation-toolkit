"""Per-platform knowledge: which commands to run and which lines are volatile.

Platform keys match Netmiko ``device_type`` names so the same inventory works
in lab (offline) mode and against real devices.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Platform:
    name: str
    vendor: str
    config_cmd: str
    facts_cmds: tuple[str, ...]
    interfaces_cmd: str | None = None
    bgp_cmd: str | None = None
    # Lines that change on every collection and would create false drift.
    volatile: tuple[re.Pattern[str], ...] = field(default_factory=tuple)
    # (pattern, replacement) pairs that hide secrets before anything is written to disk.
    secrets: tuple[tuple[re.Pattern[str], str], ...] = field(default_factory=tuple)


def _rx(*patterns: str) -> tuple[re.Pattern[str], ...]:
    return tuple(re.compile(p) for p in patterns)


_CISCO_SECRETS = (
    (re.compile(r"^(\s*(?:enable )?secret \d+ )\S+"), r"\1<removed>"),
    (re.compile(r"^(\s*username \S+ (?:privilege \d+ )?(?:secret|password) \d+ )\S+"), r"\1<removed>"),
    (re.compile(r"^(\s*password \d+ )\S+"), r"\1<removed>"),
    (re.compile(r"^(\s*key \d+ )\S+"), r"\1<removed>"),
    (re.compile(r"^(\s*(?:tacacs-server|radius-server) (?:host \S+ )?key (?:\d+ )?)\S+"), r"\1<removed>"),
    (re.compile(r"^(\s*snmp-server community )\S+"), r"\1<removed>"),
    (re.compile(r"^(\s*snmp-server user \S+ \S+ v3 auth \S+ )\S+( priv (?:aes \d+|\S+) )\S+"), r"\1<removed>\2<removed>"),
    (re.compile(r"^(\s*ntp authentication-key \d+ md5 )\S+"), r"\1<removed>"),
)

PLATFORMS: dict[str, Platform] = {
    "cisco_xe": Platform(
        name="cisco_xe",
        vendor="Cisco IOS-XE",
        config_cmd="show running-config",
        facts_cmds=("show version",),
        interfaces_cmd="show ip interface brief",
        bgp_cmd="show ip bgp summary",
        volatile=_rx(
            r"^! Last configuration change at",
            r"^! NVRAM config last updated at",
            r"^Building configuration",
            r"^Current configuration : \d+ bytes",
            r"^ntp clock-period",
        ),
        secrets=_CISCO_SECRETS,
    ),
    "cisco_nxos": Platform(
        name="cisco_nxos",
        vendor="Cisco NX-OS",
        config_cmd="show running-config",
        facts_cmds=("show version",),
        interfaces_cmd="show ip interface brief",
        bgp_cmd="show ip bgp summary",
        volatile=_rx(r"^!Command: show running-config", r"^!Running configuration last done at", r"^!Time:"),
        secrets=(
            (re.compile(r"^(\s*username \S+ password \d+ )\S+"), r"\1<removed>"),
            (re.compile(r"^(\s*(?:tacacs-server|radius-server) (?:host \S+ )?key \d+ )\S+"), r"\1<removed>"),
            (re.compile(r"^(\s*snmp-server user \S+ \S+ auth \S+ )\S+(.*priv (?:aes-128 )?)\S+"), r"\1<removed>\2<removed>"),
            (re.compile(r"^(\s*snmp-server community )\S+"), r"\1<removed>"),
            (re.compile(r"^(\s*ntp authentication-key \d+ md5 )\S+"), r"\1<removed>"),
        ),
    ),
    "huawei": Platform(
        name="huawei",
        vendor="Huawei VRP",
        config_cmd="display current-configuration",
        facts_cmds=("display version", "display esn"),
        interfaces_cmd="display interface brief",
        bgp_cmd="display bgp peer",
        volatile=_rx(r"^!Software Version", r"^!Last configuration was (?:updated|saved) at", r"^!Time:"),
        secrets=(
            (re.compile(r"^(\s*local-user \S+ password (?:irreversible-cipher|cipher) )\S+"), r"\1<removed>"),
            (re.compile(r"^(\s*(?:hwtacacs-server )?shared-key cipher )\S+"), r"\1<removed>"),
            (re.compile(r"^(\s*snmp-agent community (?:read|write) cipher )\S+"), r"\1<removed>"),
            (re.compile(r"^(\s*snmp-agent usm-user v3 \S+ (?:authentication|privacy)-mode \S+ cipher )\S+"), r"\1<removed>"),
        ),
    ),
    "fortinet": Platform(
        name="fortinet",
        vendor="Fortinet FortiOS",
        config_cmd="show",
        facts_cmds=("get system status",),
        volatile=_rx(r"^#config-version=", r"^#conf_file_ver=", r"^#buildno=", r"^#global_vdom="),
        secrets=(
            # FortiOS re-salts ENC values on every 'show', so masking also removes false drift.
            (re.compile(r"^(\s*set \S*(?:password|passwd|psksecret|key|secret)\S* ENC )\S+"), r"\1<removed>"),
        ),
    ),
}


def get_platform(name: str) -> Platform:
    try:
        return PLATFORMS[name]
    except KeyError:
        supported = ", ".join(sorted(PLATFORMS))
        raise ValueError(f"unsupported platform '{name}' (supported: {supported})") from None
