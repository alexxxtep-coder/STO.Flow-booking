from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    bot_token: str = ""
    webhook_secret: str = ""
    render_external_url: str = ""
    admin_api_key: str = "CHANGE_ME"
    telegram_admin_ids: str = ""
    default_shop_name: str = "Мой автосервис"
    timezone: str = "Europe/Berlin"
    database_url: str = "sqlite:///./sto_flow.db"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def admin_ids(self) -> set[int]:
        result = set()
        for value in self.telegram_admin_ids.split(","):
            value = value.strip()
            if value.isdigit():
                result.add(int(value))
        return result


settings = Settings()
