# HookForge Roadmap

## v0.1.0 (Current)
- Multi-workspace RBAC, API keys, and JWT refresh rotation
- Envelope-encrypted webhook secrets & raw-byte HMAC-SHA256 ingestion
- SSRF-protected async delivery engine, configurable retries, dead-lettering, and event replay
- Vue 3 + ECharts developer dashboard, cURL generator, and Docker Compose stack

## v0.2.0 (Next Milestones)
- Inbound provider signature adapters (Stripe, GitHub, Shopify, Slack)
- Outgoing signed delivery headers (`X-HookForge-Signature` on forwarded payloads)
- Scheduled event retention purge cron in ARQ worker
- OpenTelemetry tracing & Prometheus `/metrics` endpoint
- Email / SMTP adapter for password reset and alerting webhooks
