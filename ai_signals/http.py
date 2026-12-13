"""礼貌的 HTTP 客户端：诚实 UA、间隔、重试、大小上限。"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

import requests

from .config import HTTP_TIMEOUT, MAX_BYTES, USER_AGENT


@dataclass
class Resp:
    url: str
    final_url: str
    status: int | None
    content: bytes | None
    content_type: str = ""
    headers: dict = field(default_factory=dict)
    error: str = ""

    @property
    def ok(self) -> bool:
        return self.status is not None and 200 <= self.status < 300 and self.content is not None

    def text(self) -> str:
        if self.content is None:
            return ""
        for enc in ("utf-8", "gb18030"):
            try:
                return self.content.decode(enc)
            except UnicodeDecodeError:
                continue
        return self.content.decode("utf-8", errors="replace")


KEEP_HEADERS = {"content-type", "x-robots-tag", "content-usage", "content-signal", "link",
                "crawler-price", "crawler-charged", "crawler-exact-price", "crawler-max-price",
                "server", "location", "retry-after", "cf-mitigated", "cf-ray", "via"}


class PoliteSession:
    def __init__(self, delay: float, user_agent: str = USER_AGENT):
        self.delay = delay
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": user_agent, "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.5"})
        self._last: dict[str, float] = {}

    def _wait(self, key: str):
        last = self._last.get(key)
        if last is not None:
            gap = time.monotonic() - last
            if gap < self.delay:
                time.sleep(self.delay - gap)
        self._last[key] = time.monotonic()

    def get(self, url: str, *, key: str = "", retries: int = 2, timeout: float = HTTP_TIMEOUT,
            headers: dict | None = None) -> Resp:
        key = key or url.split("/")[2]
        err = ""
        for attempt in range(retries + 1):
            self._wait(key)
            try:
                r = self.s.get(url, timeout=timeout, stream=True, allow_redirects=True, headers=headers)
                chunks, total = [], 0
                for chunk in r.iter_content(65536):
                    chunks.append(chunk)
                    total += len(chunk)
                    if total >= MAX_BYTES:
                        break
                r.close()
                hdrs = {k.lower(): v for k, v in r.headers.items() if k.lower() in KEEP_HEADERS}
                if r.status_code in (429, 503) and attempt < retries:
                    ra = r.headers.get("Retry-After", "")
                    time.sleep(min(float(ra) if ra.isdigit() else 5 * (attempt + 1), 60))
                    continue
                return Resp(url, r.url, r.status_code, b"".join(chunks),
                            r.headers.get("Content-Type", ""), hdrs)
            except requests.RequestException as e:
                err = f"{type(e).__name__}: {e}"[:300]
                if attempt < retries:
                    time.sleep(3 * (attempt + 1))
        return Resp(url, url, None, None, error=err)
