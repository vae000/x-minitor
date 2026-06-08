import base64
import hashlib
import hmac
import time
import urllib.parse

import httpx
from loguru import logger
from tweepy.tweet import Tweet


class DingTalkNotifier:
    def __init__(
        self,
        webhook: str,
        secret: str | None = None,
        keyword: str | None = None,
        proxy: str | None = None,
    ) -> None:
        self.webhook = webhook
        self.secret = secret
        self.keyword = keyword.strip() if keyword else None
        self.proxy = proxy

    def _ensure_keyword(self, text: str) -> str:
        if not self.keyword or self.keyword in text:
            return text
        return f"{self.keyword}\n\n{text}"

    def _signed_url(self) -> str:
        if not self.secret:
            return self.webhook
        timestamp = str(round(time.time() * 1000))
        string_to_sign = f"{timestamp}\n{self.secret}"
        sign = base64.b64encode(
            hmac.new(
                self.secret.encode("utf-8"),
                string_to_sign.encode("utf-8"),
                digestmod=hashlib.sha256,
            ).digest()
        ).decode("utf-8")
        sep = "&" if "?" in self.webhook else "?"
        return (
            f"{self.webhook}{sep}timestamp={timestamp}"
            f"&sign={urllib.parse.quote_plus(sign)}"
        )

    def send_tweet(self, username: str, tweet: Tweet) -> None:
        tweet_id = tweet.id
        text = tweet.text or ""
        created_at = tweet.created_at or ""
        url = f"https://x.com/{username}/status/{tweet_id}"

        markdown = (
            f"### @{username} 发布了新推文\n\n"
            f"{text}\n\n"
            f"> 时间: {created_at}\n\n"
            f"[查看推文]({url})"
        )
        markdown = self._ensure_keyword(markdown)
        title = f"@{username} 新推文"
        if self.keyword:
            title = f"{self.keyword} {title}"
        payload = {
            "msgtype": "markdown",
            "markdown": {"title": title, "text": markdown},
        }

        response = httpx.post(
            self._signed_url(),
            json=payload,
            timeout=15.0,
            proxy=self.proxy,
        )
        response.raise_for_status()
        body = response.json()
        if body.get("errcode", 0) != 0:
            raise RuntimeError(f"钉钉发送失败: {body}")
        logger.info("已推送 @{} 推文 {}", username, tweet_id)
