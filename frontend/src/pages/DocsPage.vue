<script setup lang="ts">
const pythonExample = `import hashlib, hmac, time, requests

secret = "whsec_your_endpoint_secret"
raw_body = b'{"event":"payment.success","amount":4900}'
timestamp = str(int(time.time()))

signed_payload = f"{timestamp}.".encode("utf-8") + raw_body
signature = "sha256=" + hmac.new(
    secret.encode("utf-8"), signed_payload, hashlib.sha256
).hexdigest()

resp = requests.post(
    "https://your-hookforge-host/api/v1/ingest/ep_123456",
    data=raw_body,
    headers={
        "Content-Type": "application/json",
        "X-HookForge-Timestamp": timestamp,
        "X-HookForge-Signature": signature,
    },
)`;

const nodeExample = `import crypto from "node:crypto";

const secret = process.env.HOOKFORGE_SECRET;
const rawBody = JSON.stringify({ event: "payment.success", amount: 4900 });
const timestamp = Math.floor(Date.now() / 1000).toString();

const digest = crypto
  .createHmac("sha256", secret)
  .update(\`\${timestamp}.\${rawBody}\`)
  .digest("hex");

await fetch("https://your-hookforge-host/api/v1/ingest/ep_123456", {
  method: "POST",
  headers: {
    "Content-Type": "application/json",
    "X-HookForge-Timestamp": timestamp,
    "X-HookForge-Signature": \`sha256=\${digest}\`,
  },
  body: rawBody,
});`;
</script>

<template>
  <div class="max-w-4xl space-y-6">
    <div>
      <h1 class="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
        Developer Documentation
      </h1>
      <p class="mt-0.5 text-sm text-slate-600 dark:text-slate-400">
        Signature verification specification, replay protection, and OpenAPI reference.
      </p>
    </div>

    <div class="glass-card space-y-3 rounded-2xl p-6 text-sm text-slate-700 dark:text-slate-300">
      <h2 class="text-base font-semibold text-slate-900 dark:text-white">
        1. HMAC-SHA256 Signature Specification
      </h2>
      <p>
        HookForge computes HMAC-SHA256 over the exact raw request bytes without JSON parsing or key
        reordering.
      </p>
      <ul class="list-disc space-y-1.5 pl-5 text-xs text-slate-600 dark:text-slate-400">
        <li>
          <strong class="text-slate-900 dark:text-slate-200">Standard mode:</strong>
          <code class="text-blue-600 dark:text-cyan-300">
            X-HookForge-Signature: sha256=&lt;hex(HMAC_SHA256(secret, raw_body))&gt;
          </code>
        </li>
        <li>
          <strong class="text-slate-900 dark:text-slate-200">Timestamped replay-protection mode:</strong>
          Include
          <code class="text-blue-600 dark:text-cyan-300">X-HookForge-Timestamp: &lt;unix_epoch_seconds&gt;</code>
          and sign <code class="text-blue-600 dark:text-cyan-300">{timestamp}.{raw_body}</code>. Tolerance defaults to 300s.
        </li>
      </ul>
    </div>

    <div class="glass-card space-y-3 rounded-2xl p-6">
      <h2 class="text-base font-semibold text-slate-900 dark:text-white">2. Python Example</h2>
      <pre class="overflow-x-auto rounded-xl bg-slate-950 p-4 font-mono text-xs text-cyan-200">{{ pythonExample }}</pre>
    </div>

    <div class="glass-card space-y-3 rounded-2xl p-6">
      <h2 class="text-base font-semibold text-slate-900 dark:text-white">3. Node.js Example</h2>
      <pre class="overflow-x-auto rounded-xl bg-slate-950 p-4 font-mono text-xs text-emerald-200">{{ nodeExample }}</pre>
    </div>

    <div class="glass-card rounded-2xl p-6 text-sm text-slate-700 dark:text-slate-300">
      <h2 class="text-base font-semibold text-slate-900 dark:text-white">4. Interactive OpenAPI / Swagger</h2>
      <p class="mt-1 text-xs text-slate-600 dark:text-slate-400">
        Full REST schema documentation is served directly by the FastAPI backend at
        <a href="/docs" target="_blank" rel="noreferrer" class="font-medium text-blue-600 underline dark:text-cyan-400">
          /docs
        </a>
        and
        <a href="/redoc" target="_blank" rel="noreferrer" class="font-medium text-blue-600 underline dark:text-cyan-400">
          /redoc
        </a>.
      </p>
    </div>
  </div>
</template>
