# Results

VM: VMware Workstation, 4 vCPU, 12 GB RAM, Ubuntu 24.04, k3s. Host CPU: AMD Ryzen 5 7600X 6-Core Processor.
One run of `pytest tests -v --ues N` per row. Raw output is in `results/`.

| Phones | Registration median (ms) | Registration max (ms) | Ping avg (ms) | Uplink (Mbit/s) | Downlink (Mbit/s) |
| --- | --- | --- | --- | --- | --- |
| 2 | 39 | 42 | 14.2 | 440.5 | 459.5 |
| 5 | 55 | 58 | 14.1 | 427.5 | 465.9 |
| 10 | 111 | 150 | 13.8 | 424.3 | 465.7 |

Registration = time from "Sending Initial Registration" to "Initial Registration is successful" in the UE log.
Ping = phone 1 to 8.8.8.8 through the UPF. Throughput = iperf3 from phone 1 to a pod in the cluster, 10 s each way.

## Notes

Registration slows down with more phones (39 ms median with 2, 111 ms with 10, worst case 150 ms).
All phones attach at once when the pod starts and the core functions share 4 vCPUs, so requests queue.

Ping and throughput barely change since only phone 1 sends traffic. Throughput is CPU bound because
the UPF and UERANSIM forward packets in software.

Only one run per size, so the small uplink drop is probably noise.
