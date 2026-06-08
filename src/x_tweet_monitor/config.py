from pathlib import Path

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    x_bearer_token: str = Field(..., description="X API Bearer Token")
    dingtalk_webhook: str = Field(..., description="钉钉机器人 Webhook URL")
    dingtalk_secret: str | None = Field(
        default=None, description="钉钉加签密钥（可选）"
    )
    dingtalk_keyword: str | None = Field(
        default=None,
        description="钉钉关键词（机器人开启关键词安全时必填，消息须包含此词）",
    )
    monitor_users: str = Field(
        ..., description="要监听的 X 账号，逗号分隔"
    )
    exclude_retweets: bool = Field(
        default=False, description="是否排除转推"
    )
    poll_interval_seconds: int = Field(
        default=60, ge=1, description="轮询间隔（秒）"
    )
    proxy: str | None = Field(
        default=None, description="访问 X API 的 HTTP/HTTPS 代理"
    )
    dingtalk_proxy: str | None = Field(
        default=None, description="钉钉 Webhook 代理（默认直连）"
    )
    state_file: Path = Field(
        default=Path("run/state.json"), description="推文游标状态文件"
    )
    log_dir: Path = Field(
        default=Path("logs"), description="日志目录"
    )

    @field_validator("monitor_users")
    @classmethod
    def validate_users(cls, value: str) -> str:
        users = [u.strip().lstrip("@") for u in value.split(",") if u.strip()]
        if not users:
            raise ValueError("MONITOR_USERS 不能为空")
        return ",".join(users)

    @field_validator("proxy", "dingtalk_proxy")
    @classmethod
    def normalize_proxy(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @model_validator(mode="after")
    def resolve_paths(self) -> "Settings":
        if not self.state_file.is_absolute():
            self.state_file = PROJECT_ROOT / self.state_file
        if not self.log_dir.is_absolute():
            self.log_dir = PROJECT_ROOT / self.log_dir
        return self

    @property
    def users(self) -> list[str]:
        return [u.strip() for u in self.monitor_users.split(",") if u.strip()]

    @property
    def x_proxies(self) -> dict[str, str] | None:
        if not self.proxy:
            return None
        return {"http": self.proxy, "https": self.proxy}
