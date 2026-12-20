"""Store a backend client token under the current user's DPAPI protection."""

from secrets import token_urlsafe

from msal_extensions import CrossPlatLock, FilePersistenceWithDataProtection

from app.local_paths import local_app_directory


API_HOST = "127.0.0.1"
API_PORT = 8765
API_TOKEN_HEADER = "X-EmailOps-Token"


def local_api_token(*, create: bool = False) -> str:
    directory = local_app_directory()
    path = directory / "local_api_token.bin"
    if create:
        directory.mkdir(parents=True, exist_ok=True)
    with CrossPlatLock(str(path) + ".lockfile"):
        secret = FilePersistenceWithDataProtection(str(path))
        if create and not path.exists():
            secret.save(token_urlsafe(32))
        value = secret.load()
    if len(value) != 43 or not all(character.isascii() and (
        character.isalnum() or character in "_-"
    ) for character in value):
        raise RuntimeError("Local API credential is invalid.")
    return value
