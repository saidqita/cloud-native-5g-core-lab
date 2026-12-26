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

## Restart tests

Three runs of `pytest tests -m resilience -v` with 2 phones. Phone 1 pings 8.8.8.8 every 0.2 s for 90 s,
and one pod is deleted after 10 s. Values are medians of the three runs unless noted.

| Pod deleted | New pod ready (s) | Longest data gap (s) | Data back by itself | gNB still connected to AMF | Re-attach (s) |
| --- | --- | --- | --- | --- | --- |
| UPF | 6.8 | 80 (to end of test) | no, 0 of 3 | yes | 8.6 |
| SMF | 6.8 | 0.2 (one run: 73.8) | 2 of 3 runs | yes | 30.6 (that one run) |
| AMF | 6.7 | 0.2 | yes | no, 0 of 3 | 36.7 |
| NRF | 15.6 | 0.2 | yes | yes | - |

A 0.2 s gap is one ping interval, so no replies were lost.

UPF: the UPF log shows the SMF re-creating both sessions on the new UPF within about 10 s, but the gNB keeps
sending GTP-U to the old UPF pod IP. The UPF advertises its pod IP for N3 and the new pod gets a new one,
so data only comes back after a re-attach.

SMF: data normally keeps flowing because it goes through the UPF, not the SMF. One run in three lost data
for 73.8 s and I have not found why yet. The UPF also keeps the old SMF's sessions after the restart
(session count went 2, 4, 6).

AMF: data keeps flowing, but the gNB loses its SCTP/N2 link and UERANSIM never reconnects, so a new phone
could not register. A re-attach fixes it.

NRF: no effect, since nothing needed a lookup during the test. The new NRF pod takes longer to become ready
than the others.
