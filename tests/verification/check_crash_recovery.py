"""Terminate only a synthetic disposable-MySQL lease holder and recheck ownership."""

import subprocess
import sys
from time import monotonic, sleep

from disposable_mysql import ROOT, require_disposable

require_disposable()
sys.path.insert(0, str(ROOT))
from app.database import engine
from app.database_lease import database_lease
from app.sync_jobs import MAILBOX_LEASE


if len(sys.argv) > 1:
    from threading import Event

    with database_lease(engine, MAILBOX_LEASE) as lease:
        lease.require()
        print("SYNTHETIC-LEASE", flush=True)
        Event().wait(20)
else:
    child = subprocess.Popen([sys.executable, "-B", __file__, "hold"], stdout=subprocess.PIPE, text=True)
    try:
        assert child.stdout.readline().strip() == "SYNTHETIC-LEASE"
        with database_lease(engine, MAILBOX_LEASE) as contender:
            assert not contender
    finally:
        if child.poll() is None:
            child.terminate()
        child.wait(timeout=8)
        child.stdout.close()
    deadline = monotonic() + 5
    while monotonic() < deadline:
        with database_lease(engine, MAILBOX_LEASE) as recovered:
            if recovered:
                recovered.require()
                break
        sleep(0.05)
    else:
        raise RuntimeError("MySQL did not release the synthetic process lease in time.")
    print("Distinct process excluded while owner lived; the lease was reacquired after termination.")
