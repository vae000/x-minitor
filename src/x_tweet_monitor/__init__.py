import signal
import sys

import tweepy
from loguru import logger

from x_tweet_monitor.config import Settings
from x_tweet_monitor.dingtalk import DingTalkNotifier
from x_tweet_monitor.logging_setup import setup_logging
from x_tweet_monitor.poller import TweetPoller


def _create_x_client(settings: Settings) -> tweepy.Client:
    client = tweepy.Client(
        bearer_token=settings.x_bearer_token,
        wait_on_rate_limit=True,
    )
    if settings.x_proxies:
        client.session.proxies.update(settings.x_proxies)
        client.session.trust_env = False
    return client


def main() -> None:
    try:
        settings = Settings()
    except Exception as exc:
        print(f"配置加载失败: {exc}", file=sys.stderr)
        sys.exit(1)

    setup_logging(settings.log_dir)

    notifier = DingTalkNotifier(
        webhook=settings.dingtalk_webhook,
        secret=settings.dingtalk_secret,
        keyword=settings.dingtalk_keyword,
        proxy=settings.dingtalk_proxy,
    )
    client = _create_x_client(settings)
    poller = TweetPoller(client=client, settings=settings, notifier=notifier)

    running = True

    def shutdown(_signum, _frame) -> None:
        nonlocal running
        logger.info("收到退出信号，停止轮询")
        running = False

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    logger.info(
        "启动完成 | 账号: {} | 间隔: {}s{}",
        ", ".join(f"@{u}" for u in settings.users),
        settings.poll_interval_seconds,
        f" | 代理: {settings.proxy}" if settings.proxy else "",
    )
    poller.run(should_run=lambda: running)


if __name__ == "__main__":
    main()
