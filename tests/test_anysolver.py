from __future__ import annotations

from typing import Any

import pytest

from mail22do import AnySolver, APIError


class Response:
    def __init__(self, payload: dict[str, Any], status_code: int = 200) -> None:
        self.payload = payload
        self.status_code = status_code
        self.text = str(payload)

    def json(self) -> dict[str, Any]:
        return self.payload


class SolverSession:
    def __init__(self, responses: list[Response]) -> None:
        self.responses = responses
        self.posts: list[dict[str, Any]] = []

    def post(self, url: str, **kwargs: Any) -> Response:
        self.posts.append({"url": url, **kwargs})
        return self.responses.pop(0)


def test_anysolver_polls_until_token_ready() -> None:
    session = SolverSession(
        [
            Response({"errorId": 0, "taskId": "task-1"}),
            Response({"errorId": 0, "status": "processing"}),
            Response(
                {
                    "errorId": 0,
                    "status": "ready",
                    "cost": 0.01,
                    "provider": "auto",
                    "solution": {"token": "captcha-token", "userAgent": "ua"},
                }
            ),
        ]
    )
    solver = AnySolver("key", session=session)
    result = solver.solve({"type": "Task"}, interval=0.01, timeout=1)
    assert result.token == "captcha-token"
    assert result.task_id == "task-1"
    assert session.posts[0]["url"] == "https://api.anysolver.com/createTask"
    assert session.posts[0]["json"]["clientKey"] == "key"
    assert session.posts[-1]["json"]["taskId"] == "task-1"


def test_anysolver_raises_on_failed_task() -> None:
    session = SolverSession(
        [
            Response({"errorId": 0, "taskId": "task-1"}),
            Response(
                {
                    "errorId": 1,
                    "errorCode": "CAPTCHA_UNSOLVABLE",
                    "errorDescription": "unsolvable",
                    "status": "failed",
                }
            ),
        ]
    )
    with pytest.raises(APIError, match="unsolvable"):
        AnySolver("key", session=session).solve({}, interval=0.01, timeout=1)
