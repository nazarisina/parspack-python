"""Smoke test of an installed wheel: import, construct a client, one dry request via respx.

Run it with the interpreter of a fresh virtual environment where only the wheel (and respx)
is installed, from a directory outside the repository so the source tree is not imported:

    python scripts/smoke_wheel.py
"""

from __future__ import annotations

import pathlib
import sys

import httpx
import respx

import parspack
from parspack import AsyncParspack, Parspack, SafetyError

TOKEN = "tok_SENTINEL_0123456789abcdef"


def main() -> None:
    location = pathlib.Path(parspack.__file__).resolve()
    assert "site-packages" in location.parts, f"imported from the source tree: {location}"
    assert (location.parent / "py.typed").exists(), "py.typed missing"
    assert len(parspack.OPERATIONS) == 490

    body = {
        "vms": [{"id": "63e1-971a-654f-6bac", "name": "web-1", "status": "active"}],
        "links": {},
        "meta": {"total": 1},
    }
    with respx.mock(assert_all_mocked=True) as router:
        route = router.get("https://my.parspack.com/cserver/api/public/v1/vms").mock(
            return_value=httpx.Response(200, json=body)
        )
        with Parspack(token=TOKEN, trust_env=False) as client:
            assert TOKEN not in repr(client)
            page = client.server.vms.list()
            assert [vm.name for vm in page] == ["web-1"], page
            request = route.calls.last.request
            assert request.headers["authorization"] == f"Bearer {TOKEN}"
            try:
                client.server.vms.delete("63e1-971a-654f-6bac")
            except SafetyError:
                pass
            else:
                raise AssertionError("destructive call was not gated")
            prepared = client.prepare("server.vms.get", id="x")
            assert TOKEN not in str(prepared)
        assert route.call_count == 1
        AsyncParspack(token=TOKEN, trust_env=False)
    print(f"smoke ok: parspack {parspack.__version__} from {location.parent}", file=sys.stdout)


if __name__ == "__main__":
    main()
