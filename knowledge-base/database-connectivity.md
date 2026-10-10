# Database connectivity triage

Use this local runbook when an application reports database errors, connection failures, timeouts, or unavailable health checks.

1. Confirm the application health and database readiness endpoints.
2. Correlate the request ID and trace ID with logs and traces before changing anything.
3. Verify connection saturation, dependency reachability, and recent configuration changes.
4. Record the verified remediation and the evidence used to resolve the incident.
