"""Petit client HTTP (bibliothèque standard : rien à installer)."""
import json
import urllib.error
import urllib.request
import uuid


class HttpError(Exception):
    def __init__(self, status, body):
        super().__init__(f"HTTP {status}")
        self.status, self.body = status, body


def request(method, url, data=None, headers=None, timeout=30):
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        raise HttpError(e.code, e.read()[:4000].decode("utf-8", "replace"))


def get_json(url, timeout=30):
    return json.loads(request("GET", url, timeout=timeout)[1] or b"null")


def post_json(url, obj, timeout=30):
    body = request("POST", url, json.dumps(obj).encode(), {"Content-Type": "application/json"}, timeout)[1]
    return json.loads(body) if body else {}


def multipart(fields: dict, file_field: str, filename: str, content: bytes, mime="application/octet-stream"):
    b = uuid.uuid4().hex
    out = b""
    for k, v in fields.items():
        out += f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    out += (f'--{b}\r\nContent-Disposition: form-data; name="{file_field}"; filename="{filename}"\r\n'
            f"Content-Type: {mime}\r\n\r\n").encode() + content + f"\r\n--{b}--\r\n".encode()
    return out, {"Content-Type": f"multipart/form-data; boundary={b}"}
