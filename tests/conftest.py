# Helpers shared by the tests. Everything goes through kubectl, so it runs the same in the VM and in CI.
import json
import os
import re
import statistics
import subprocess
import time
from datetime import datetime
from pathlib import Path

import pytest

NAMESPACE = os.environ.get("LAB_NAMESPACE", "open5gs")
UE_DEPLOYMENT = "deployment/ueransim-gnb-ues"
GNB_DEPLOYMENT = "deployment/ueransim-gnb"
IMSI_BASE = 999700000000001  # first phone, see helm/ueransim-values.yaml
# CI sets this to a pod IP, since GitHub runners may block ping to the internet
PING_TARGET = os.environ.get("PING_TARGET", "8.8.8.8")
RESULTS_DIR = Path(__file__).resolve().parent.parent / "results"
ANSI = re.compile(r"\x1b\[[0-9;]*m")
TIMESTAMP = re.compile(r"^\[(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3})\]")

_results = {}


def pytest_addoption(parser):
    parser.addoption("--ues", type=int, default=int(os.environ.get("UE_COUNT", "2")),
                     help="number of simulated phones (ues.count)")


@pytest.fixture(scope="session")
def ue_count(request):
    return request.config.getoption("--ues")


def kubectl(*args, check=True, timeout=120):
    cmd = ["kubectl", "-n", NAMESPACE, *args]
    done = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if check and done.returncode != 0:
        raise AssertionError(f"{' '.join(cmd)} failed: {done.stderr.strip()}")
    return done.stdout


def ue_exec(*command, check=True, timeout=120):
    return kubectl("exec", UE_DEPLOYMENT, "--", *command, check=check, timeout=timeout)


def logs(deployment):
    return ANSI.sub("", kubectl("logs", deployment, "--tail=-1"))


def imsi(index):
    return str(IMSI_BASE + index)


def ue_lines(log_text, index, ue_count):
    # with a single phone UERANSIM leaves out the [imsi|...] prefix
    if ue_count == 1:
        return log_text.splitlines()
    tag = f"[{imsi(index)}|"
    return [line for line in log_text.splitlines() if tag in line]


def parse_time(line):
    match = TIMESTAMP.match(line)
    return datetime.strptime(match.group(1), "%Y-%m-%d %H:%M:%S.%f") if match else None


def wait_for(predicate, timeout=180, interval=3):
    deadline = time.time() + timeout
    while time.time() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(interval)
    raise AssertionError(f"condition not met within {timeout} s")


def record(name, value):
    _results[name] = value


def summarize(values):
    return {"min": min(values), "median": statistics.median(values), "max": max(values), "n": len(values)}


def pytest_sessionfinish(session, exitstatus):
    if not _results:
        return
    RESULTS_DIR.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out = RESULTS_DIR / f"run-{stamp}.json"
    out.write_text(json.dumps({"timestamp": stamp, "exit_status": int(exitstatus), **_results}, indent=2) + "\n")
    print(f"\nResults written to {out}")
