# Validated on real IOS-XE and NX-OS in Cisco CML

Every `netauto` command was run live, over SSH with Netmiko, against three real Cisco virtual devices.
This folder holds what those runs produced. The real output exposed six bugs that the hand-written
offline lab could not show. Each one is fixed and has a regression test in
[`tests/test_real_lab.py`](../../tests/test_real_lab.py).

## Lab

| Device | Platform | Image (CML 2.11 reference platform) | Role |
|---|---|---|---|
| edge-rtr-01 | Catalyst 8000v | IOS-XE 26.02.01 (`cat8000v-26-02-01`) | WAN edge, AS 65001 |
| edge-rtr-02 | IOL-XE | IOS-XE 26.02.1 (`iol-xe-26-02-01`) | WAN edge, AS 65002 |
| dc-leaf-01 | Nexus 9000v (9300v) | NX-OS 10.6(4)M (`nxosv9300-10-6-4-m`) | DC leaf, AS 65101 |

```
 edge-rtr-01 Gi2 198.51.100.1/30 ---- 198.51.100.2/30 E0/1 edge-rtr-02
        Gi3 198.51.100.5/30                198.51.100.9/30 E0/2
                 \                               /
          Eth1/1 198.51.100.6/30   198.51.100.10/30 Eth1/2
                          dc-leaf-01
```

- eBGP full mesh between private ASNs. Each device announces its loopbacks (RFC 5737 and RFC 1918).
- The full topology is in [`topology.yaml`](topology.yaml). You can import it into any CML 2.x after you
  replace `<lab-password>`.
- Tooling: Python 3.13, Netmiko 4.8, CML 2.11.0.

### Management access

Each device has one interface in a management VRF (`mgmt0` on NX-OS), and that interface is on a CML
**NAT external connector**. NAT gives outbound access only. The management network is not bridged to
any physical LAN, so nothing on the building network can reach the devices. `netauto` reaches them
through SSH local port forwards opened via the CML controller (jump host). Those forwards listen only on
`127.0.0.1`, which is why [`inventory/cml.yml`](../../inventory/cml.yml) lists every host as
`127.0.0.1:<port>`. I used this instead of a bridged external connector, which would have put lab
devices on the LAN.

## What was run

The full console transcript with exit codes is in [`session.log`](session.log).

| Step | Command | Result |
|---|---|---|
| Baseline backup | `netauto backup -i inventory/cml.yml` | 3/3 devices, masked configs |
| Unauthorized change by hand | `ip http server` on edge-rtr-01 | - |
| Drift | `netauto backup` (second run) | **1 changed**: `-no ip http server` / `+ip http server` ([DRIFT.md](backup/DRIFT.md)) |
| Audit | `netauto audit -r rules/baseline.yml` | 36 % overall, 18 failed checks; the HTTP server shows up as XE-MGMT-04 ([report](compliance/compliance.md)) |
| CI gate | `netauto audit --fail-on critical` | exit 1 (Telnet on VTY and an SNMP community on edge-rtr-02) |
| Inventory | `netauto inventory -s docs/real-lab/software_standards.yml` | model, serial, version for all 3 ([report](inventory/inventory.md)) |
| Snapshot | `netauto snapshot -t pre` | interfaces + BGP for all 3 |
| Planned change | Loopback20 `203.0.113.49/32` announced in BGP, neighbor descriptions | - |
| Validate | `netauto diff pre post --expect edge-rtr-01:Loopback20 --expect edge-rtr-02:198.51.100.1 --expect dc-leaf-01:198.51.100.5` | **PASS**, exit 0 ([report](validation/planned-change.md)) |
| Unplanned change | `neighbor 198.51.100.6 shutdown` on edge-rtr-01 | - |
| Validate | `netauto diff post post-unplanned` | **FAIL**, exit 1, 4 regressions ([report](validation/unplanned-change.md)) |

The failed change, as reported:

