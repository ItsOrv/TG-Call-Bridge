import json
import urllib.error
import urllib.request


class Unauthorized(Exception):
    pass


class HttpControl:
    def __init__(self, base_url: str, bridge_id: str, secret: str, timeout: float = 10.0):
        self.base_url = base_url.rstrip("/")
        self.bridge_id = bridge_id
        self.secret = secret
        self.timeout = timeout

    def _request(self, method: str, path: str, body: dict | None = None) -> dict:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            self.base_url + path,
            data=data,
            method=method,
            headers={
                "X-Bridge-Id": self.bridge_id,
                "Authorization": f"Bearer {self.secret}",
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read() or b"{}")
        except urllib.error.HTTPError as exc:
            if exc.code == 401:
                raise Unauthorized("bridge credential rejected") from exc
            raise

