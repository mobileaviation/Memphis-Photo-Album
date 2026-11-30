"""Read-only Piwigo API client with pinned DNS, bounded responses and scoped cookies."""
from __future__ import annotations

import hashlib
import http.client
import ipaddress
import json
import os
import socket
import ssl
import time
from html.parser import HTMLParser
from http.cookiejar import CookieJar
from urllib.parse import urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import Request
import certifi


class PiwigoError(ValueError):
    pass


class PiwigoFileError(ValueError):
    pass


def configured_hosts(name: str) -> set[str]:
    return {host.strip().lower().rstrip(".") for host in os.getenv(name, "").split(",") if host.strip()}


def normalize_source(value: str) -> str:
    try:
        parsed = urlsplit(value.strip())
        if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError()
        if any(ord(char) < 32 or ord(char) == 127 for char in value) or "%" in parsed.hostname:
            raise ValueError()
        host = parsed.hostname.encode("idna").decode("ascii").lower().rstrip(".")
        port = parsed.port
        if port is not None and not 1 <= port <= 65535:
            raise ValueError()
        authority = f"[{host}]" if ":" in host else host
        if port and port != (443 if parsed.scheme == "https" else 80):
            authority += f":{port}"
        path = parsed.path.rstrip("/")
        for endpoint in ("/ws.php", "/index.php"):
            if path.endswith(endpoint):
                path = path[:-len(endpoint)]
        return urlunsplit((parsed.scheme, authority, path.rstrip("/") + "/", "", ""))
    except (ValueError, UnicodeError):
        raise PiwigoError("Enter the base Piwigo gallery URL without credentials, query parameters or a category link.")


def origin(value: str) -> tuple:
    parsed = urlsplit(value)
    return parsed.scheme, parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80)


def resolve_address(host: str, port: int) -> str:
    permitted = host.lower().rstrip(".") in (configured_hosts("PIWIGO_ALLOWED_HOSTS") | configured_hosts("PIWIGO_MEDIA_HOSTS"))
    try:
        addresses = list(dict.fromkeys(row[4][0] for row in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)))
    except OSError:
        raise PiwigoError("The Piwigo host could not be resolved.")
    if not addresses:
        raise PiwigoError("The Piwigo host could not be resolved.")
    for address in addresses:
        ip = ipaddress.ip_address(address)
        ip = getattr(ip, "ipv4_mapped", None) or ip
        metadata_address = str(ip) in {"100.100.100.200", "168.63.129.16", "fd00:ec2::254"}
        if metadata_address or ip.is_link_local or ip.is_multicast or ip.is_unspecified or (not ip.is_global and not permitted):
            raise PiwigoError("Private Piwigo hosts must be explicitly allowed in PIWIGO_ALLOWED_HOSTS on the server. Link-local and metadata addresses are blocked.")
    return addresses[0]


class _PinnedHTTP(http.client.HTTPConnection):
    def __init__(self, host, port, address):
        super().__init__(host, port, timeout=20)
        self.address = address

    def connect(self):
        self.sock = socket.create_connection((self.address, self.port), self.timeout)


class _PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, port, address):
        context = ssl.create_default_context()
        # Windows can have stale/missing public CA entries. Augment system and
        # explicitly configured trust with the maintained Mozilla root bundle;
        # do not disable chain or hostname verification.
        context.load_verify_locations(cafile=certifi.where())
        super().__init__(host, port, timeout=20, context=context)
        self.address = address

    def connect(self):
        raw = socket.create_connection((self.address, self.port), self.timeout)
        try:
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except Exception:
            raw.close()
            raise


class _PlainText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.hidden += 1
        elif tag in ("br", "p", "div") and not self.hidden:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, value):
        if not self.hidden:
            self.parts.append(value)


def plain_text(value, limit: int) -> str:
    parser = _PlainText()
    parser.feed(str(value or ""))
    return "\n".join(line.strip() for line in "".join(parser.parts).splitlines() if line.strip())[:limit]


