from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from x_tweet_monitor.config import Settings
from x_tweet_monitor.poller import TweetPoller


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        x_bearer_token="token",
        dingtalk_webhook="https://example.com/webhook",
        monitor_users="alice",
        state_file=tmp_path / "state.json",
        log_dir=tmp_path / "logs",
    )


def _tweet(tweet_id: int, text: str = "hi") -> SimpleNamespace:
    return SimpleNamespace(id=tweet_id, text=text, created_at="2026-01-01")


def _response(tweets: list, *, next_token: str | None = None) -> MagicMock:
    response = MagicMock()
    response.data = tweets
    response.meta = {
        "result_count": len(tweets),
        **({"next_token": next_token} if next_token else {}),
    }
    return response


@pytest.fixture
def poller(tmp_path: Path) -> TweetPoller:
    settings = _settings(tmp_path)
    client = MagicMock()
    notifier = MagicMock()
    poller = TweetPoller(client=client, settings=settings, notifier=notifier)
    poller._user_ids = {"alice": "100"}
    return poller


def test_cursor_not_advanced_when_notification_fails(poller: TweetPoller) -> None:
    poller._state["alice"] = "10"
    poller.client.get_users_tweets.return_value = _response(
        [_tweet(11), _tweet(12), _tweet(13)]
    )
    poller.notifier.send_tweet.side_effect = [None, RuntimeError("dingtalk down")]

    result = poller._poll_user("alice")

    assert result.ok is True
    assert result.new_count == 1
    assert poller._state["alice"] == "11"
    assert poller.notifier.send_tweet.call_count == 2


def test_cursor_advanced_only_after_all_notifications_succeed(
    poller: TweetPoller,
) -> None:
    poller._state["alice"] = "10"
    poller.client.get_users_tweets.return_value = _response(
        [_tweet(13), _tweet(11), _tweet(12)]
    )

    result = poller._poll_user("alice")

    assert result.ok is True
    assert result.new_count == 3
    assert poller._state["alice"] == "13"
    assert [call.args[1].id for call in poller.notifier.send_tweet.call_args_list] == [
        11,
        12,
        13,
    ]


def test_paginates_until_no_next_token(poller: TweetPoller) -> None:
    poller._state["alice"] = "10"
    poller.client.get_users_tweets.side_effect = [
        _response([_tweet(11)], next_token="page2"),
        _response([_tweet(12)]),
    ]

    result = poller._poll_user("alice")

    assert result.ok is True
    assert result.new_count == 2
    assert poller._state["alice"] == "12"
    assert poller.client.get_users_tweets.call_count == 2
    second_call = poller.client.get_users_tweets.call_args_list[1]
    assert second_call.kwargs["pagination_token"] == "page2"


def test_fetch_failure_does_not_change_cursor(poller: TweetPoller) -> None:
    poller._state["alice"] = "10"
    poller.client.get_users_tweets.side_effect = RuntimeError("api down")

    result = poller._poll_user("alice")

    assert result.ok is False
    assert poller._state["alice"] == "10"
    poller.notifier.send_tweet.assert_not_called()
