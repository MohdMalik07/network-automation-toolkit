# Config backup 2026-12-12_2215

Compared with previous run: **2026-12-12_2000**. 5 configs saved, **1 changed**.

| Device | Status | + lines | - lines |
|---|---|---|---|
| edge-rtr-01 | changed | 2 | 0 |
| edge-rtr-02 | unchanged | 0 | 0 |
| dc-leaf-01 | unchanged | 0 | 0 |
| campus-agg-01 | unchanged | 0 | 0 |
| fw-perim-01 | unchanged | 0 | 0 |

## edge-rtr-01

```diff
--- previous/edge-rtr-01.cfg
+++ current/edge-rtr-01.cfg
@@ -61,11 +61,13 @@
  neighbor 198.51.100.1 description ISP-A
  neighbor 203.0.113.1 remote-as 64501
  neighbor 203.0.113.1 description ISP-B
+ neighbor 203.0.113.1 shutdown
  neighbor 192.0.2.130 remote-as 65020
  neighbor 192.0.2.130 description DC-LEAF-01
 !
 ip access-list standard MGMT-ONLY
  10 permit 192.0.2.192 0.0.0.63
+ 15 permit 192.0.2.240 0.0.0.7
  20 deny any log
 !
 snmp-server group LAB-RO v3 priv read LAB-VIEW
```


