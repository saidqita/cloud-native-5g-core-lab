# Phase 5: an unrelated pod in the namespace must not reach the core's internals.
# Run with: pytest tests -m security -v   (after applying k8s/networkpolicies.yaml)
import pytest

from conftest import kubectl, ue_exec

ATTACKER = "attacker"
IMAGE = "docker.io/library/mongo:8.0.34"  # already on the node because MongoDB uses it


@pytest.fixture(scope="module")
def attacker():
    kubectl("delete", "pod", ATTACKER, "--ignore-not-found", "--wait=true")
    kubectl("run", ATTACKER, f"--image={IMAGE}", "--restart=Never", "--command", "--", "sleep", "3600")
    kubectl("wait", "--for=condition=Ready", f"pod/{ATTACKER}", "--timeout=120s", timeout=150)
    yield ATTACKER
    kubectl("delete", "pod", ATTACKER, "--wait=false")


def reachable_from(pod, host, port):
    out = kubectl("exec", pod, "--", "bash", "-c",
                  f"timeout 3 bash -c '</dev/tcp/{host}/{port}' && echo OPEN || echo BLOCKED", check=False, timeout=30)
    return "OPEN" in out


@pytest.mark.security
@pytest.mark.parametrize("host,port", [("open5gs-nrf-sbi", 7777), ("open5gs-udr-sbi", 7777), ("open5gs-mongodb", 27017)])
def test_attacker_pod_is_blocked(attacker, host, port):
    assert not reachable_from(attacker, host, port), f"{host}:{port} is reachable from an unrelated pod"


@pytest.mark.security
def test_phone_pod_cannot_query_the_nrf():
    out = ue_exec("curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "--max-time", "5", "--http2-prior-knowledge",
                  "http://open5gs-nrf-sbi:7777/nnrf-disc/v1/nf-instances?target-nf-type=UDM&requester-nf-type=AMF",
                  check=False, timeout=30)
    assert out.strip() in ("000", ""), f"the UE pod reached the NRF (HTTP {out.strip()})"


@pytest.mark.security
def test_core_still_works_with_policies():
    # the policies must not break the 5G service itself
    out = ue_exec("curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "--max-time", "15",
                  "--interface", "uesimtun0", "http://example.com/", timeout=30)
    assert out == "200"
