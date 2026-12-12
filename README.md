# netauto: read-only network automation for multi-vendor operations

[![CI](https://github.com/MohdMalik07/network-automation-toolkit/actions/workflows/ci.yml/badge.svg)](https://github.com/MohdMalik07/network-automation-toolkit/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)

A Python + Ansible toolkit for the four jobs that every network operations team repeats every week:

| Question the team gets asked | Command | Output |
|---|---|---|
| "Do we have last night's config, and what changed?" | `netauto backup` | One file per device + a drift report with diffs |
| "Are all devices hardened to our standard?" | `netauto audit` | Severity-weighted score, evidence and exact fix per finding |
| "What hardware and software do we run? Who is off-standard?" | `netauto inventory` | CSV + Markdown inventory with approved-version check |
| "Did the change break anything?" | `netauto snapshot` + `netauto diff` | Pre/post report that separates planned changes from regressions |

It works across **Cisco IOS-XE, Cisco NX-OS, Huawei VRP and Fortinet FortiOS**, and ships with an
**offline lab** so every command can be tried in a minute, without any device.

> All lab data is fictional. Addresses are RFC 5737 documentation ranges (192.0.2.0/24, 198.51.100.0/24,
> 203.0.113.0/24), AS numbers are private (RFC 6996), serial numbers contain `LAB`, and every secret is a placeholder.

---

## Quick start (offline lab)

```bash
git clone https://github.com/MohdMalik07/network-automation-toolkit.git
cd network-automation-toolkit
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

netauto audit     -i inventory/lab.yml --lab lab/devices
netauto inventory -i inventory/lab.yml --lab lab/devices -s rules/software_standards.yml
pytest -q
```

`--lab` answers every command from text files in `lab/devices/<device>/` instead of SSH. Remove it to run live.

## A change window, end to end

The lab includes a scenario: a planned change shuts down the BGP session to ISP-B on `edge-rtr-01` for
maintenance. During the same window, an access uplink on `campus-agg-01` drops, and nobody notices.

```bash
# before the change
netauto backup   -i inventory/lab.yml --lab lab/devices --run-id 2026-12-12_2000
netauto snapshot -i inventory/lab.yml --lab lab/devices -t pre

# ... change is made (simulated by the post-change overlay) ...
POST="--lab-overlay lab/scenarios/post-change"

netauto snapshot -i inventory/lab.yml --lab lab/devices $POST -t post
netauto diff snapshots/pre snapshots/post --expect edge-rtr-01:203.0.113.1
netauto backup   -i inventory/lab.yml --lab lab/devices $POST --run-id 2026-12-12_2215
```

Result ([full report](docs/sample-output/validation/validation.md)):

> **Verdict: FAIL - regressions found, consider rollback**
>
> | Device | Type | Item | Before | After |
> |---|---|---|---|---|
> | campus-agg-01 | interface | GigabitEthernet0/0/2 | up | down |
>
> Planned changes (declared with `--expect`): edge-rtr-01 bgp 203.0.113.1, Established (975 pfx) → Idle (Admin)

The planned BGP shutdown is reported but not counted as a failure. The unplanned outage is caught
before the change is closed. `diff` exits with code 1 so it can gate a pipeline. The backup run shows
exactly which config lines the change added ([drift report](docs/sample-output/backup/DRIFT.md)).

## Sample outputs

All generated from the lab and committed under [`docs/sample-output/`](docs/sample-output):

- [Compliance report](docs/sample-output/compliance/compliance.md) (also [CSV](docs/sample-output/compliance/compliance.csv) and [JSON](docs/sample-output/compliance/compliance.json))
- [Inventory report](docs/sample-output/inventory/inventory.md) (also [CSV](docs/sample-output/inventory/inventory.csv))
- [Backup drift report](docs/sample-output/backup/DRIFT.md) and a [masked backup](docs/sample-output/backup/edge-rtr-01.cfg)
- [Change validation report](docs/sample-output/validation/validation.md) and a [state snapshot](docs/sample-output/validation/snapshots/edge-rtr-01.pre.json)

Compliance score per device from the lab:

| Device | Platform | Score | Worst failure |
|---|---|---|---|
| edge-rtr-01 | Cisco IOS-XE | 100% | - |
| edge-rtr-02 | Cisco IOS-XE | 0% | critical (Telnet on VTY, SNMP RW community) |
| dc-leaf-01 | Cisco NX-OS | 100% | - |
| campus-agg-01 | Huawei VRP | 85% | high (VTY idle timeout 30 min) |
| fw-perim-01 | Fortinet FortiOS | 57% | critical (HTTP/Telnet admin access on DMZ port) |

## Platform support

| Feature | IOS-XE | NX-OS | Huawei VRP | FortiOS |
|---|:-:|:-:|:-:|:-:|
| Config backup, secret masking, drift | ✅ | ✅ | ✅ | ✅ |
| Compliance rules (`rules/baseline.yml`) | ✅ | ✅ | ✅ | ✅ |
| Inventory (model, serial, version) | ✅ | ✅ | ✅ | ✅ |
| Interface state snapshot | ✅ | ✅ | ✅ | - |
| BGP state snapshot | ✅ | ✅ | ✅ | - |
| Ansible playbooks | ✅ | ✅ | backup | - |

## Design decisions

These come from running production networks, where a tool that can hurt the network will not be allowed near it.

- **Read-only by construction.** Every connection refuses any command that does not start with
  `show`, `display` or `get` ([`connection.py`](netauto/connection.py)). The Python side cannot push config.
  Ansible changes run in check mode unless `-e apply=true` is given.
- **No secrets on disk.** Passwords, keys, SNMP communities and FortiOS `ENC` values are masked before a
  backup is written. Credentials come only from environment variables (`NETAUTO_USERNAME`, `NETAUTO_PASSWORD`).
- **No false drift.** Lines that change on every collection (timestamps, byte counts, `ntp clock-period`,
  FortiOS config-version and re-salted `ENC` values) are removed, so "changed" really means changed.
- **One device never stops the run.** Devices run in parallel (`--workers`, default 10). An unreachable
  device is listed in the report, and the exit code is 2 so a scheduler can alert on it.
- **Rules are data, not code.** The baseline is a YAML file with `require`, `forbid`, numeric `threshold`
  and section scoping (`parent: '^line vty'`). The security team can review and extend it without reading Python.
- **Reports for three audiences.** Markdown for tickets and change records, CSV for managers and Excel,
  JSON for other tools.
- **Exit codes for CI.** `audit --fail-on high` and `diff` return 1 when something needs attention.

## Run against real devices

```bash
pip install -e ".[live]"            # adds Netmiko
export NETAUTO_USERNAME=netops      # Windows: set NETAUTO_USERNAME=netops
export NETAUTO_PASSWORD='...'
netauto backup -i inventory/production.yml --limit wan_edge --workers 20
```

Inventory platforms use Netmiko `device_type` names (`cisco_xe`, `cisco_nxos`, `huawei`, `fortinet`).
`--limit` takes device names, group names or platforms, comma-separated.

## Ansible

The [`ansible/`](ansible) folder covers the same lab with the vendor collections:

- [`backup.yml`](ansible/playbooks/backup.yml): read-only config backup for IOS-XE, NX-OS and Huawei.
- [`baseline.yml`](ansible/playbooks/baseline.yml): pushes the NTP, syslog and SSH-only VTY standard.
  It runs in check mode with `--diff` by default and applies only with `-e apply=true`.
- [`facts_report.yml`](ansible/playbooks/facts_report.yml): model, serial and version to one CSV.

CI runs `ansible-playbook --syntax-check` and `ansible-lint` (production profile) on every push.

## Extending

**Add a compliance rule:** append to `rules/baseline.yml`:

```yaml
- id: XE-SSH-02
  title: SSH version 2 only
  severity: high
  platforms: [cisco_xe]
  require: ['^ip ssh version 2']
  remediation: ip ssh version 2
```

**Add a platform:** add an entry in [`platforms.py`](netauto/platforms.py) (commands, volatile lines,
secret patterns), parsers in [`parsers.py`](netauto/parsers.py), lab files in `lab/devices/<device>/`,
and a test.

## Project layout

```
netauto/            Python package (CLI, connections, parsers, compliance, backup, validation, reports)
rules/              baseline.yml (golden config rules), software_standards.yml (approved versions)
inventory/          lab.yml, the example inventory
lab/devices/        captured command output per fictional device
lab/scenarios/      post-change overlay used by the change-window demo
ansible/            playbooks, inventory and group_vars
tests/              55 pytest tests: parsers, rules, masking, drift, validation, CLI end to end
docs/sample-output/ reports generated from the lab
```

## Roadmap

- Palo Alto PAN-OS and Juniper Junos support
- OSPF neighbour and route-count checks in snapshots
- HTML report and scheduled runs with email or Teams summary
- NETCONF/RESTCONF collection where the platform supports it

## License

MIT, see [LICENSE](LICENSE).
