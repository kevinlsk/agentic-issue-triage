from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://triage:triage@localhost:5432/triage"
    aws_region: str = "us-east-1"
    bedrock_embedding_model: str = "amazon.titan-embed-text-v2:0"
    github_token: str | None = None
    github_owner: str = "pydantic"
    github_repo: str = "pydantic"
    embedding_dimensions: int = 1024
