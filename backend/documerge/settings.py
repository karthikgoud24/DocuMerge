from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "local"
    data_dir: str = "./data"
    frontend_dist_dir: str = ""
    max_files_per_job: int = 20
    max_file_size_mb: int = 25
    max_total_size_mb: int = 100
    max_pages_per_job: int = 500
    retention_minutes: int = 60
    cors_origins: str = "http://localhost:5173,http://localhost:8080"
    google_api_key: str = ""
    google_client_id: str = ""
    session_secret: str = ""
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
