"""HTTP transport — spec 005 FR-8. Replaceable: anything with ``send(Request) -> Response``.

``UrllibTransport`` is the default (stdlib). ``RecordingTransport`` records requests and answers
from canned responses or raises ``DryRun`` — used for dry runs and tests, no server needed.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from scheduler_client.errors import ServiceUnreachableError


@dataclass(frozen=True)
class Request:
    method: str
    url: str          # base URL + path, no query string
    query: Dict[str, str] = field(default_factory=dict)
    body: Any = None  # JSON-serialisable, or None

    @property
    def full_url(self) -> str:
        return self.url + ("?" + urllib.parse.urlencode(self.query) if self.query else "")


@dataclass(frozen=True)
class Response:
    status: int
    data: Any  # parsed JSON, or None for an empty body


class Transport:
    """Interface: send one request, return the response (including HTTP error statuses).
    Raise ``ServiceUnreachableError`` when nothing answers."""

    def send(self, request: Request) -> Response:  # pragma: no cover - interface
        raise NotImplementedError


class UrllibTransport(Transport):
    def __init__(self, timeout: float = 15.0) -> None:
        self.timeout = timeout

    def send(self, request: Request) -> Response:
        data = None if request.body is None else json.dumps(request.body).encode("utf-8")
        req = urllib.request.Request(
            request.full_url, data=data, method=request.method,
            headers={"content-type": "application/json", "accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return Response(resp.status, _json(resp.read()))
        except urllib.error.HTTPError as err:
            return Response(err.code, _json(err.read()))
        except (urllib.error.URLError, ConnectionError, TimeoutError, OSError) as err:
            reason = getattr(err, "reason", err)
            base = request.url.split("/", 3)
            where = "/".join(base[:3]) if len(base) >= 3 else request.url
            raise ServiceUnreachableError(f"no answer from {where}: {reason}") from None


class DryRun(Exception):
    """Raised by ``RecordingTransport(dry_run=True)`` instead of sending; ``.request`` is what
    would have been sent."""

    def __init__(self, request: Request) -> None:
        super().__init__(f"dry run: {request.method} {request.full_url}")
        self.request = request


class RecordingTransport(Transport):
    """Records every request. Answers with ``responder(request)`` (default: 200, null), or
    raises ``DryRun`` when ``dry_run`` is True."""

    def __init__(self, responder: Optional[Callable[[Request], Tuple[int, Any]]] = None,
                 dry_run: bool = False) -> None:
        self.requests: List[Request] = []
        self.responder = responder
        self.dry_run = dry_run

    def send(self, request: Request) -> Response:
        self.requests.append(request)
        if self.dry_run:
            raise DryRun(request)
        status, data = self.responder(request) if self.responder else (200, None)
        return Response(status, data)


def _json(raw: bytes) -> Any:
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {"message": raw.decode("utf-8", "replace")}
