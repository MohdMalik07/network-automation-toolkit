# Config backup 2026-12-17_0930

Compared with previous run: **2026-12-17_0900**. 3 configs saved, **1 changed**.

| Device | Status | + lines | - lines |
|---|---|---|---|
| edge-rtr-01 | changed | 1 | 1 |
| edge-rtr-02 | unchanged | 0 | 0 |
| dc-leaf-01 | unchanged | 0 | 0 |

## edge-rtr-01

```diff
--- previous/edge-rtr-01.cfg
+++ current/edge-rtr-01.cfg
@@ -149,7 +149,7 @@
 ip telnet comport receive window 4128
 ip telnet comport disconnect delay 0
 !
-no ip http server
+ip http server
 no ip http secure-server
 ip tftp arp-glean
 ip tftp blocksize 512
```


