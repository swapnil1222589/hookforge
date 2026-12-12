# Security Architecture & Threat Model

HookForge treats security as a core architectural requirement. However, no software is "secure out of the box" without proper deployment hardening. Below is what is implemented in code and what remains the operator's responsibility.

## Implemented Security Controls

1. **Password Storage**: Argon2id (`argon2-cffi`, 64 MiB memory, 3 iterations, parallelism 4) with automatic rehash detection.
2. **JWT & Refresh Token Security**:
   - Short-lived signed JWT access tokens (`ACCESS_TOKEN_EXPIRE_MINUTES=15`).
   - Opaque refresh tokens stored as SHA-256 hashes in `refresh_tokens`, rotated on every `/auth/refresh`, with family-wide revocation on token reuse detection.
3. **Envelope Encryption for Signing Secrets**:
   - Each webhook signing secret is encrypted using a unique 256-bit AES-GCM Data Encryption Key (DEK).
   - The DEK is wrapped by the master `SECRET_ENCRYPTION_KEY` (Fernet).
   - Plaintext secrets are returned **only once** at creation or rotation and never exposed on list/detail endpoints.
4. **Raw-Byte HMAC-SHA256 Verification**:
   - Signatures are verified over the exact `await request.body()` bytes using `hmac.compare_digest` before JSON parsing.
   - Optional `X-HookForge-Timestamp` replay window (`timestamp_tolerance_seconds`, default 300s).
5. **SSRF & DNS-Rebinding Defense**:
   - Blocks loopback (`127.0.0.0/8`, `::1`), private (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `fc00::/7`), link-local / cloud metadata (`169.254.0.0/16`, `fe80::/10`), CGNAT (`100.64.0.0/10`), multicast, and IPv4-mapped IPv6 addresses.
   - Resolves DNS prior to connection and pins the TCP connection to the validated IP (`_PinnedSSRFTransport`), neutralizing DNS rebinding.
   - Disables HTTP redirects (`follow_redirects=False`) on outgoing deliveries.
6. **Workspace Isolation & RBAC**:
   - Every workspace-scoped API checks `WorkspaceMember` role (`viewer < developer < admin < owner`) or `ApiKey` workspace binding on the backend.
7. **Header Sanitization & Request Limits**:
   - Sensitive request headers (`Authorization`, `Cookie`, `X-API-Key`, `*secret*`, `*token*`) are redacted to `[REDACTED]` before storage.
   - Payload size capped by `MAX_INGEST_PAYLOAD_BYTES` (default 1 MiB); response capture capped by `MAX_DELIVERY_RESPONSE_BYTES` (64 KiB).
   - Per-IP sliding-window rate limiting and HTTP security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`).

## Production Deployment Threat Model & Operator Checklist

- **TLS / HTTPS Termination**: Nginx in `docker-compose.yml` listens on HTTP `:8080` for local development. In production, terminate TLS 1.2+ at a load balancer or Nginx with Let's Encrypt and enable HSTS.
- **Secret Management**: Replace `JWT_SECRET_KEY` and `SECRET_ENCRYPTION_KEY` in `.env` with high-entropy keys stored in a secrets manager (AWS KMS/Secrets Manager, HashiCorp Vault, etc.).
- **Rate Limiter Scaling**: The built-in rate limiter uses in-memory sliding windows per backend worker process. For multi-replica horizontal scaling, front with Redis-backed rate limiting or an API gateway / WAF.
- **SMTP Integration for Password Reset**: In `development`/`test`, `/auth/password-reset/request` returns `debug_reset_token` for convenience. In `production`, `debug_reset_token` is suppressed; configure an external SMTP/transactional email provider before enabling self-service password resets in production.
- **Egress Network Policy**: Complement application-level SSRF checks with Kubernetes `NetworkPolicy` or VPC egress firewall rules blocking access from the worker pods to internal VPC subnets and cloud metadata endpoints (`169.254.169.254`).
