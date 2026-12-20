"""Verify process ownership and recovery without external mailbox providers."""

import sys
from threading import Event
from unittest.mock import Mock

import pytest

import app.sync_jobs as jobs
import main
from app.database import engine
from app.database_lease import LeaseLost, database_lease


def test_cli_and_backend_refuse_a_second_mailbox_run(monkeypatch):
    cli = Mock(return_value=0)
    backend = Mock(return_value="succeeded")
    monkeypatch.setattr(sys, "argv", ["main.py"])
    monkeypatch.setattr(main, "_run", cli)
    monkeypatch.setattr(jobs, "_sync_mailbox", backend)
    with database_lease(engine, jobs.MAILBOX_LEASE) as lease:
        lease.require()
        assert main.main() == 1
        assert jobs.sync_mailbox("synthetic@example.invalid", Event()) == "busy"
        cli.assert_not_called()
        backend.assert_not_called()
    assert main.main() == 0
    assert jobs.sync_mailbox("synthetic@example.invalid", Event()) == "succeeded"
    cli.assert_called_once()
    backend.assert_called_once()


def test_exception_and_socket_loss_release_coordination():
    purpose = "synthetic-recovery-check"
    with pytest.raises(RuntimeError, match="synthetic interruption"), database_lease(engine, purpose) as lease:
        lease.require()
        raise RuntimeError("synthetic interruption")
    with database_lease(engine, purpose) as interrupted:
        interrupted.require()
        interrupted.connection.invalidate()
        with pytest.raises(LeaseLost):
            interrupted.require()
    with database_lease(engine, purpose) as recovered:
        recovered.require()