| Device | Type | Item | Before | After |
|---|---|---|---|---|
| dc-leaf-01 | bgp | 198.51.100.5 | Established (6 pfx) | Idle (0 pfx) |
| edge-rtr-01 | bgp | 198.51.100.6 | Established (6 pfx) | Idle (Admin) (0 pfx) |
| edge-rtr-02 | bgp | 198.51.100.1 | Established (8 pfx) | Established (4 pfx) |
| edge-rtr-02 | bgp | 198.51.100.10 | Established (8 pfx) | Established (4 pfx) |

The report caught the shutdown at both ends of the session. It also caught the side effect on a third
device: edge-rtr-02 lost half its prefixes, even though nobody touched it.

## Bugs found by real devices

| # | Symptom on real output | Root cause | Fix |
|---|---|---|---|
| 1 | IOL-XE inventory had **empty model and version** | IOL-XE has neither the `Cisco IOS XE Software, Version` line nor a `cisco <model> ... processor` line | Fall back to the IOSd banner version, and detect IOL / IOL-XE from the `Linux Unix` processor line |
| 2 | One release read `26.02.1` on IOL-XE and `26.02.01` on Cat8000v, so the **approved-version check flagged a device that was on standard** | The IOSd banner does not zero-pad | Canonicalize to the IOS-XE form (`17.3.8a` -> `17.03.08a`) |
| 3 | **SNMP community string copied into the compliance report** (`found: 'snmp-server community <secret> RO'`) in md, csv and json | `audit` evaluated the unmasked config, and `forbid` evidence quotes the matching line | Audit the masked config. Rules match structure, never secret values |
| 4 | A VTY with a compliant 10-minute timeout **failed** "missing exec-timeout" | IOS hides `exec-timeout 10 0` because it is the default | New rule option `threshold.default` (10 for IOS-XE) |
| 5 | `exec-timeout 0 0` on the console **passed** "<= 15 minutes" | `0` means *never time out*, but 0 <= 15 | New rule option `threshold.zero_disables` on all idle-timeout rules |
| 6 | NX-OS backups started with blank lines, and uptime read `0 day(s), 0 hour(s), 12 minute(s), 8 second(s)` | NX-OS prints a blank line before the `!Command`/`!Time` header, and uses a verbose uptime format | Strip leading blank lines after normalization, and compact uptime to `0d 0h 12m` |

Bugs 4 and 5 also changed the offline sample report. Its old evidence for edge-rtr-02 included the same
false "missing exec-timeout" on `line con 0` and `line vty 5 15`.

Parts of the code that worked first time against real output: the Netmiko prompts on all three platforms,
`show ip bgp summary` parsing on IOS-XE and NX-OS (including NX-OS trailing padding, `Idle (Admin)` and
`Shut (Admin)`), NX-OS `protocol-down/link-down/admin-down`, secret masking of `secret 9`,
`password 5` and NX-OS SNMPv3 localized keys, and drift stability (no false drift between two
back-to-back runs on any device).

## Replay it offline

Sanitized raw command output from the real devices is in [`lab/real/`](../../lab/real), using the same
layout as the offline lab, so every command can be replayed without CML:

```bash
netauto audit     -i inventory/cml.yml --lab lab/real/devices
netauto inventory -i inventory/cml.yml --lab lab/real/devices -s docs/real-lab/software_standards.yml
netauto snapshot  -i inventory/cml.yml --lab lab/real/devices -t pre
netauto snapshot  -i inventory/cml.yml --lab lab/real/devices \
                  --lab-overlay lab/real/scenarios/bgp-neighbor-shutdown -t post
netauto diff snapshots/pre snapshots/post            # FAIL: edge-rtr-01 198.51.100.6 Idle (Admin)
```

CI replays these captures on every push.

## Sanitization

All addressing and ASNs in the lab are fictional (RFC 5737, RFC 1918, RFC 6996). Before commit:
device serial numbers were replaced with `LAB-xxxx`, password hashes and SNMP keys with
`LAB-HASH-REMOVED` / `LABKEYREMOVED`, the CML NAT addresses with `192.0.2.x`, and the host CPU model
was removed. Every user account in the output is a lab-only account (`netauto`, plus the NX-OS
built-in `admin`).
