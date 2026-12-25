## 24 Dec: populate pod stuck after VM restart
Init log: E11000 duplicate key (imsi). Subscribers survived the restart, populate tried to add them again.
Fix: remove the 10 IMSIs before adding them. Applied with helm upgrade, all 16 pods running.

## 25 Dec: registration time showed 13 s instead of ~40 ms
After a restart the first registration failed with PAYLOAD_NOT_FORWARDED: the gNB wasn't connected to the AMF yet.
The phone retried after timer T3511 (10 s), and the test counted that wait.
Fix: the test now times only the attempt that succeeded (last "Sending Initial Registration" to success).
Also: wait for the iperf3 rollout before pytest, or the pod-readiness test fails.
