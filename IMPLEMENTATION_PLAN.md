# DocuMerge Implementation Plan

## Current delivery status

Google Sign-In with signed, HttpOnly sessions and ownership checks for active jobs is implemented when configured. Public Google Drive share links can be imported with the backend Drive API key. The remaining phases below describe the work still required for durable accounts/jobs, private Drive OAuth and Picker, and production readiness.

## Phase 0: Stabilize and document the current MVP

### Goals
- Confirm the local backend and frontend build/run flow.
- Capture the current API contract and the current document-processing boundary.
- Establish a clean baseline before adding identity and integration features.

### Deliverables
- Verified Docker Compose startup flow.
- Confirmed API contract for job upload, listing, status, download, and deletion.
- Documentation of the current local-only architecture and its production gaps.

### Completion criteria
- `docker compose up --build` works reliably.
- App loads locally and basic PDF/image/DOCX processing works.
- `PROJECT_AUDIT.md` is complete and accepted by the engineering team.

## Phase 1: Authentication and session hardening

### Goals
- Introduce user identity and secure session management.
- Authenticate through Google OIDC and optionally email/password.
- Protect private APIs and dashboards.

### Scope
- User model and database representation.
- Google OAuth authorization-code flow with server-side verification.
- ID token validation with issuer, audience, signature, and expiration checks.
- Secure HttpOnly cookie sessions with proper `Secure` and `SameSite` settings.
- CSRF protection for state-changing requests.
- Session expiration, revocation, logout, and protected route gating.
- Optional email/password features: registration, login, password hashing, password reset, email verification.

### Deliverables
- Login, registration, forgot-password, dashboard, and logout UI.
- Backend auth routes and session middleware.
- Database-backed user storage.
- Rate limiting on auth endpoints.

### Completion criteria
- Existing users can authenticate securely.
- Only authenticated users can access private APIs.
- Auth state is not stored in client localStorage.

## Phase 2: Ownership and durable job management

### Goals
- Replace in-memory jobs with database-backed records.
- Tie jobs to authenticated users.
- Add job tracking, status transitions, and scheduled cleanup.

### Scope
- Persistent `jobs` table or equivalent durable repository.
- User-to-job relationship and authorization checks.
- Status transitions and background worker support.
- Output storage in a private, access-controlled location.
- Expiry and retention logic.
- Audit logs for high-value operations.

### Deliverables
- User-specific job history and dashboard widgets.
- Download and deletion APIs enforced by ownership checks.
- Operational retention and cleanup schedule.

### Completion criteria
- A user can only access their own processing jobs.
- Jobs persist across service restarts and can be resumed or audited.

## Phase 3: Google Drive OAuth and import flow

### Goals
- Implement the real Google Drive connection flow and private file import path.

### Scope
- Google Cloud setup with environment variables for client ID, secret, and redirect URI.
- OAuth code exchange and secure state validation.
- PKCE implementation where needed.
- Token handling with refresh token support and encrypted storage.
- Drive connection record mapped to the authenticated user.
- Google Picker integration in the frontend.
- Backend list/import endpoints for authorized Drive files.
- Least-privilege scopes, preferably `drive.file`.
- Export handling for Google Workspace docs when necessary.

### Deliverables
- `Connect Google Drive` flow from the UI.
- Secure callback and connection status checks.
- Multi-file import from selected Drive documents.
- Merge flow that combines local uploads and imported Drive files.

### Completion criteria
- Users can authorize Drive access only for themselves.
- Files are verified on the backend before processing.
- No refresh tokens or secrets are exposed to the browser.

## Phase 4: Production hardening

### Goals
- Prepare the app for real-world exposure and secure operation.

### Scope
- Rate limiting and abuse prevention.
- CSRF protection for cookie-based sessions.
- Secret management and encryption at rest for tokens.
- Malware scanning and input sanitization.
- Deploy behind HTTPS with reverse proxy and hardened security headers.
- Add observability, alerting, and error tracking.
- Create backup and restore procedures.

### Deliverables
- Hardened deployment configuration.
- Operational runbook and monitoring plan.
- Security review checklist for public launch.

### Completion criteria
- The deployment is resilient, monitored, and ready for a controlled beta release.

## Phase 5: Production infrastructure and scale-out

### Goals
- Move from local MVP to a resilient public platform.

### Scope
- Durable storage and queue-based processing.
- Private object storage for uploaded and generated documents.
- Background workers and retries.
- Containerized production deployment with autoscaling.
- AWS or equivalent cloud deployment using least-privilege IAM.
- Cache, CDN, WAF, and DNS configuration.

### Deliverables
- A production deployment design and deployment automation.
- Operational budgets, logs, and health checks.
- Blue/green or rolling deployment strategy.

### Completion criteria
- The service can handle realistic traffic patterns and still meet security and reliability expectations.

## Recommended delivery order

1. Authentication and session hardening
2. Ownership and durable job management
3. Google Drive OAuth and import flow
4. Production hardening
5. Cloud deployment and scale-out

This sequence reduces the most important business and security risks first and avoids exposing an unauthenticated or multi-user-unsafe system to the public internet.
