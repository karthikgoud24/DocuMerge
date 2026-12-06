import asyncio
import base64
import hashlib
import hmac
import json
import logging
import secrets
import shutil
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi import Path as ApiPath
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2 import id_token
from pydantic import BaseModel
from starlette.responses import Response

from documerge.domain.states import JobState, transition
from documerge.engine.drive import download_public_drive_file
from documerge.engine.processing import merge_pdf, safe_name, to_pdf, validate
from documerge.settings import settings

logger = logging.getLogger(__name__)
app = FastAPI(title="DocuMerge API", version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()],
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)

DATA = Path(settings.data_dir).resolve()
IN = DATA / "jobs"
IN.mkdir(parents=True, exist_ok=True)
JOBS: dict[str, dict] = {}
LOCK = asyncio.Lock()
MAX_FILE = settings.max_file_size_mb * 1024 * 1024
MAX_TOTAL = settings.max_total_size_mb * 1024 * 1024
SESSION_COOKIE = "documerge_session"
NONCE_COOKIE = "documerge_google_nonce"
SESSION_TTL = 60 * 60


def _secure_cookie() -> bool:
    return settings.app_env.lower() not in {"local", "development", "test"}


class GoogleLoginRequest(BaseModel):
    credential: str


def _auth_configured() -> bool:
    return bool(settings.google_client_id and len(settings.session_secret) >= 32)


def _require_production_auth() -> None:
    if settings.app_env.lower() == "production" and not _auth_configured():
        raise HTTPException(
            503,
            detail={
                "code": "AUTH_NOT_CONFIGURED",
                "message": "Configure Google sign-in before accepting production jobs",
            },
        )


def _encode_session(user: dict) -> str:
    payload = {
        "sub": user["sub"],
        "email": user.get("email", ""),
        "name": user.get("name", ""),
        "exp": int(time.time()) + SESSION_TTL,
    }
    encoded = (
        base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode())
        .rstrip(b"=")
        .decode()
    )
    signature = hmac.new(
        settings.session_secret.encode(), encoded.encode(), hashlib.sha256
    ).digest()
    return f"{encoded}.{base64.urlsafe_b64encode(signature).rstrip(b'=').decode()}"


def _decode_session(value: str | None) -> dict | None:
    if not value or not settings.session_secret:
        return None
    try:
        encoded, signature = value.split(".", 1)
        expected = hmac.new(
            settings.session_secret.encode(), encoded.encode(), hashlib.sha256
        ).digest()
        provided = base64.urlsafe_b64decode(signature + "=" * (-len(signature) % 4))
        if not hmac.compare_digest(expected, provided):
            return None
        payload = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
        session = json.loads(payload)
        if not session.get("sub") or int(session.get("exp", 0)) <= int(time.time()):
            return None
        return session
    except (ValueError, TypeError, json.JSONDecodeError):
        return None


def _current_user(request: Request) -> dict | None:
    return _decode_session(request.cookies.get(SESSION_COOKIE))


def _job_for_user(job_id: str, user: dict | None) -> dict | None:
    item = JOBS.get(job_id)
    if not item:
        return None
    if _auth_configured() and (not user or item.get("owner_sub") != user["sub"]):
        return None
    return item


def _public_job(item: dict) -> dict:
    return {key: value for key, value in item.items() if key != "owner_sub"}


@app.get("/health")
@app.get("/api/health")
def health():
    return {"status": "ok", "environment": settings.app_env}


@app.get("/api/auth/config")
def auth_config(response: Response):
    enabled = _auth_configured()
    nonce = secrets.token_urlsafe(32) if enabled else ""
    if enabled:
        response.set_cookie(
            NONCE_COOKIE,
            nonce,
            max_age=300,
            httponly=True,
            secure=_secure_cookie(),
            samesite="lax",
            path="/",
        )
    return {
        "google_login_enabled": enabled,
        "google_client_id": settings.google_client_id if enabled else "",
        "nonce": nonce,
    }


@app.get("/api/drive/config")
def drive_config():
    return {"link_import_enabled": bool(settings.google_api_key)}


@app.get("/api/auth/me")
def current_session(request: Request):
    user = _current_user(request)
    if not user:
        return {"authenticated": False}
    return {
        "authenticated": True,
        "user": {"email": user["email"], "name": user["name"]},
    }


