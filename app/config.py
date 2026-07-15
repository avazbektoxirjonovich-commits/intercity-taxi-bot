from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    PASSENGER_BOT_TOKEN: str = "123456:PLACEHOLDER_TOKEN"
    DRIVER_BOT_TOKEN: str = "123456:PLACEHOLDER_DRIVER_TOKEN"
    ADMIN_BOT_TOKEN: str = "123456:PLACEHOLDER_ADMIN_TOKEN"
    DRIVER_BOT_USERNAME: str = "PLACEHOLDER_driver_bot"
    YANDEX_MAPS_API_KEY: str = "PLACEHOLDER_YANDEX_KEY"
    ADMIN_IDS: str = ""
    # Telegram group where new-trip announcements are posted; 0 disables it. Get it by
    # adding the passenger bot to the group and sending "/groupid" there.
    GROUP_CHAT_ID: int = 0
    # Additional groups to post the same announcements to, comma-separated (e.g.
    # "-1001111111111,-1002222222222"). GROUP_CHAT_ID and GROUP_CHAT_IDS are merged —
    # use whichever is more convenient, or both.
    GROUP_CHAT_IDS: str = ""
    WEBAPP_BASE_URL: str = "http://localhost:8080"
    # Render injects this automatically for every web service; when present it takes
    # priority over WEBAPP_BASE_URL so the Mini App always points at the live deploy
    # without a manual env var update after each new Render domain assignment.
    RENDER_EXTERNAL_URL: str = ""
    GEO_HMAC_SECRET: str = "change-me-to-a-random-secret"
    DATABASE_PATH: str = "./taxi_bot.db"
    PORT: int = 8080

    # Optional. The group-listener feature (auto-detecting travel intent like
    # "Toshkentga ketaman" in any group chat the passenger bot is a member of, then
    # notifying drivers on a matching route) works without this via free keyword
    # matching. Set it to switch that detection to Claude for better accuracy on
    # unusual phrasing.
    ANTHROPIC_API_KEY: str = ""

    KOQON_LAT: float = 40.5283
    KOQON_LNG: float = 70.9425
    TOSHKENT_LAT: float = 41.2995
    TOSHKENT_LNG: float = 69.2401

    @property
    def admin_ids(self) -> set[int]:
        return {int(x) for x in self.ADMIN_IDS.split(",") if x.strip()}

    @property
    def group_chat_ids(self) -> list[int]:
        ids = {int(x) for x in self.GROUP_CHAT_IDS.split(",") if x.strip()}
        if self.GROUP_CHAT_ID:
            ids.add(self.GROUP_CHAT_ID)
        return list(ids)

    @property
    def database_url(self) -> str:
        path = Path(self.DATABASE_PATH).resolve()
        return f"sqlite+aiosqlite:///{path}"

    def model_post_init(self, __context: object) -> None:
        if self.RENDER_EXTERNAL_URL:
            self.WEBAPP_BASE_URL = self.RENDER_EXTERNAL_URL


settings = Settings()
