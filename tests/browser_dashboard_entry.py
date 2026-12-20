"""Launch the genuine dashboard pointed at the local synthetic integration server."""

import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app.dashboard_client as client
import dashboard


client.API_URL = f"http://127.0.0.1:{int(os.environ['EMAILOPS_TEST_API_PORT'])}"
client.local_api_token = lambda: "synthetic-browser-api-key"
dashboard.main()
