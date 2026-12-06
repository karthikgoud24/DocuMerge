# Architecture

```mermaid
flowchart LR
  Browser[React + Vite] -->|multipart upload / REST| API[FastAPI]
  API --> Engine[Document engine]
  Engine --> Validate[Magic-byte + integrity validation]
  Validate --> Convert[Pillow / LibreOffice]
  Convert --> Merge[pypdf merge + output verification]
  Merge --> Local[(Local private filesystem)]
  Browser -->|poll/list/download| API
  Browser -->|Google ID token| API
  API -->|verify token / signed HttpOnly session| Google[Google Identity Services]
  API -->|public share link + API key| Drive[Google Drive API]
```

The document engine (`documerge.engine`) is independent of FastAPI and AWS SDKs. The current local adapter writes to a private local data directory. The current API processes a request synchronously; the job status record is created on completion. Google Sign-In validates an ID token server-side and creates a short-lived signed HttpOnly cookie; it is enabled when `GOOGLE_CLIENT_ID` and `SESSION_SECRET` are configured. Public Drive links can be imported with a restricted `GOOGLE_API_KEY`; private Drive OAuth/Picker is not implemented. The production queue, durable repository, S3 storage, and production auth-provider adapters still need implementation before public multi-instance use.
