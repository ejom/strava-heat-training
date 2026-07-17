"""One-time helper to get a Strava refresh token.

Run it, approve in the browser, paste the printed token into .env.
Needs STRAVA_CLIENT_ID and STRAVA_CLIENT_SECRET in .env first, and the app's
"Authorization Callback Domain" set to `localhost` at
https://www.strava.com/settings/api
"""

import http.server
import os
import urllib.parse
import webbrowser

import requests
from dotenv import load_dotenv

PORT = 8000
REDIRECT_URI = f"http://localhost:{PORT}/callback"
SCOPE = "activity:read"  # public activities only

result = {}


class CallbackHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        params = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        result.update({k: v[0] for k, v in params.items()})
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        message = "Authorized. Back to the terminal." if "code" in params else "No code returned."
        self.wfile.write(f"<h2>{message}</h2>".encode())

    def log_message(self, *args):
        pass


def main():
    load_dotenv()
    client_id = os.environ["STRAVA_CLIENT_ID"]
    client_secret = os.environ["STRAVA_CLIENT_SECRET"]

    auth_url = "https://www.strava.com/oauth/authorize?" + urllib.parse.urlencode(
        {
            "client_id": client_id,
            "redirect_uri": REDIRECT_URI,
            "response_type": "code",
            "approval_prompt": "force",
            "scope": SCOPE,
        }
    )

    print(f"Opening browser. If nothing happens, visit:\n{auth_url}\n")
    webbrowser.open(auth_url)

    with http.server.HTTPServer(("localhost", PORT), CallbackHandler) as server:
        server.handle_request()

    if "code" not in result:
        raise SystemExit(f"Authorization failed: {result.get('error', 'no code returned')}")

    resp = requests.post(
        "https://www.strava.com/oauth/token",
        data={
            "client_id": client_id,
            "client_secret": client_secret,
            "code": result["code"],
            "grant_type": "authorization_code",
        },
        timeout=30,
    )
    resp.raise_for_status()

    print(f"\nAdd this to .env:\n\nSTRAVA_REFRESH_TOKEN={resp.json()['refresh_token']}\n")


if __name__ == "__main__":
    main()
