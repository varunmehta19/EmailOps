"""Start or verify the dedicated Windows MySQL instance for synthetic tests."""

import argparse
import os
from pathlib import Path
import re
from secrets import token_hex
import socket
import subprocess
import sys

import pymysql


ROOT = Path(__file__).resolve().parents[2]
BASE = Path(os.environ["TEMP"]).resolve() / "emailops-phase3-mysql-6ea4b58"
PORT = 43327
DATABASE = "emailops_phase3_test_6ea4b58"
REHEARSAL_SCHEMA = re.compile(rf"{DATABASE}_(?:migrate|restore)_[a-f0-9]{{8}}")


def mysql_bin(program: str) -> Path:
    directory = os.environ.get("EMAILOPS_TEST_MYSQL_BIN")
    default = Path(os.environ["ProgramFiles"]) / "MySQL" / "MySQL Server 8.0" / "bin"
    return (Path(directory) if directory else default) / f"{program}.exe"


def password() -> str:
    bootstrap = (BASE / "boot.sql").read_text(encoding="ascii")
    match = re.search(r"IDENTIFIED BY '([a-f0-9]{64})'", bootstrap)
    if match is None:
        raise RuntimeError("Dedicated MySQL bootstrap credential missing.")
    return match[1]


def connect(database: str | None = DATABASE):
    if database is not None and database != DATABASE and not REHEARSAL_SCHEMA.fullmatch(database):
        raise ValueError("Unexpected disposable schema name.")
    connection = pymysql.connect(host="127.0.0.1", port=PORT, user="root", password=password(),
                                 database=database, connect_timeout=5)
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT DATABASE(), @@datadir")
            name, directory = cursor.fetchone()
        if name != database or Path(directory).resolve() != (BASE / "data").resolve():
            raise RuntimeError("Unexpected MySQL instance identity.")
    except BaseException:
        connection.close()
        raise
    return connection


def environment(database: str = DATABASE) -> dict[str, str]:
    with connect(database):
        pass
    return os.environ | {
        "DB_HOST": "127.0.0.1", "DB_PORT": str(PORT), "DB_NAME": database, "DB_USER": "root",
        "DB_PASSWORD": password(), "ENABLE_REAL_EMAIL_EXTRACTION": "false", "GEMINI_API_KEY": "",
        "GOOGLE_API_KEY": "", "MICROSOFT_CLIENT_ID": "",
    }


def require_disposable() -> None:
    expected = environment()
    if any(os.environ.get(name) != expected[name] for name in (
        "DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD", "ENABLE_REAL_EMAIL_EXTRACTION",
        "GEMINI_API_KEY", "GOOGLE_API_KEY", "MICROSOFT_CLIENT_ID",
    )):
        raise RuntimeError("Use the disposable MySQL launcher for this check.")


def start() -> None:
    with socket.socket() as check:
        check.bind(("127.0.0.1", PORT))
    executable = mysql_bin("mysqld")
    base_arguments = [str(executable), "--no-defaults", f"--basedir={executable.parent.parent}",
                      f"--datadir={BASE / 'data'}", "--console"]
    if not BASE.exists():
        BASE.mkdir()
        subprocess.run([*base_arguments, "--initialize-insecure"], check=True)
        (BASE / "boot.sql").write_text(
            f"ALTER USER 'root'@'localhost' IDENTIFIED BY '{token_hex(32)}';\n"
            f"CREATE DATABASE IF NOT EXISTS `{DATABASE}` CHARACTER SET utf8mb4;\n", encoding="ascii",
        )
    password()
    subprocess.run([*base_arguments, f"--init-file={BASE / 'boot.sql'}", "--bind-address=127.0.0.1",
                    f"--port={PORT}", "--mysqlx=OFF"], check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("start", "run"))
    parser.add_argument("command", nargs=argparse.REMAINDER)
    options = parser.parse_args()
    if options.action == "start" and not options.command:
        start()
        return 0
    if options.action != "run" or not options.command:
        parser.error("Supply a Python command after run.")
    env = environment()
    print("Isolated MySQL identity verified", flush=True)
    command = []
    for argument in options.command:
        if argument.startswith("--phase3-temp="):
            name = argument.partition("=")[2]
            if not re.fullmatch(r"pytest-[a-z0-9-]{1,60}", name) or (BASE / name).exists():
                parser.error("Use a fresh pytest-* temporary directory name.")
            argument = f"--basetemp={BASE / name}"
        command.append(argument)
    return subprocess.call([sys.executable, "-B", *command], cwd=ROOT, env=env)


if __name__ == "__main__":
    raise SystemExit(main())