@app.post("/api/auth/google")
def google_login(body: GoogleLoginRequest, request: Request, response: Response):
    if not _auth_configured():
        raise HTTPException(
            503,
            detail={"code": "AUTH_NOT_CONFIGURED", "message": "Google sign-in is not configured"},
        )
    try:
        claims = id_token.verify_oauth2_token(
            body.credential, GoogleRequest(), settings.google_client_id
        )
    except (ValueError, GoogleAuthError) as exc:
        raise HTTPException(
            401,
            detail={
                "code": "INVALID_GOOGLE_TOKEN",
                "message": "Google sign-in could not be verified",
            },
        ) from exc

    issuer = claims.get("iss")
    if issuer not in {"accounts.google.com", "https://accounts.google.com"}:
        raise HTTPException(
            401, detail={"code": "INVALID_GOOGLE_TOKEN", "message": "Invalid token issuer"}
        )
    expected_nonce = request.cookies.get(NONCE_COOKIE, "")
    if not expected_nonce or not hmac.compare_digest(str(claims.get("nonce", "")), expected_nonce):
        raise HTTPException(
            401,
            detail={
                "code": "INVALID_GOOGLE_NONCE",
                "message": "Google sign-in expired. Please try again",
            },
        )
    if not claims.get("sub") or claims.get("email_verified") is not True:
        raise HTTPException(
            401,
            detail={
                "code": "UNVERIFIED_GOOGLE_ACCOUNT",
                "message": "A verified Google account is required",
            },
        )
    user = {"sub": claims["sub"], "email": claims.get("email", ""), "name": claims.get("name", "")}
    response.set_cookie(
        SESSION_COOKIE,
        _encode_session(user),
        max_age=SESSION_TTL,
        httponly=True,
        secure=_secure_cookie(),
        samesite="lax",
        path="/",
    )
    response.delete_cookie(
        NONCE_COOKIE, path="/", httponly=True, secure=_secure_cookie(), samesite="lax"
    )
    return {"authenticated": True, "user": {"email": user["email"], "name": user["name"]}}


@app.post("/api/auth/logout")
def logout(response: Response):
    response.delete_cookie(
        SESSION_COOKIE,
        path="/",
        httponly=True,
        secure=_secure_cookie(),
        samesite="lax",
    )
    return {"logged_out": True}


@app.post("/api/jobs")
async def create_job(
    request: Request,
    files: Annotated[list[UploadFile] | None, File()] = None,
    drive_links: Annotated[list[str] | None, Form()] = None,
    output_name: Annotated[str, Form()] = "DocuMerge_Combined.pdf",
):
    _require_production_auth()
    user = _current_user(request)
    if not _auth_configured() and (settings.google_client_id or settings.session_secret):
        raise HTTPException(
            503,
            detail={
                "code": "AUTH_MISCONFIGURED",
                "message": "Set both Google client ID and session secret",
            },
        )
    if _auth_configured() and not user:
        raise HTTPException(
            401, detail={"code": "AUTH_REQUIRED", "message": "Sign in to create a job"}
        )

    uploads = files or []
    links = [link.strip() for link in (drive_links or []) if link.strip()]
    source_count = len(uploads) + len(links)
    if source_count == 0 or source_count > settings.max_files_per_job:
        raise HTTPException(
            400,
            detail={
                "code": "FILE_COUNT_LIMIT",
                "message": "Provide at least one file or Drive link, within the configured maximum",
            },
        )

    job_id = uuid.uuid4().hex
    folder = IN / job_id
    folder.mkdir(mode=0o700)
    entries, errors, total = [], [], 0
    state = JobState.CREATED
    try:
        state = transition(state, JobState.VALIDATING)
        sources = []
        for idx, upload in enumerate(uploads):
            name = safe_name(upload.filename or f"file-{idx}")
            data = await upload.read(MAX_FILE + 1)
            sources.append((name, data))
        for index, link in enumerate(links):
            try:
                name, data = download_public_drive_file(link, settings.google_api_key, MAX_FILE)
                sources.append((safe_name(name), data))
            except ValueError as exc:
                errors.append({"file": f"Google Drive link {index + 1}", "message": str(exc)})
            except RuntimeError as exc:
                raise HTTPException(
                    503, detail={"code": "DRIVE_UNAVAILABLE", "message": str(exc)}
                ) from exc

        for name, data in sources:
            total += len(data)
            try:
                if total > MAX_TOTAL:
                    raise ValueError("Job exceeds total upload size limit")
                extension = validate(data, name, MAX_FILE)
                entries.append((name, data, extension))
            except ValueError as exc:
                errors.append({"file": name, "message": str(exc)})
        if errors or not entries:
            raise HTTPException(
                422,
                detail={
                    "code": "FILE_VALIDATION_FAILED",
                    "message": "Some files could not be accepted",
                    "files": errors,
                },
            )

        state = transition(state, JobState.CONVERTING)
        converted = [to_pdf(data, extension, folder) for _, data, extension in entries]
        state = transition(state, JobState.MERGING)
        output = folder / "result.pdf"
        pages = merge_pdf(converted, output, settings.max_pages_per_job)
        state = transition(state, JobState.COMPLETED)
        record = {
            "job_id": job_id,
            "created_at": datetime.now(UTC).isoformat(),
            "status": state.value,
            "files": [name for name, _, _ in entries],
            "page_count": pages,
            "size": output.stat().st_size,
            "output_name": safe_name(output_name),
        }
        if user:
            record["owner_sub"] = user["sub"]
        async with LOCK:
            JOBS[job_id] = record
        return _public_job(record)
    except HTTPException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    except ValueError as exc:
        shutil.rmtree(folder, ignore_errors=True)
        raise HTTPException(
            422,
            detail={
                "code": "PROCESSING_FAILED",
                "message": "The provided documents could not be processed",
            },
        ) from exc
    except Exception as exc:
        shutil.rmtree(folder, ignore_errors=True)
        logger.exception("Unexpected document processing failure for job %s", job_id)
        raise HTTPException(
            500,
            detail={
                "code": "PROCESSING_FAILED",
                "message": "Document processing failed unexpectedly",
            },
        ) from exc


