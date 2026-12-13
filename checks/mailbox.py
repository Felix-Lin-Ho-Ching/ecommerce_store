"""Print the latest synthetic account link locally. Never served by HTTP."""

import os
import sys
from contextlib import closing

if __name__ == "__main__":
    if os.getenv("DEMO_MODE") != "1":
        raise SystemExit("Explicit demo mode required")
    import server
    from store.accounts import signed

    with closing(server.connect()) as db:
        if (
            server.RESTORED_DEMO
            or len(sys.argv) not in (2, 3)
            or not sys.argv[1].endswith(".test")
        ):
            raise SystemExit("Use one fictional address on an active demo")
        row = db.execute(
            "SELECT id FROM challenges WHERE email=? ORDER BY rowid DESC",
            (sys.argv[1],),
        ).fetchone()
        action = "access"
        if sys.argv[2:] == ["newsletter"]:
            row = db.execute(
                "SELECT key,confirmed FROM consent WHERE email=?", (sys.argv[1],)
            ).fetchone()
            action = "unsubscribe" if row and row[1] else "confirm"
        if not row:
            raise SystemExit("No pending message")
        print(
            (server.BASE or "http://127.0.0.1:" + os.getenv("PORT", "3000"))
            + "/#"
            + action
            + "="
            + signed(db, True, row[0])
        )