def result_list(value, name: str) -> list:
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        return value.get(name, []) if isinstance(value.get(name), list) else []
    return []


class PiwigoClient:
    def __init__(self, url: str):
        self.base_url = normalize_source(url)
        self.source_key = hashlib.sha256(self.base_url.encode()).hexdigest()
        self.cookies = CookieJar()
        self.categories = []

    def _request(self, url: str, *, body: bytes | None = None, limit: int = 8 * 1024 * 1024, media: bool = False, redirects: int = 0) -> bytes:
        try:
            parsed = urlsplit(url)
            if len(url) > 8192 or parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password or parsed.fragment or any(ord(char) < 32 for char in url):
                raise PiwigoError("Piwigo provided an unsafe file URL.")
            same_origin = origin(url) == origin(self.base_url)
            if parsed.scheme == "http" and urlsplit(self.base_url).scheme == "https":
                raise PiwigoError("Piwigo provided an HTTP file URL for an HTTPS gallery. Fix the source URL configuration.")
            if not same_origin and (not media or parsed.hostname.lower() not in configured_hosts("PIWIGO_MEDIA_HOSTS")):
                raise PiwigoError("Piwigo files on another host must be explicitly allowed in PIWIGO_MEDIA_HOSTS. Use the final gallery URL instead of a redirect.")
            address = resolve_address(parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
            connection = (_PinnedHTTPS if parsed.scheme == "https" else _PinnedHTTP)(parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80), address)
            request = Request(url, data=body, headers={"User-Agent": "MeMenTos-Piwigo-Importer/1.0", "Accept-Encoding": "identity"})
            if body is not None:
                request.add_header("Content-Type", "application/x-www-form-urlencoded")
            if same_origin:
                self.cookies.add_cookie_header(request)
            try:
                target = urlunsplit(("", "", parsed.path or "/", parsed.query, ""))
                connection.request("POST" if body is not None else "GET", target, body=body, headers=dict(request.header_items()))
                response = connection.getresponse()
                if same_origin:
                    self.cookies.extract_cookies(response, request)
                if response.status in (301, 302, 303, 307, 308):
                    if body is not None or not media or redirects >= 3 or not response.getheader("Location"):
                        raise PiwigoError("Piwigo redirected the request. Use the final gallery URL, including HTTPS when required.")
                    return self._request(urljoin(url, response.getheader("Location")), limit=limit, media=True, redirects=redirects + 1)
                if response.status != 200:
                    raise (PiwigoFileError if media else PiwigoError)("The Piwigo file could not be downloaded." if media else "Piwigo could not be reached or access was denied.")
                length = response.getheader("Content-Length")
                if length and int(length) > limit:
                    raise (PiwigoFileError if media else PiwigoError)("The Piwigo response exceeds the import size limit.")
                chunks, count, deadline = [], 0, time.monotonic() + (120 if media else 30)
                while True:
                    chunk = response.read(min(64 * 1024, limit + 1 - count))
                    if not chunk:
                        break
                    chunks.append(chunk)
                    count += len(chunk)
                    if count > limit or time.monotonic() > deadline:
                        raise (PiwigoFileError if media else PiwigoError)("The Piwigo response exceeds the import size or time limit.")
                return b"".join(chunks)
            finally:
                connection.close()
        except (PiwigoError, PiwigoFileError):
            raise
        except ssl.SSLCertVerificationError:
            raise (PiwigoFileError if media else PiwigoError)("Piwigo TLS certificate verification failed. Check certificate validity, hostname and CA trust on the server.")
        except (OSError, ValueError, http.client.HTTPException):
            raise (PiwigoFileError if media else PiwigoError)("The Piwigo request failed. Check the URL, connection and TLS certificate.")

    def api(self, method: str, **params):
        if method not in {"pwg.session.login", "pwg.categories.getList", "pwg.categories.getImages", "pwg.images.getInfo", "pwg.users.getList"}:
            raise PiwigoError("Unsupported Piwigo API operation.")
        body = urlencode({"method": method, **params}).encode()
        try:
            result = json.loads(self._request(urljoin(self.base_url, "ws.php?format=json"), body=body))
            if not isinstance(result, dict) or result.get("stat") != "ok":
                raise PiwigoError("Piwigo rejected the API request. Check the account permissions and reconnect if its session expired.")
            return result.get("result")
        except (ValueError, RecursionError) as error:
            if isinstance(error, PiwigoError):
                raise
            raise PiwigoError("The server did not return a valid Piwigo JSON response.")

    def connect(self, username: str = "", password: str = "") -> list[dict]:
        parsed = urlsplit(self.base_url)
        if password and not username:
            raise PiwigoError("Enter a Piwigo username or leave both account fields empty.")
        if username:
            if parsed.scheme != "https" and parsed.hostname not in configured_hosts("PIWIGO_ALLOWED_HOSTS"):
                raise PiwigoError("Use HTTPS when logging in to Piwigo, or explicitly allow a trusted local host in PIWIGO_ALLOWED_HOSTS.")
            if self.api("pwg.session.login", username=username, password=password) is not True:
                raise PiwigoError("Piwigo login failed. Check the username and password.")
        result = self.api("pwg.categories.getList", recursive="true", tree_output="false", fullname="false")
        rows = result_list(result.get("categories") if isinstance(result, dict) else result, "category")
        if len(rows) > 10000:
            raise PiwigoError("Too many Piwigo categories. Import a smaller gallery.")
        categories = []
        for index, row in enumerate(rows):
            try:
                identifier = int(row["id"])
                ancestors = [int(value) for value in str(row.get("uppercats", identifier)).split(",") if value.strip()]
                parent = int(row.get("id_uppercat") or (ancestors[-2] if len(ancestors) > 1 else 0)) or None
                if not 0 < identifier <= 2147483647 or parent == identifier:
                    raise ValueError()
                categories.append({"id": identifier, "parent_id": parent, "name": plain_text(row.get("name_raw") or row.get("name"), 140) or f"Piwigo {identifier}", "description": plain_text(row.get("comment_raw") or row.get("comment"), 1000), "count": max(0, int(row.get("nb_images") or 0)), "order": index})
            except (KeyError, TypeError, ValueError):
                raise PiwigoError("Piwigo returned invalid category data.")
        if len({category["id"] for category in categories}) != len(categories):
            raise PiwigoError("Piwigo returned invalid category data.")
        self.categories = categories
        return categories

    def images(self, category_id: int, checkpoint_callback=None):
        seen = set()
        for page in range(1001):
            if checkpoint_callback:
                checkpoint_callback()
            result = self.api("pwg.categories.getImages", cat_id=category_id, recursive="false", per_page=100, page=page)
            rows = result_list(result.get("images") if isinstance(result, dict) else result, "image")
            if not rows:
                return
            added = 0
            for row in rows:
                identifier = int(row["id"])
                if identifier not in seen:
                    seen.add(identifier)
                    added += 1
                    yield identifier
            if not added:
                raise PiwigoError("Piwigo pagination repeated a page. Import stopped to prevent duplicates.")
            paging = result.get("paging", {}) if isinstance(result, dict) else {}
            total = int(paging["total_count"]) if isinstance(paging, dict) and paging.get("total_count") is not None else None
            if (total is not None and len(seen) >= total) or (total is None and len(rows) < 100):
                return
        raise PiwigoError("The Piwigo category exceeds the import item limit.")

    def download(self, value: str, limit: int) -> bytes:
        if not isinstance(value, str) or not value:
            raise PiwigoFileError("Piwigo did not provide an original file URL for this item.")
        return self._request(urljoin(self.base_url, value), media=True, limit=limit)
