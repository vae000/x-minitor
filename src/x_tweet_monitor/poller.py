import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import tweepy
from loguru import logger
from tweepy.tweet import Tweet

from x_tweet_monitor.config import Settings
from x_tweet_monitor.dingtalk import DingTalkNotifier


@dataclass
class UserPollResult:
    username: str
    ok: bool
    api_count: int = 0
    new_count: int = 0
    baseline: bool = False
    cursor: str | None = None
    error: str | None = None


class TweetPoller:
    """通过 User Timeline API 轮询指定账号的新推文。"""

    def __init__(
        self,
        client: tweepy.Client,
        settings: Settings,
        notifier: DingTalkNotifier,
    ) -> None:
        self.client = client
        self.settings = settings
        self.notifier = notifier
        self.state_path = settings.state_file
        self._user_ids: dict[str, str] = {}
        self._state: dict[str, str] = self._load_state()

    def _load_state(self) -> dict[str, str]:
        if not self.state_path.exists():
            return {}
        try:
            return json.loads(self.state_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("读取状态文件失败，将重新建立基线: {}", exc)
            return {}

    def _save_state(self) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(
            json.dumps(self._state, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def resolve_users(self) -> None:
        response = self.client.get_users(
            usernames=self.settings.users,
            user_fields=["username"],
        )
        users = response.data or []
        found = {user.username.lower(): str(user.id) for user in users}

        missing = [
            name
            for name in self.settings.users
            if name.lower() not in found
        ]
        if missing:
            raise RuntimeError(f"未找到 X 账号: {', '.join(missing)}")

        self._user_ids = {
            name: found[name.lower()] for name in self.settings.users
        }

    def _log_cursor_state(self) -> None:
        if not self._state:
            logger.info("首次运行，首轮将为各账号建立基线游标")
            return

        parts = []
        for username in self.settings.users:
            cursor = self._state.get(username)
            if cursor:
                parts.append(f"@{username}:…{cursor[-6:]}")
            else:
                parts.append(f"@{username}:待建立")
        logger.info("当前游标 | {}", " ".join(parts))

    def poll_once(self) -> None:
        results = [self._poll_user(username) for username in self.settings.users]
        self._save_state()

        ok_count = sum(1 for result in results if result.ok)
        new_count = sum(result.new_count for result in results)
        details = " ".join(self._format_user_result(result) for result in results)

        for result in results:
            if not result.ok:
                logger.warning("@{} 拉取失败: {}", result.username, result.error)

        logger.info(
            "轮询完成 | {}/{} 正常 | 新推文 {} 条 | {}",
            ok_count,
            len(results),
            new_count,
            details,
        )

    @staticmethod
    def _format_user_result(result: UserPollResult) -> str:
        if not result.ok:
            return f"@{result.username}:FAIL"
        if result.baseline:
            return f"@{result.username}:基线({result.api_count}条)"
        return f"@{result.username}:OK({result.api_count})"

    def _fetch_tweets(
        self, user_id: str, since_id: str | None
    ) -> tuple[list[Tweet], int, str | None]:
        """分页拉取 since_id 之后的全部推文，返回 (推文列表, API 计数, 错误信息)。"""
        all_tweets: list[Tweet] = []
        api_count = 0
        pagination_token: str | None = None

        while True:
            params: dict = {
                "max_results": 100,
                "tweet_fields": ["created_at", "text"],
            }
            if since_id:
                params["since_id"] = since_id
            if self.settings.exclude_retweets:
                params["exclude"] = ["retweets"]
            if pagination_token:
                params["pagination_token"] = pagination_token

            try:
                response = self.client.get_users_tweets(user_id, **params)
            except Exception as exc:
                return [], api_count, str(exc)

            tweets: list[Tweet] = response.data or []
            meta = response.meta or {}
            api_count += int(meta.get("result_count", len(tweets)))
            all_tweets.extend(tweets)

            pagination_token = meta.get("next_token")
            if not pagination_token:
                break

        return all_tweets, api_count, None

    def _poll_user(self, username: str) -> UserPollResult:
        user_id = self._user_ids[username]
        since_id = self._state.get(username)

        tweets, api_count, error = self._fetch_tweets(user_id, since_id)
        if error is not None:
            return UserPollResult(
                username=username,
                ok=False,
                cursor=since_id,
                error=error,
            )

        if not tweets:
            return UserPollResult(
                username=username,
                ok=True,
                api_count=api_count,
                cursor=since_id,
            )

        newest_id = max(str(t.id) for t in tweets)

        if since_id is None:
            self._state[username] = newest_id
            return UserPollResult(
                username=username,
                ok=True,
                api_count=api_count,
                baseline=True,
                cursor=newest_id,
            )

        new_tweets = sorted(tweets, key=lambda t: int(t.id))
        last_notified_id = since_id
        notified_count = 0
        for tweet in new_tweets:
            try:
                self.notifier.send_tweet(username, tweet)
            except Exception:
                logger.exception("推送钉钉失败 (tweet_id={})", tweet.id)
                break
            last_notified_id = str(tweet.id)
            notified_count += 1

        if last_notified_id != since_id:
            self._state[username] = last_notified_id

        return UserPollResult(
            username=username,
            ok=True,
            api_count=api_count,
            new_count=notified_count,
            cursor=last_notified_id,
        )

    def run(self, should_run: Callable[[], bool]) -> None:
        self.resolve_users()
        self._log_cursor_state()
        interval = self.settings.poll_interval_seconds

        while should_run():
            try:
                self.poll_once()
            except Exception:
                logger.exception("轮询周期执行失败")

            for _ in range(interval):
                if not should_run():
                    break
                time.sleep(1)

        logger.info("轮询已停止")
