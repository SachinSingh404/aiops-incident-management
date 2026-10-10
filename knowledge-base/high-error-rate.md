# High HTTP error-rate triage

Use this local runbook when a service has a sustained increase in HTTP 5xx responses or an error-rate alert.

1. Confirm the error rate, affected service, status codes, and alert time window in Prometheus.
2. Use the alert request ID or trace ID to inspect the matching Loki logs and Tempo trace before changing a service.
3. Compare the first failures with recent deployments, dependency health, and upstream timeout or authentication errors.
4. Reduce impact with the approved local recovery procedure, then verify the error rate returns to its baseline.
5. Record the confirmed cause, actions, and supporting evidence in the incident resolution note.
