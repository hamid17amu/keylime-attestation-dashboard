# Keylime Remote Attestation Dashboard

A lightweight web dashboard for viewing remote agents registered with a Keylime Verifier.

The app provides a browser-based overview of the agents returned by the Keylime Verifier API. It is intended as a small, local dashboard for a Keylime test environment, such as a QEMU/KVM guest running a Keylime Agent with a TPM 2.0 device.

## Features

- Displays the agents returned by the Keylime Verifier.
- Provides summary information and a device/agent view.
- Refreshes the dashboard periodically (every 5 seconds).
- Uses the Keylime Verifier's HTTPS API.
- Supports mutual TLS using a client certificate and private key.
- Keeps the Keylime API credentials and connection settings in environment variables.

> **Scope:** This is a starter dashboard, not a complete attestation-management platform. The current implementation lists agents from the Verifier API. It does not independently collect PCR 7/8/9 values, display a verified event log, or provide a complete attestation-history timeline. Do not treat agent registration alone as proof that attestation passed.

## Architecture

```text
Browser
   |
   | HTTP
   v
Keylime Dashboard (Python HTTP server)
   |
   | HTTPS + client certificate
   v
Keylime Verifier API
   |
   v
Registered Keylime Agents
```

For the QEMU/KVM test setup, the dashboard can run on the Ubuntu host alongside the Keylime Verifier. The guest runs the Keylime Agent and exposes its agent port through QEMU networking as configured in the guest setup.

## Requirements

- Python 3.8 or newer
- A reachable Keylime Verifier
- Verifier API client certificate, private key, and CA certificate when the Verifier requires mutual TLS
- A modern web browser

The dashboard backend uses Python's standard library; no third-party Python packages are required by the starter implementation.

## Project layout

```text
keylime-dashboard/
├── app.py
├── .env.example
├── README.md
└── static/
    └── index.html
```

## Configuration

1. Change to the project directory:

   ```bash
   cd keylime-dashboard
   ```

2. Copy the example environment file:

   ```bash
   cp .env.example .env
   ```

3. Edit `.env` and set the values for your Verifier and certificate files.

Example configuration:

```dotenv
KEYLIME_VERIFIER_URL=https://127.0.0.1:8881
KEYLIME_API_VERSION=2.6

KEYLIME_CLIENT_CERT=/var/lib/keylime/cv_ca/client-cert.crt
KEYLIME_CLIENT_KEY=/var/lib/keylime/cv_ca/client-private.pem
KEYLIME_CA_CERT=/var/lib/keylime/cv_ca/cacert.crt
KEYLIME_VERIFY_TLS=true

DASHBOARD_HOST=127.0.0.1
DASHBOARD_PORT=8080
```

### Configuration reference

| Variable | Purpose |
|---|---|
| `KEYLIME_VERIFIER_URL` | Base URL of the Keylime Verifier |
| `KEYLIME_API_VERSION` | Verifier API version; use `2.6` for the described test environment |
| `KEYLIME_CLIENT_CERT` | Client certificate used for mutual TLS |
| `KEYLIME_CLIENT_KEY` | Private key matching the client certificate |
| `KEYLIME_CA_CERT` | CA certificate used to verify the Verifier's TLS certificate |
| `KEYLIME_VERIFY_TLS` | Keep `true` to verify the Verifier's TLS certificate |
| `DASHBOARD_HOST` | Address on which the dashboard HTTP server listens |
| `DASHBOARD_PORT` | Dashboard listening port |

Do not commit `.env`, private keys, or other secret material to source control.

## Certificate permissions

If the dashboard is run as an unprivileged user, that user must be able to traverse the parent directories and read the required certificate files.

Prefer granting the dashboard user/group the minimum required access. For example, use a dedicated group or filesystem ACLs to grant traversal and read access to only the required certificate directory and files. Avoid making `/var/lib/keylime` or private-key files world-readable.

After changing group membership, start a new login session so the process receives the updated group list.

Check access as the account that will run the dashboard:

```bash
namei -l /var/lib/keylime/cv_ca/client-private.pem
test -r /var/lib/keylime/cv_ca/client-cert.crt && echo "client certificate readable"
test -r /var/lib/keylime/cv_ca/client-private.pem && echo "client key readable"
test -r /var/lib/keylime/cv_ca/cacert.crt && echo "CA certificate readable"
```

## Run the dashboard

From the project directory:

```bash
python3 app.py
```

Then open:

