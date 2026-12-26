"""A respx router that answers every catalog operation with its spec example."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx
import respx

from parspack import OPERATIONS
from parspack._operation import Operation

GENERATED = Path(__file__).resolve().parent / "generated"
CASES: List[Dict[str, Any]] = json.loads((GENERATED / "cases.json").read_text(encoding="utf-8"))
EXAMPLES: Dict[str, Any] = json.loads((GENERATED / "examples.json").read_text(encoding="utf-8"))
CASES_BY_ID = {c["id"]: c for c in CASES}


def example_response(op_id: str, body: Any = None, status: Optional[int] = None) -> httpx.Response:
    """The success response of an operation: its example, as JSON (or text for text/plain)."""
    op = OPERATIONS[op_id]
    case = CASES_BY_ID[op_id]
    if body is None:
        body = EXAMPLES.get(op_id)
    if op.shape.kind == "none":
        return httpx.Response(status or 204)
    if case.get("text_body"):
        text = body if isinstance(body, str) else json.dumps(body)
        return httpx.Response(status or 200, text=text, headers={"content-type": "text/plain"})
    if body is None:
        return httpx.Response(status or 200, content=b"")
    return httpx.Response(status or 200, json=body)


def path_regex(op: Operation, base: Optional[str] = None) -> re.Pattern[str]:
    server = (base or op.server).rstrip("/")
    template = re.escape(server + op.path)
    pattern = re.sub(r"\\\{[^}]+\\\}", "[^/?]+", template)
    return re.compile(f"^{pattern}(\\?.*)?$")


def _specificity(op: Operation) -> Tuple[int, int]:
    return (op.path.count("{"), -len(op.path))


class FakeAPI:
    """Routes for every operation; individual bodies can be overridden per operation id."""

    def __init__(self, router: respx.MockRouter) -> None:
        self.router = router
        self.bodies: Dict[str, Any] = {}
        self.sequences: Dict[str, List[httpx.Response]] = {}
        self.routes: Dict[str, respx.Route] = {}
        for op in sorted(OPERATIONS.values(), key=_specificity):
            route = router.route(method=op.method, url__regex=path_regex(op).pattern)
            route.side_effect = self._responder(op.id)
            self.routes[op.id] = route

    def _responder(self, op_id: str) -> Any:
        def respond(request: httpx.Request) -> httpx.Response:
            seq = self.sequences.get(op_id)
            if seq:
                return seq.pop(0) if len(seq) > 1 else seq[0]
            if op_id in self.bodies:
                value = self.bodies[op_id]
                if isinstance(value, httpx.Response):
                    return value
                if callable(value):
                    result = value(request)
                    if isinstance(result, httpx.Response):
                        return result
                    return httpx.Response(200, json=result)
                return httpx.Response(200, json=value)
            return example_response(op_id)

        return respond

    def set(self, op_id: str, body: Any) -> None:
        """Answer ``op_id`` with ``body`` (a JSON value, a Response or a callable)."""
        self.bodies[op_id] = body

    def sequence(self, op_id: str, responses: List[httpx.Response]) -> None:
        """Answer successive calls with ``responses`` (the last one repeats)."""
        self.sequences[op_id] = list(responses)

    def calls(self, op_id: str) -> List[httpx.Request]:
        return [call.request for call in self.routes[op_id].calls]

    def all_requests(self) -> List[httpx.Request]:
        return [call.request for call in self.router.calls]
