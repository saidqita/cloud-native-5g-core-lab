## 24 Dec: populate pod stuck after VM restart
Init log: E11000 duplicate key (imsi). Subscribers survived the restart, populate tried to add them again.
Fix: remove the 10 IMSIs before adding them. Applied with helm upgrade, all 16 pods running.
