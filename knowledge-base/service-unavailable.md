# Service unavailable triage

Use this local runbook when an availability check fails, a service is unavailable, or Prometheus reports a target as down.

1. Confirm the scrape target state and the application health endpoint from the local monitoring stack.
2. Check container status, recent application logs, and dependency readiness before restarting anything.
3. Identify whether the failure is isolated to one service, a network path, or a shared dependency.
4. Restore the service using the approved local procedure and verify health, scrape availability, and dependent requests.
5. Capture the recovery time and evidence links in the incident timeline and report.
