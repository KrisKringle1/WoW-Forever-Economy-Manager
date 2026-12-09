from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        env_ignore_empty=True,  # Blank values in .env (e.g. DISCORD_GUILD_ID=) use defaults
    )

    # WoW: Forever target market (default: US PvP Alliance -> House 110)
    region: str = "us"
    realm_set: str = "A"
    faction: str = "alliance"
    house_id: int = 110

    # Umbral Market API
    umbral_base_url: str = "https://umbralmarket.com/api/forever/v1"
    user_agent: str = "ForeverFishAndFlip/0.1 (https://github.com/example/forever-fish-and-flip)"

    # Database (SQLite by default for lean MVP; swap to postgresql+psycopg://... in production)
    database_url: str = "sqlite:///./forever_fish_flip.db"

    # Discord Sniper Webhook (optional; logs dry-run alerts when empty)
    discord_webhook_url: str = ""

    # Discord Bot (python -m app.bot). Leave the webhook empty when the bot posts alerts
    # to the same channel, otherwise alerts are delivered twice.
    discord_bot_token: str = ""
    discord_guild_id: int | None = None  # Sync slash commands instantly to one server
    discord_alert_channel_id: int | None = None  # Channel for sniper alert relay
    discord_alert_role_id: int | None = None  # Role to @mention on alerts
    bot_alert_poll_seconds: int = 60

    # Sniper thresholds
    default_z_threshold: float = 1.5
    default_discount_pct_threshold: float = 20.0
    alert_cooldown_hours: int = 6

    # Scheduler
    poll_interval_minutes: int = 60
    ah_cut_rate: float = 0.05


settings = Settings()
