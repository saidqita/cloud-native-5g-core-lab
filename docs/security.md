# Security

Three weaknesses in the default lab, how I showed them, the fix, and the test that proves the fix.

| Finding | Evidence | Fix | Proof |
| --- | --- | --- | --- |
| Flat pod network: the phones' pod could query the NRF API | `docs/security-before.txt` | NetworkPolicies in `k8s/networkpolicies.yaml`: deny all incoming traffic, then allow only the 5G interfaces | `test_phone_pod_cannot_query_the_nrf` and the three `test_attacker_pod_is_blocked` tests pass |
| MongoDB has no authentication: any pod could read every subscriber's K and OPc | `docs/security-before.txt` | Policy `allow-mongodb-from-data-users` | `test_attacker_pod_is_blocked[open5gs-mongodb-27017]` passes |
| The WebUI signs login tokens with a public default secret (CVE-2026-0622) | [CERT VU#458022](https://kb.cert.org/vuls/id/458022) | Random `SECRET_KEY` and `JWT_SECRET_KEY` in the Secret `webui-secrets`, loaded with `helm/open5gs-hardening-values.yaml` | The WebUI pod has both variables set |

Run the checks with `pytest tests -m security -v` after applying the policies.

Not covered in this lab: a real operator would also turn on MongoDB authentication, use TLS between the
network functions, and keep the WebUI off any network that users can reach.
