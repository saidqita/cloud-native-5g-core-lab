# Cloud-native 5G core lab

![5G lab end-to-end](https://github.com/saidqita/cloud-native-5g-core-lab/actions/workflows/lab.yml/badge.svg)

A small 5G standalone network that runs on one VM. The core is Open5GS, running as microservices on
Kubernetes (k3s), and UERANSIM simulates the base station and the phones. I built it to see how a
cloud-native 5G core actually behaves, and what happens when parts of it fail.

Everything is installed with Helm and tested with pytest. On every push, GitHub Actions builds the whole lab
from scratch on a fresh runner and runs the tests. That is what the badge above shows.

## How it works

```mermaid
flowchart LR
  UE["UERANSIM phones (2 to 10)"]
  GNB["UERANSIM gNB"]
  AMF["AMF"]
  SMF["SMF"]
  UPF["UPF"]
  SBI["NRF, SCP, AUSF, UDM, UDR, PCF, NSSF, BSF"]
  DB[("MongoDB")]
  NET(("Internet and iperf3 server"))
  UE -- "simulated radio" --> GNB
  GNB -- "N2: NGAP over SCTP" --> AMF
  GNB -- "N3: GTP-U" --> UPF
  AMF -- "SBI, HTTP/2" --> SBI
  SMF -- "SBI, HTTP/2" --> SBI
  AMF -- "SBI, HTTP/2" --> SMF
  SMF -- "N4: PFCP" --> UPF
  SBI --> DB
  UPF -- "N6" --> NET
```

The phones reach the gNB over a simulated radio link. The gNB sends signalling to the AMF (N2) and user
data to the UPF (N3). The SMF programs the UPF over N4, the other core functions talk to each other over
HTTP/2, and subscriber data is kept in MongoDB. The core runs as 14 pods: 11 network functions, MongoDB,
the WebUI and a small pod that loads the test subscribers.

## Results

Measured with `pytest tests -v --ues N` on a VMware VM with 4 vCPU and 12 GB RAM (AMD Ryzen 5 7600X host).

| Phones | Registration (median) | Registration (max) | Ping (avg) | Uplink | Downlink |
| --- | --- | --- | --- | --- | --- |
| 2 | 39 ms | 42 ms | 14.2 ms | 440 Mbit/s | 460 Mbit/s |
| 5 | 55 ms | 58 ms | 14.1 ms | 428 Mbit/s | 466 Mbit/s |
| 10 | 111 ms | 150 ms | 13.8 ms | 424 Mbit/s | 466 Mbit/s |

Registration is timed from the phone sending its request to "Initial Registration is successful" in its log.
It gets slower with more phones because they all register at the same moment, and every registration goes
through the AMF, AUSF, UDM and MongoDB on the same 4 vCPUs.

Ping and throughput stay flat since only phone 1 sends traffic. Ping goes through the UPF to 8.8.8.8, so most
of those 14 ms is probably my home connection. Throughput is limited by the CPU, because the UPF and UERANSIM
forward every packet in software.

## Restart tests

These tests delete one core function's pod while phone 1 is pinging, then check whether data keeps flowing and
whether the network recovers on its own. I ran each one three times.

| Pod deleted | What happened |
| --- | --- |
| UPF | Data stopped and only came back after the gNB and phones were restarted and attached again (about 9 s). |
| SMF | Usually nothing. In one of three runs data stopped for 74 s. |
| AMF | Data kept flowing, but the gNB lost its N2 link and did not reconnect, so a new phone could not register. |
| NRF | Nothing noticeable. |

The UPF case was the most interesting one. The UPF log shows the SMF rebuilding both sessions on the new UPF
within about ten seconds, but the gNB keeps sending to the old UPF's pod IP. The UPF advertises its pod IP as
its N3 address, the gNB learns that address when the session is set up, and a restarted pod gets a new IP.
Giving the UPF a stable address is the next thing I want to try.

The AMF case almost slipped through. My first version of the test only checked that data still flowed, so it
passed. Reading the gNB log afterwards showed the N2 link was gone, and the test now checks for that too.

Full numbers and notes for each case are in [docs/results.md](docs/results.md).

## Security

By default any pod in the namespace can reach any core function. A plain pod I started could read subscriber
keys (K and OPc) straight out of MongoDB, which has no authentication in this setup, and the phones' pod could
query the NRF. The WebUI also signed its login tokens with a known default secret (CVE-2026-0622).

I added NetworkPolicies that block all incoming traffic and then allow only the interfaces each function needs,
and gave the WebUI random secrets from a Kubernetes Secret. Five tests in `tests/test_security.py` check that
an attacker pod is now blocked and that 5G still works. More in [docs/security.md](docs/security.md).

## Run it

You need an x86-64 Ubuntu 24.04 machine or VM with 4 vCPU, 8 GB RAM and 40 GB disk.

```bash
git clone https://github.com/saidqita/cloud-native-5g-core-lab.git && cd cloud-native-5g-core-lab
sudo modprobe sctp                     # N2 between the gNB and the AMF uses SCTP
curl -sfL https://get.k3s.io | sh -s - --disable traefik
mkdir -p ~/.kube && sudo cp /etc/rancher/k3s/k3s.yaml ~/.kube/config && sudo chown $USER ~/.kube/config
# install Helm 4 (https://helm.sh/docs/intro/install/), then:
helm upgrade --install open5gs oci://registry-1.docker.io/gradiantcharts/open5gs \
  --version 2.4.1 --namespace open5gs --create-namespace \
  --values helm/open5gs-values.yaml --wait --timeout 15m
helm upgrade --install ueransim-gnb oci://registry-1.docker.io/gradiantcharts/ueransim-gnb \
  --version 0.2.6 --namespace open5gs --values helm/ueransim-values.yaml --wait --timeout 10m
kubectl apply -f k8s/iperf3-server.yaml && kubectl -n open5gs rollout status deployment/iperf3-server
python3 -m venv .venv && . .venv/bin/activate && pip install -r tests/requirements.txt
pytest tests -v --ues 2
```

The restart tests delete pods, so they only run when you ask for them: `pytest tests -m resilience -v`
(about 8 minutes). For the security part:

```bash
kubectl apply -f k8s/networkpolicies.yaml
kubectl -n open5gs create secret generic webui-secrets \
  --from-literal=SECRET_KEY="$(openssl rand -hex 32)" \
  --from-literal=JWT_SECRET_KEY="$(openssl rand -hex 32)"
helm upgrade open5gs oci://registry-1.docker.io/gradiantcharts/open5gs --version 2.4.1 --namespace open5gs \
  --values helm/open5gs-values.yaml --values helm/open5gs-hardening-values.yaml --wait --timeout 15m
pytest tests -m security -v
```

## Problems along the way

[docs/notes.md](docs/notes.md) is my log of what went wrong and how I fixed it. For example, the subscriber
loader failed after a reboot because it tried to add subscribers that were already there, and the first
registration times were off by 13 seconds because the test counted a 10 s retry timer (T3511).

## Credits

Built on [Open5GS](https://open5gs.org/), [UERANSIM](https://github.com/aligungr/UERANSIM) and the
[Gradiant 5G charts](https://github.com/Gradiant/5g-charts). The setup started from Gradiant's
[Open5GS and UERANSIM tutorial](https://gradiant.github.io/5g-charts/open5gs-ueransim-gnb.html).
