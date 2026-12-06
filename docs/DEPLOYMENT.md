# Deployment guide and readiness checklist

## Current status
Do not expose the current local MVP directly to the public internet. It has basic file validation and safe filenames, but it is not a completed hardened SaaS service. Before public launch, implement and verify authentication/ownership, distributed rate limiting, CSRF protection if cookies are introduced, malware scanning, durable job repository, asynchronous worker queue, expiry scheduler, S3 private storage/presigned uploads, audit logging, and security/load testing.

## Controlled beta on Render
The root `Dockerfile` builds the frontend and API into one container and serves both from the same origin. Create a Render Blueprint using `render.yaml`; it uses a free single instance with ephemeral storage at `/tmp/documerge` and no persistent disk. Configure `GOOGLE_CLIENT_ID` in the Render service and register the service URL as an authorized JavaScript origin in Google Cloud. Render generates `SESSION_SECRET`. Set `GOOGLE_API_KEY` only if public Drive link import is required.

Render's free service sleeps after 15 minutes without traffic; waking it can take about a minute. Its local filesystem is erased when it sleeps, restarts, or redeploys, so both files and job history disappear. Free instances have limited CPU and memory; the Blueprint lowers upload limits accordingly. This is a demo deployment, not a public-production architecture, and has no rate limiting, malware scanning, durable job store, or scheduled retention cleanup.

## Local Docker
1. Install Docker Desktop / Docker Engine and Compose.
2. `cp .env.example .env` (PowerShell: `Copy-Item .env.example .env`).
3. `docker compose up --build`.
4. Visit `http://localhost:8080`, API docs at `http://localhost:8000/docs`.
5. Stop with `docker compose down`. Remove local data with `docker compose down -v`.

DOCX conversion requires LibreOffice; the backend container installs LibreOffice Writer. Local development outside Docker must install LibreOffice separately.

## Google Sign-In and Google Drive public-link import
Google Sign-In is available with `GOOGLE_CLIENT_ID` and `SESSION_SECRET`. Create a Google Web OAuth client, set the exact frontend origin as an authorized JavaScript origin, and set the matching client ID in the backend environment. The backend verifies the ID token and issues a signed, HttpOnly session cookie; when configured, job routes require sign-in and enforce per-account job ownership. Use a high-entropy secret and HTTPS in production.

Public Drive link import uses `GOOGLE_API_KEY` and the Drive API. Restrict the API key to the Drive API and appropriate application origins/IPs. Each source file must be shared as "Anyone with the link". The importer downloads only through Google Drive API endpoints after validating the submitted URL host and file ID, and enforces the configured file-size limit. Google Docs, Sheets, Slides, and Drawings are exported as PDF. This does not grant access to private Drive content and is not a substitute for Google Picker/OAuth.

The private Drive connection flow described in the project plan—authorization-code OAuth, Picker access, refresh-token storage, and access to private files—is not yet implemented. Keep identity sign-in separate from Drive file access.

Before enabling Google APIs, create a Google Cloud project, enable Drive API and Picker API, configure OAuth consent screen, configure authorized origins and redirect URIs, and publish the consent screen as required. Never put OAuth client secrets in frontend code.

## AWS prerequisites (not wired end-to-end)
- AWS account, region, budget alert, deployment role and least-privilege IAM policies.
- Private S3 buckets with block-public-access, encryption, lifecycle expiration.
- SQS queue and DLQ, DynamoDB tables with TTL.
- ECS Fargate API and worker task definitions, ALB, CloudWatch logs/alarms.
- Cognito user pool and Google identity provider.
- CloudFront, WAF, Route 53 hosted zone and ACM certificate.
- ECR repositories and GitHub OIDC role.

The `infra/` directory contains a CDK scaffold, not a complete deployable production stack.

## Required deployment inputs
- AWS account ID, region, and least-privilege deployment role.
- Google OAuth client ID and secret; Picker/browser API key with appropriate restrictions.
- Public domain and DNS control.
- Strong encryption key from a secret manager/KMS.
- Privacy policy, terms, support contact and data retention decision.
- Operational limits, budget alarms, incident-response owner.

## Post-deploy smoke test
- HTTPS and security headers; verify CORS only allows production origin.
- Upload valid PDF, PNG/JPG, DOCX; reject mismatched magic bytes, corrupt/encrypted PDF and oversize files.
- Merge and verify output opens and page order/count is correct.
- Verify one user's job cannot be read/downloaded/deleted by another user.
- Verify private S3 objects and short-lived download links.
- Verify expiry cleanup, worker retry/idempotency, DLQ alarm and backup/restore.
- Load-test concurrent uploads/conversions; inspect CPU/memory/timeouts and temp-file cleanup.
- Run dependency, container, SAST and penetration testing before public launch.

## Low-cost first launch option
A single Linux VM with Docker Compose behind Caddy or another maintained HTTPS reverse proxy can be used for a controlled beta after authentication, rate limiting, ownership checks, backup, monitoring, and malware scanning are added. Do not treat the current anonymous local MVP as safe for unrestricted public use.
