"""
Entry point: `python -m pybeans.server`.

Binds 127.0.0.1 only, not 0.0.0.0 -- there's no authentication (single
local user, same machine as the desktop app, per the Phase 9 plan), so
listening on every interface would let any other device on the LAN
read/write the user's project.
"""

from __future__ import annotations

import uvicorn

from .app import create_app

app = create_app()


def main() -> None:
    uvicorn.run(app, host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
