## 24 Dec: populate pod stuck after VM restart
Init log: E11000 duplicate key (imsi). Subscribers survived the restart, populate tried to add them again.
Fix: remove the 10 IMSIs before adding them. Applied with helm upgrade, all 16 pods running.

## 25 Dec: registration time showed 13 s instead of ~40 ms
After a restart the first registration failed with PAYLOAD_NOT_FORWARDED: the gNB wasn't connected to the AMF yet.
The phone retried after timer T3511 (10 s), and the test counted that wait.
Fix: the test now times only the attempt that succeeded (last "Sending Initial Registration" to success).
Also: wait for the iperf3 rollout before pytest, or the pod-readiness test fails.

## 26 Dec: restart tests, runs 1 and 2
UPF restart: data never came back by itself. The UPF log shows the SMF re-created both sessions on the new UPF
within 10 s, but the gNB kept sending GTP-U to the old pod IP. The UPF advertises its pod IP for N3
(gtpu dev eth0, no advertise address), and a new pod gets a new IP. A re-attach fixed it in about 5 s.
AMF restart: data kept flowing, but the gNB's SCTP link to the AMF went down and UERANSIM never reconnected
(no new NG Setup in the gNB log). Added an n2_up check to the test so it notices and re-attaches.
SMF restart: no data loss in run 1, a 70 s outage in run 2. Cause not found yet. The old SMF's sessions
are never removed from the UPF (session count went 2, 4, 6).
AMF re-attach in run 2 did not finish within 180 s, but a second re-attach worked right away.
No errors in the AMF log. Still open.

README badge: ![5G lab end-to-end](https://github.com/saidqita/cloud-native-5g-core-lab/actions/workflows/lab.yml/badge.svg)
