# DocuMerge Project Audit

## Executive summary

The repository is a working local MVP for a document-processing product, but it is not yet a production-ready public SaaS. The app supports Google Sign-In with signed sessions and imports publicly shared Google Drive links. Private Drive OAuth/Picker, email/password accounts, durable job storage, and production deployment controls remain unimplemented or scaffolded only.

## 1) What is fully implemented

### Frontend
- React + TypeScript + Vite app exists and loads successfully.
- Upload UI supports multiple files and removal before job creation.
- Drag-and-drop file selection is implemented in the landing page.
- A simple result panel shows job metadata, including page count and downloadable PDF.
- Error messaging surfaces invalid upload or processing results.
- Google Sign-In UI and session-aware account controls are available when configured.
- Users can submit public Google Drive sharing links alongside local uploads.

### Backend API
- `GET /health` and `GET /api/health` health endpoints are present.
- `POST /api/jobs` accepts multipart uploads, validates count and size limits, checks file signatures and file validity, converts each file to PDF, merges the result, validates page count, and returns a job record.
- `GET /api/jobs` lists jobs in memory.
- `GET /api/jobs/{job_id}` retrieves job metadata.
- `GET /api/jobs/{job_id}/download` serves the produced merged PDF.
- `DELETE /api/jobs/{job_id}` removes the job and its local output.
- Google ID tokens are verified server-side; authenticated jobs are scoped to the Google subject.
- Public Drive files are fetched through the Drive API and validated by the document engine.

### Document processing engine
- `documerge.engine.processing.validate` enforces supported file types, file size limits, and magic-byte detection.
- `to_pdf` handles PDF passthrough, image conversion to PDF with Pillow, and DOCX conversion through LibreOffice.
- `merge_pdf` combines PDFs, checks page-count limits, and writes the final output.
- `safe_name` sanitizes filenames to avoid unsafe or malformed output names.

### Tests and validation
- Automated tests cover:
  - the happy-path job lifecycle,
  - PDF validation and merge behavior,
  - image conversion,
  - signature mismatch rejection,
  - Google Drive ID extraction,
  - the state machine transitions.
- The current backend suite passes locally.

## 2) What is partially implemented

### Job lifecycle and storage
- Job records are kept in memory only via `JOBS` in `documerge.api.main`.
- This is suitable for local development but not for multi-instance or production deployment.
- There is no persistence layer, retry queue, durable worker, or job expiry/cleanup beyond the in-memory map.

### Google Drive support
- Public shared Drive files can be downloaded using a server-side API key; Workspace docs export to PDF.
- Private Drive OAuth authorization-code flow, token management, Picker, file listing, and private-file imports are not implemented.

### Configuration and deployment
- Environment variables exist for basic runtime limits and CORS, but there is no production environment structure for secrets, database configuration, auth, or Google OAuth.
- The infrastructure folder is intentionally a scaffold, not a deployable platform.

## 3) What is placeholder or mock

### Authentication and user accounts
- Google Sign-In and signed HttpOnly sessions are implemented when `GOOGLE_CLIENT_ID` and a strong `SESSION_SECRET` are set.
- Email/password registration, verification, reset, and account persistence are not implemented.
- Job ownership is enforced in process memory; jobs are not durable and user sessions cannot be revoked centrally.

### Google Drive integration
- Only publicly shared links are supported. Users cannot connect accounts or access private Drive files.

### Production infrastructure
- AWS infrastructure is documented as a scaffold only; it does not run or integrate with the app.
- S3, SQS, DynamoDB, ECS/EKS, Cognito, CloudFront, WAF, ALB, and operational telemetry are not connected end-to-end.

## 4) What is missing for production

### Core security / identity features
- Email/password registration, email verification, password reset, and durable user accounts.
- Centrally revocable sessions and dedicated CSRF defenses for production.
- Durable per-user job and Drive-connection ownership.
- Private Drive connection authorization and token protection.

### Drive and OAuth requirements
- Google Cloud project setup with environment-managed client credentials.
- Authorization-code flow with secure `state`, PKCE where required, callback handling, token storage, refresh handling, token revocation, and disconnect support.
- Selection via Google Picker and least-privilege `drive.file` scope.
- Backend verification of user authorization to access a Drive connection and selected files.

### Production architecture
- Durable database for users, jobs, Drive tokens, and audit data.
- Background worker queue and retry policy.
- Object storage for private documents and generated PDFs.
- Malware scanning and file classification checks.
- Rate limiting, audit logging, alerting, and proper secret management.
- HTTPS, security headers, and restricted CORS origins.

## 5) What is broken / risky in the current code

### Security and operational risk
- All job records live in process memory and vanish on restart.
- User-scoped job authorization is active only when Google Sign-In is configured; local mode remains anonymous.
- File processing is synchronous and local-only, which is not suitable for public traffic or large-scale workloads.
- The app stores no sensitive configuration or tokens in a hardened secret manager.
- Secrets are not separated from public web configuration, and there is no secure secret rotation process.

### Technical limitations
- The backend depends on a local directory for jobs and output; it is not multi-instance safe.
- The API lacks rate limiting and abuse prevention.
- There is no operational auditing or incident-response path.
- The current app is best described as a local-first MVP, not a hardened multi-user SaaS.

## 6) Production changes required

The project should evolve through these categories before launch:

1. Identity layer: complete optional email/password auth, durable/revocable sessions, and production CSRF protections; Google Sign-In is implemented.
2. Authorization and ownership: user-specific job records, Drive connection ownership, and per-user API enforcement.
3. Drive integration: private Drive OAuth callback, token encryption, Picker, and account-bound private imports; public-link imports are implemented.
4. Durable backend: database-backed persistence, queue workers, private storage, and scheduled cleanup.
5. Hardening: CSRF protection, rate limiting, secret management, malware scanning, and observability.
6. Deployment: production Docker/Compose or cloud deployment with HTTPS, WAF, autoscaling, backups, and monitoring.

## 7) Current health assessment

Status: working local starter with optional Google Sign-In and public Drive-link import / not public-ready.

The code is functional enough for local prototyping and internal demos. It is not yet production-ready for public use because it lacks durable data management, private Drive authorization, service separation, and operational guardrails.
