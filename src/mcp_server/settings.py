from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    authkit_domain: str = ""
    public_base_url: str = "http://localhost:8080"
    host: str = "0.0.0.0"
    port: int = 8080

    @property
    def auth_enabled(self) -> bool:
        return bool(self.authkit_domain)


settings = Settings()
