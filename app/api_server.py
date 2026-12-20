"""Run the private EmailOps API on the IPv4 loopback interface."""

import logging
import uvicorn

from app.local_api_security import API_HOST, API_PORT


def main() -> None:
    for name in ("httpx", "httpx2", "httpcore", "msal"):
        logging.getLogger(name).setLevel(logging.WARNING)
    uvicorn.run(
        "app.api:app", host=API_HOST, port=API_PORT,
        access_log=False, proxy_headers=False, workers=1,
    )


if __name__ == "__main__":
    main()
