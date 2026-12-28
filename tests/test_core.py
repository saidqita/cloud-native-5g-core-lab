import json
import re

from conftest import (GNB_DEPLOYMENT, PING_TARGET, UE_DEPLOYMENT, imsi, kubectl, logs, parse_time,
                      record, summarize, ue_exec, ue_lines, wait_for)


def test_all_pods_ready():
    pods = json.loads(kubectl("get", "pods", "-o", "json"))["items"]
    not_ready = [p["metadata"]["name"] for p in pods
                 if not all(c.get("ready") for c in p["status"].get("containerStatuses", []))]
    assert pods, "no pods found in the namespace"
    assert not not_ready, f"pods not ready: {not_ready}"


def test_gnb_ng_setup():
    assert "NG Setup procedure is successful" in logs(GNB_DEPLOYMENT)


def test_every_phone_registers_and_gets_a_session(ue_count):
    def all_done():
        text = logs(UE_DEPLOYMENT)
        return all(any("PDU Session establishment is successful" in l for l in ue_lines(text, i, ue_count))
                   for i in range(ue_count)) and text
    text = wait_for(all_done, timeout=180)

    durations_ms = []
    for i in range(ue_count):
        lines = ue_lines(text, i, ue_count)
        done = [n for n, l in enumerate(lines) if "Initial Registration is successful" in l]
        assert done, f"phone {imsi(i)} never registered"
        # time only the attempt that worked: earlier ones fail while the gNB is still connecting to the AMF
        sent = [l for l in lines[:done[0]] if "Sending Initial Registration" in l]
        start = parse_time(sent[-1]) if sent else next(t for t in map(parse_time, lines) if t)
        end = parse_time(lines[done[0]])
        durations_ms.append((end - start).total_seconds() * 1000)
    record("ues", ue_count)
    record("registration_ms", summarize(durations_ms))


def test_every_phone_has_a_tunnel_address(ue_count):
    addresses = []
    for i in range(ue_count):
        # right after a phone restart the tunnel can take a moment to appear
        out = wait_for(lambda: ue_exec("ip", "-4", "-o", "addr", "show", f"uesimtun{i}", check=False), timeout=60)
        match = re.search(r"inet (10\.45\.\d+\.\d+)/", out)
        assert match, f"uesimtun{i} has no 10.45.x.x address: {out!r}"
        addresses.append(match.group(1))
    assert len(set(addresses)) == ue_count, f"duplicate addresses: {addresses}"


def test_ping_through_the_core():
    out = ue_exec("ping", "-c", "10", "-i", "0.2", "-I", "uesimtun0", PING_TARGET, timeout=60)
    loss = float(re.search(r"([\d.]+)% packet loss", out).group(1))
    rtt = re.search(r"= ([\d.]+)/([\d.]+)/([\d.]+)/", out)
    record("ping_loss_percent", loss)
    record("ping_rtt_ms", {"min": float(rtt.group(1)), "avg": float(rtt.group(2)), "max": float(rtt.group(3))})
    assert loss == 0.0


def test_http_from_every_phone(ue_count):
    for i in range(ue_count):
        code = ue_exec("curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "--max-time", "15",
                       "--interface", f"uesimtun{i}", "http://example.com/", timeout=30)
        assert code == "200", f"phone {i} got HTTP {code}"
