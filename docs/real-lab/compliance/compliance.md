# Configuration compliance report

**Overall score: 36%** (severity-weighted) across 3 devices, 18 failed checks.

## Score per device

| Device | Platform | Score | Passed | Worst failure |
|---|---|---|---|---|
| edge-rtr-01 | Cisco IOS-XE | 54% | 5/10 | high |
| edge-rtr-02 | Cisco IOS-XE | 0% | 0/10 | critical |
| dc-leaf-01 | Cisco NX-OS | 61% | 2/5 | high |

## Failed checks

### edge-rtr-02 - XE-MGMT-01 VTY lines accept SSH only (critical)

- **Why it matters:** Telnet and 'transport input all' send credentials in clear text.
- **Evidence:** [line vty 0 4] missing: /^\s+transport input ssh$/
- **Fix:**

```
line vty 0 15
 transport input ssh
```

### edge-rtr-02 - XE-SNMP-01 No SNMPv1/v2c communities (critical)

- **Why it matters:** Community strings are clear text; an RW community allows config changes.
- **Evidence:** found: 'snmp-server community <removed> RO'
- **Fix:**

```
no snmp-server community <name>
snmp-server group LAB-RO v3 priv read LAB-VIEW
snmp-server user lab-monitor LAB-RO v3 auth sha <key> priv aes 128 <key>
```

### dc-leaf-01 - NX-MGMT-02 VTY restricted by ACL with idle timeout (high)


- **Evidence:** [line vty] missing: /^\s+access-class \S+ in/
- **Fix:**

```
line vty
  exec-timeout 10
  access-class MGMT-ONLY in
```

### dc-leaf-01 - NX-AAA-01 TACACS+ authentication and accounting (high)


- **Evidence:** missing: /^feature tacacs\+/; missing: /^aaa authentication login default group \S+/; missing: /^aaa accounting default group \S+/
- **Fix:**

```
feature tacacs+
aaa authentication login default group LAB-TACACS
aaa accounting default group LAB-TACACS
```

### edge-rtr-01 - XE-MGMT-02 VTY lines restricted by a management ACL (high)

- **Why it matters:** Without an access-class anyone who can route to the box can try to log in.
- **Evidence:** [line vty 0 4] missing: /^\s+access-class \S+ in/
- **Fix:**

```
line vty 0 15
 access-class MGMT-ONLY in
```

### edge-rtr-01 - XE-MGMT-04 HTTP/HTTPS management server disabled (high)

- **Why it matters:** The web UI is a common attack surface and is not used for CLI-managed routers.
- **Evidence:** found: 'ip http server'
- **Fix:**

```
no ip http server
no ip http secure-server
```

### edge-rtr-01 - XE-AAA-01 Central AAA with TACACS+ and command accounting (high)

- **Why it matters:** Per-user login and an audit trail of every privileged command.
- **Evidence:** missing: /^aaa authentication login default group \S+/; missing: /^aaa accounting commands 15 default start-stop group \S+/
- **Fix:**

```
aaa authentication login default group LAB-TACACS local
aaa accounting commands 15 default start-stop group LAB-TACACS
```

### edge-rtr-02 - XE-MGMT-02 VTY lines restricted by a management ACL (high)

- **Why it matters:** Without an access-class anyone who can route to the box can try to log in.
- **Evidence:** [line vty 0 4] missing: /^\s+access-class \S+ in/
- **Fix:**

```
line vty 0 15
 access-class MGMT-ONLY in
```

### edge-rtr-02 - XE-MGMT-04 HTTP/HTTPS management server disabled (high)

- **Why it matters:** The web UI is a common attack surface and is not used for CLI-managed routers.
- **Evidence:** found: 'ip http server'; found: 'ip http secure-server'
- **Fix:**

```
no ip http server
no ip http secure-server
```

### edge-rtr-02 - XE-AAA-01 Central AAA with TACACS+ and command accounting (high)

- **Why it matters:** Per-user login and an audit trail of every privileged command.
- **Evidence:** missing: /^aaa authentication login default group \S+/; missing: /^aaa accounting commands 15 default start-stop group \S+/
- **Fix:**

```
aaa authentication login default group LAB-TACACS local
aaa accounting commands 15 default start-stop group LAB-TACACS
```

### dc-leaf-01 - NX-LOG-01 Remote syslog and authenticated NTP (medium)


- **Evidence:** missing: /^ntp authenticate/; missing: /^ntp server \S+ .*key \d+/
- **Fix:**

```
logging server 192.0.2.200 6 use-vrf management
ntp authenticate
ntp server 192.0.2.220 use-vrf management key 1
```

### edge-rtr-01 - XE-MGMT-03 Idle session timeout is 15 minutes or less (medium)

- **Why it matters:** Abandoned sessions stay logged in with full privileges.
- **Evidence:** [line con 0] value 0 disables the limit (max 15)
- **Fix:**

```
line con 0
 exec-timeout 10 0
line vty 0 15
 exec-timeout 10 0
```

### edge-rtr-01 - XE-NTP-01 Authenticated NTP (medium)

- **Why it matters:** Correct, trusted time is needed to correlate logs during an incident.
- **Evidence:** missing: /^ntp authenticate/; missing: /^ntp server \S+ key \d+/
- **Fix:**

```
ntp authenticate
ntp authentication-key 1 md5 <key>
ntp trusted-key 1
ntp server 192.0.2.220 key 1
```

### edge-rtr-02 - XE-MGMT-03 Idle session timeout is 15 minutes or less (medium)

- **Why it matters:** Abandoned sessions stay logged in with full privileges.
- **Evidence:** [line con 0] value 0 disables the limit (max 15)
- **Fix:**

```
line con 0
 exec-timeout 10 0
line vty 0 15
 exec-timeout 10 0
```

### edge-rtr-02 - XE-LOG-01 Remote syslog configured (medium)

- **Why it matters:** Logs must survive a reload and reach the SIEM.
- **Evidence:** missing: /^logging host \S+/
- **Fix:**

```
logging host 192.0.2.200
logging source-interface Loopback0
```

### edge-rtr-02 - XE-NTP-01 Authenticated NTP (medium)

- **Why it matters:** Correct, trusted time is needed to correlate logs during an incident.
- **Evidence:** missing: /^ntp authenticate/; missing: /^ntp server \S+ key \d+/
- **Fix:**

```
ntp authenticate
ntp authentication-key 1 md5 <key>
ntp trusted-key 1
ntp server 192.0.2.220 key 1
```

### edge-rtr-02 - XE-SVC-01 Password encryption service enabled (low)

- **Why it matters:** Stops type-0 passwords from appearing in shared configs and backups.
- **Evidence:** missing: /^service password-encryption/
- **Fix:**

```
service password-encryption
```

### edge-rtr-02 - XE-BAN-01 Login banner present (low)

- **Why it matters:** Legal notice required before access in most security policies.
- **Evidence:** missing: /^banner (login|motd) /
- **Fix:**

```
banner login ^C Authorized access only. Activity is logged. ^C
```


