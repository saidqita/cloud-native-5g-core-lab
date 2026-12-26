# Phase 3: delete one core pod while phone 1 pings through the core, and measure what happens.
# Recorded per function: pod_ready_s, max_gap_s (longest silence), recovered_alone (data came back),
# n2_up (gNB still connected to the AMF), and reattach_s if a restart of the gNB and phones was needed.
# Run with: pytest tests -m resilience -v
import json
import re
import subprocess
import time

import pytest

from conftest import (GNB_DEPLOYMENT, NAMESPACE, PING_TARGET, RESULTS_DIR, UE_DEPLOYMENT, kubectl, logs, record,
                      ue_exec, ue_lines, wait_for)

WINDOW_S = 90  # seconds of background ping per test
REPLY = re.compile(r"^\[(\d+\.\d+)\] \d+ bytes from")


def ready_pod(selector, not_named=None):
    pods = json.loads(kubectl("get", "pods", "-l", selector, "-o", "json"))["items"]
    for pod in pods:
        name = pod["metadata"]["name"]
        conditions = {c["type"]: c["status"] for c in pod["status"].get("conditions", [])}
        if name != not_named and conditions.get("Ready") == "True" and not pod["metadata"].get("deletionTimestamp"):
            return name
    return None


def phones_have_sessions():
    text = logs(UE_DEPLOYMENT)
    return all(any("PDU Session establishment is successful" in l for l in ue_lines(text, i, 2)) for i in range(2))


def ping_works():
    out = ue_exec("ping", "-c", "3", "-W", "2", "-I", "uesimtun0", PING_TARGET, check=False, timeout=30)
    return re.search(r"\b[1-9]\d* received", out) is not None


def n2_up():
    # the gNB's last NG Setup has to come after its last SCTP shutdown, or it has no link to the AMF
    lines = logs(GNB_DEPLOYMENT).splitlines()
    setups = [n for n, l in enumerate(lines) if "NG Setup procedure is successful" in l]
    downs = [n for n, l in enumerate(lines) if "SCTP association shutdown" in l]
    return bool(setups) and (not downs or setups[-1] > downs[-1])


def gap_stats(replies, killed_at, window_end):
    after_kill = [t for t in replies if t > killed_at]
    edges = [killed_at, *after_kill, window_end]
    max_gap_s = round(max(b - a for a, b in zip(edges, edges[1:])), 1)
    recovered_alone = any(t > window_end - 10 for t in after_kill)
    return max_gap_s, recovered_alone


def save_logs(tag):
    # keep the evidence when something gets stuck, before the next restart wipes the logs
    folder = RESULTS_DIR / "diagnostics"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{tag}-pods.txt").write_text(kubectl("get", "pods", "-o", "wide", check=False))
    for name in ("ueransim-gnb", "ueransim-gnb-ues", "open5gs-amf", "open5gs-smf", "open5gs-upf"):
        (folder / f"{tag}-{name}.log").write_text(kubectl("logs", f"deployment/{name}", "--tail=400", check=False))
    return folder


def reattach():
    # restart the gNB and wait for NG Setup, then restart the phones and wait until phone 1 can ping
    start = time.time()
    steps = [("gNB connected to the AMF", GNB_DEPLOYMENT, n2_up, 120),
             ("phones attached and pinging", UE_DEPLOYMENT, lambda: phones_have_sessions() and ping_works(), 180)]
    for label, deployment, ready, timeout in steps:
        kubectl("rollout", "restart", deployment)
        kubectl("rollout", "status", deployment, "--timeout=180s", timeout=200)
        try:
            wait_for(ready, timeout=timeout)
        except AssertionError:
            folder = save_logs(f"reattach-{time.strftime('%H%M%S')}")
            raise AssertionError(f"re-attach stuck at: {label}. Logs saved in {folder}") from None
    return round(time.time() - start, 1)


@pytest.fixture(autouse=True)
def healthy_start():
    # make sure each test starts and ends with working phones and a working N2 link
    if not (ping_works() and n2_up()):
        reattach()
    yield
    if not (ping_works() and n2_up()):
        reattach()


@pytest.mark.resilience
@pytest.mark.parametrize("nf", ["upf", "smf", "amf", "nrf"])
def test_restart_network_function(nf):
    selector = f"app.kubernetes.io/name={nf},app.kubernetes.io/instance=open5gs"
    old = ready_pod(selector)
    assert old, f"no ready {nf} pod before the test"

    ping_started = time.time()
    ping = subprocess.Popen(
        ["kubectl", "-n", NAMESPACE, "exec", UE_DEPLOYMENT, "--",
         "ping", "-D", "-i", "0.2", "-w", str(WINDOW_S), "-I", "uesimtun0", PING_TARGET],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    time.sleep(10)  # some normal traffic before the kill
    killed_at = time.time()
    kubectl("delete", "pod", old, "--wait=false")
    wait_for(lambda: ready_pod(selector, not_named=old), timeout=240, interval=1)
    pod_ready_s = round(time.time() - killed_at, 1)

    output, _ = ping.communicate(timeout=WINDOW_S + 30)
    replies = [float(m.group(1)) for m in map(REPLY.match, output.splitlines()) if m]
    assert replies, "no ping replies at all; check that the phone was attached"
    max_gap_s, recovered_alone = gap_stats(replies, killed_at, ping_started + WINDOW_S)

    n2 = n2_up()
    result = {"pod_ready_s": pod_ready_s, "max_gap_s": max_gap_s, "recovered_alone": recovered_alone, "n2_up": n2}
    if not recovered_alone or not n2:
        result["reattach_s"] = reattach()
    record(f"restart_{nf}", result)
    assert ping_works(), f"data path did not come back after restarting {nf}"