@app.get("/api/jobs")
async def list_jobs(request: Request):
    _require_production_auth()
    user = _current_user(request)
    if _auth_configured() and not user:
        raise HTTPException(
            401, detail={"code": "AUTH_REQUIRED", "message": "Sign in to view jobs"}
        )
    async with LOCK:
        records = list(JOBS.values())
    return [
        _public_job(item)
        for item in records
        if not _auth_configured() or (user and item.get("owner_sub") == user["sub"])
    ]


@app.get("/api/jobs/{job_id}")
async def get_job(
    request: Request,
    job_id: str = ApiPath(
        ...,
        min_length=32,
        max_length=32,
        pattern="^[a-f0-9]{32}$",
        description="Unique ID returned when the job was created",
    ),
):
    _require_production_auth()
    user = _current_user(request)
    if _auth_configured() and not user:
        raise HTTPException(
            401, detail={"code": "AUTH_REQUIRED", "message": "Sign in to view jobs"}
        )
    async with LOCK:
        item = _job_for_user(job_id, user)
    if not item:
        raise HTTPException(404, detail={"code": "NOT_FOUND", "message": "Job not found"})
    return _public_job(item)


@app.get("/api/jobs/{job_id}/download")
async def download(
    request: Request,
    job_id: str = ApiPath(
        ...,
        min_length=32,
        max_length=32,
        pattern="^[a-f0-9]{32}$",
        description="Unique ID returned when the job was created",
    ),
):
    _require_production_auth()
    user = _current_user(request)
    if _auth_configured() and not user:
        raise HTTPException(
            401, detail={"code": "AUTH_REQUIRED", "message": "Sign in to download jobs"}
        )
    async with LOCK:
        item = _job_for_user(job_id, user)
    path = IN / job_id / "result.pdf"
    if not item or not path.is_file():
        raise HTTPException(404, detail={"code": "NOT_FOUND", "message": "Output not found"})
    return FileResponse(path, media_type="application/pdf", filename=item["output_name"])


@app.delete("/api/jobs/{job_id}")
async def delete_job(
    request: Request,
    job_id: str = ApiPath(
        ...,
        min_length=32,
        max_length=32,
        pattern="^[a-f0-9]{32}$",
        description="Unique ID returned when the job was created",
    ),
):
    _require_production_auth()
    user = _current_user(request)
    if _auth_configured() and not user:
        raise HTTPException(
            401, detail={"code": "AUTH_REQUIRED", "message": "Sign in to delete jobs"}
        )
    async with LOCK:
        item = _job_for_user(job_id, user)
        if not item:
            raise HTTPException(404, detail={"code": "NOT_FOUND", "message": "Job not found"})
        JOBS.pop(job_id)
    shutil.rmtree(IN / job_id, ignore_errors=True)
    return {"deleted": True}


if settings.frontend_dist_dir:
    frontend_dist = Path(settings.frontend_dist_dir).resolve()
    if not frontend_dist.is_dir():
        raise RuntimeError(f"Frontend build directory does not exist: {frontend_dist}")
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")
