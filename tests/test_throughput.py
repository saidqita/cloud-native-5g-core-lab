import json
import re

from conftest import kubectl, record, ue_exec

SERVER = "iperf3-server.open5gs.svc.cluster.local"


def test_uplink_and_downlink_throughput():
    kubectl("rollout", "status", "deployment/iperf3-server", "--timeout=120s")
    addr = re.search(r"inet (10\.45\.\d+\.\d+)/", ue_exec("ip", "-4", "-o", "addr", "show", "uesimtun0")).group(1)
    for direction, flags in (("uplink", []), ("downlink", ["-R"])):
        out = ue_exec("iperf3", "-c", SERVER, "-B", addr, "-t", "10", "-J", *flags, timeout=60)
        mbps = json.loads(out)["end"]["sum_received"]["bits_per_second"] / 1e6
        record(f"throughput_{direction}_mbps", round(mbps, 1))
        assert mbps > 1, f"{direction} throughput only {mbps:.2f} Mbit/s"
