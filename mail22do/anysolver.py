from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from curl_cffi import requests

from .exceptions import APIError, HTTPError

ANY_SOLVER_BASE_URL = "https://api.anysolver.com"


@dataclass(slots=True, frozen=True)
class CaptchaSolution:
    token: str
    task_id: str
    cost: float | None = None
    provider: str = ""
    user_agent: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


class AnySolver:
    """Small AnySolver task client used by the automation examples."""

    def __init__(
        self,
        client_key: str,
        *,
        base_url: str = ANY_SOLVER_BASE_URL,
        session: Any | None = None,
        timeout: float = 30,
    ) -> None:
        if not client_key:
            raise ValueError("client_key is required")
        self.client_key = client_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = session or requests.Session()

    def close(self) -> None:
        close = getattr(self.session, "close", None)
        if close is not None:
            close()

    def __enter__(self) -> AnySolver:
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()

    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        response = self.session.post(
            f"{self.base_url}/{path.lstrip('/')}",
            json={"clientKey": self.client_key, **payload},
            timeout=self.timeout,
        )
        if response.status_code >= 400:
            raise HTTPError(
                response.status_code,
                "AnySolver request failed",
                body=response.text[:1000],
            )
        try:
            data = response.json()
        except ValueError as exc:
            raise APIError(
                "AnySolver returned invalid JSON", status_code=response.status_code
            ) from exc
        if not isinstance(data, dict):
            raise APIError(
                "AnySolver returned an unexpected JSON shape",
                status_code=response.status_code,
            )
        return data

    def create_task(
        self,
        task: dict[str, Any],
        *,
        settings: dict[str, Any] | None = None,
    ) -> str:
        payload: dict[str, Any] = {"task": task}
        if settings:
            payload["settings"] = settings
        data = self._post("/createTask", payload)
        if data.get("errorId"):
            raise APIError(
                str(data.get("errorDescription") or "AnySolver task was rejected"),
                payload=data,
            )
        task_id = data.get("taskId")
        if not task_id:
            raise APIError("AnySolver did not return a taskId", payload=data)
        return str(task_id)

    def get_task_result(self, task_id: str) -> dict[str, Any]:
        data = self._post("/getTaskResult", {"taskId": task_id})
        if data.get("errorId") and data.get("status") != "failed":
            raise APIError(
                str(data.get("errorDescription") or "AnySolver task failed"),
                payload=data,
            )
        return data

    def solve(
        self,
        task: dict[str, Any],
        *,
        settings: dict[str, Any] | None = None,
        timeout: float = 180,
        interval: float = 2,
    ) -> CaptchaSolution:
        task_id = self.create_task(task, settings=settings)
        deadline = time.monotonic() + timeout
        while True:
            data = self.get_task_result(task_id)
            status = data.get("status")
            if status == "ready":
                solution = data.get("solution") or {}
                token = str(solution.get("token") or "")
                if not token:
                    raise APIError("AnySolver returned an empty token", payload=data)
                return CaptchaSolution(
                    token=token,
                    task_id=task_id,
                    cost=data.get("cost"),
                    provider=str(data.get("provider") or ""),
                    user_agent=solution.get("userAgent"),
                    raw=data,
                )
            if status == "failed":
                raise APIError(
                    str(
                        data.get("errorDescription")
                        or data.get("errorCode")
                        or "AnySolver task failed"
                    ),
                    payload=data,
                )
            if time.monotonic() >= deadline:
                raise TimeoutError(f"AnySolver task {task_id} did not finish")
            time.sleep(min(interval, max(0.0, deadline - time.monotonic())))
