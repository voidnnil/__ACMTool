from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import requests

from .harness import TEST_PASSWORD


@dataclass
class ApiClient:
    base_url: str
    session: requests.Session

    def request(self, method: str, path: str, **kwargs: Any) -> requests.Response:
        kwargs.setdefault("timeout", 20)
        return self.session.request(method, f"{self.base_url}{path}", **kwargs)

    def get(self, path: str, **kwargs: Any) -> requests.Response:
        return self.request("GET", path, **kwargs)

    def post(self, path: str, **kwargs: Any) -> requests.Response:
        return self.request("POST", path, **kwargs)

    def patch(self, path: str, **kwargs: Any) -> requests.Response:
        return self.request("PATCH", path, **kwargs)

    def delete(self, path: str, **kwargs: Any) -> requests.Response:
        return self.request("DELETE", path, **kwargs)

    def close(self) -> None:
        self.session.close()


def login(base_url: str, password: str = TEST_PASSWORD) -> ApiClient:
    session = requests.Session()
    response = session.post(
        f"{base_url}/api/auth/login",
        json={"password": password},
        timeout=20,
    )
    response.raise_for_status()
    token = response.json()["access_token"]
    session.headers.update({"Authorization": f"Bearer {token}"})
    return ApiClient(base_url=base_url, session=session)
