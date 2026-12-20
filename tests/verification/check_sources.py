"""Compile repository Python files and check import and privacy defaults."""

from pathlib import Path
import subprocess
import sys

from disposable_mysql import ROOT, require_disposable


def main() -> int:
    require_disposable()
    if sys.argv[1:] == ["--collect"]:
        import pytest

        class Inventory:
            def pytest_collection_finish(self, session):
                count = sum(
                    "database_context" in item.fixturenames or item.path.name == "test_workflow_recovery.py"
                    for item in session.items
                )
                print(f"Collected {len(session.items)} permanent tests, including {count} MySQL-dependent cases.")

        return pytest.main(["--collect-only", "-qq", "-p", "no:cacheprovider"], plugins=[Inventory()])

    paths = subprocess.check_output(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                                    cwd=ROOT).decode().split("\0")
    sources = [ROOT / Path(name) for name in paths if name.endswith(".py") and (ROOT / name).is_file()]
    for path in sources:
        compile(path.read_bytes(), str(path), "exec")
    import app.api
    import dashboard
    from app.auth import MICROSOFT_SCOPES
    from app.gemini_extractor import _DEFAULT_MODEL
    from app.real_email_gate import real_email_extraction_enabled

    assert callable(app.api.create_app) and callable(dashboard.main)
    assert MICROSOFT_SCOPES == ["Mail.Read", "User.Read"]
    assert _DEFAULT_MODEL == "gemini-3.5-flash-lite" and not real_email_extraction_enabled()
    print(f"Compiled {len(sources)} Python files. Imports, Graph scopes, model and opt-in checks passed.")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    raise SystemExit(main())