```text
http://127.0.0.1:8080
```

If you change `DASHBOARD_HOST` or `DASHBOARD_PORT`, use the corresponding address and port in your browser.

To make the dashboard reachable from another machine, configure the listen address and network firewall deliberately. The dashboard's browser-facing HTTP service should not be exposed to an untrusted network without adding appropriate authentication and HTTPS protection.

## Verify the Keylime Verifier connection

Before troubleshooting the dashboard, check that the Verifier API is reachable with the configured client certificate.

For the example configuration:

```bash
sudo curl --verbose \
  --cacert /var/lib/keylime/cv_ca/cacert.crt \
  --cert /var/lib/keylime/cv_ca/client-cert.crt \
  --key /var/lib/keylime/cv_ca/client-private.pem \
  https://127.0.0.1:8881/v2.6/agents
```

A successful response should be an HTTP success response containing JSON from the Verifier. For example, the response may include a `results.uuids` field.

This confirms API connectivity and access. It does **not** by itself confirm that an agent has passed remote attestation.

To inspect an individual agent, use its UUID:

```bash
AGENT_UUID="replace-with-agent-uuid"

sudo curl --verbose \
  --cacert /var/lib/keylime/cv_ca/cacert.crt \
  --cert /var/lib/keylime/cv_ca/client-cert.crt \
  --key /var/lib/keylime/cv_ca/client-private.pem \
  "https://127.0.0.1:8881/v2.6/agents/${AGENT_UUID}"
```

Check the response fields provided by your Verifier version for the agent's attestation state. In particular, distinguish registration from an attestation result such as `PASS`, `FAIL`, or `PENDING`.

## Dashboard API routes

The dashboard backend exposes these local routes:

| Route | Purpose |
|---|---|
| `/api/health` | Dashboard/backend health check |
| `/api/agents` | Retrieves the agent list from the Verifier |
| `/api/agent/<uuid>` | Agent-specific dashboard route |

The browser UI is served from the `static/` directory.

## Troubleshooting

### TLS certificate or private-key permission error

- Confirm each configured path exists.
- Confirm the dashboard process can traverse every parent directory.
- Confirm it can read the client certificate, matching private key, and CA certificate.
- Check that the client certificate and private key belong together.
- Keep TLS verification enabled; do not use disabled verification as a routine fix.

Useful checks:

```bash
ls -l /var/lib/keylime/cv_ca/
namei -l /var/lib/keylime/cv_ca/client-private.pem
```

### Verifier returns an error

- Confirm the Verifier service is running.
- Confirm the configured URL and API version are correct.
- Test the endpoint with `curl` and the same certificates used by the dashboard.
- Inspect the Verifier logs:

  ```bash
  sudo journalctl -u keylime_verifier -f
  ```

### Agent list is empty

- Confirm the agent has been registered with the Verifier.
- Check the response from `/v2.6/agents` directly.
- Confirm the dashboard is configured for the same API version as the Verifier.
- Check the dashboard terminal output for API or JSON parsing errors.

### Agent is registered but has not passed attestation

Registration and attestation are different states. Use the individual agent endpoint and the Keylime Verifier logs to determine whether the agent is pending, passing, or failing attestation. Also verify that the expected TPM, measured-boot policy, and PCR policy are configured correctly.

## Security notes

- Keep the dashboard bound to `127.0.0.1` unless remote access is specifically required.
- Do not expose the dashboard publicly as-is; the starter app does not provide user authentication.
- Keep TLS certificate verification enabled.
- Protect the client private key and `.env` file.
- Use least-privilege filesystem permissions for certificate access.
- Do not place secrets, private keys, or sensitive agent data in frontend JavaScript.
- Treat dashboard data as monitoring information; use the Keylime Verifier and its configured policies as the source of truth for attestation decisions.

## Current limitations and possible next steps

The starter app is intentionally small. Before using it as an operational monitoring system, consider implementing and testing:

1. Correct parsing of all agent-list response shapes returned by the deployed Verifier version.
2. Per-agent detail retrieval and display of the actual Verifier attestation state.
3. Clear handling of API errors, timeouts, and unavailable agents.
4. Authenticated access and HTTPS for the dashboard itself if it is used remotely.
5. Attestation event/history views based on actual Verifier data.
6. PCR and measured-boot evidence views, where supported by the configured Keylime policy and data sources.
7. Automated tests against the exact Keylime Verifier API version in use.

## License

Add the license appropriate for your project before redistributing this application.