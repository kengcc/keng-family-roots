#!/usr/bin/env python3
"""Notify IndexNow after publication, using public sitemap page fingerprints."""
import hashlib, json, os, sys, time
from pathlib import Path
from urllib.parse import unquote, urlsplit, urljoin
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
SITE = os.environ["INDEXNOW_SITE"].rstrip("/")
HOST = urlsplit(SITE).netloc
KEY = os.environ["INDEXNOW_KEY"]
STATE = Path(".indexnow-state.json")
SNAPSHOT = Path(".indexnow-snapshot.json")

class Assets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = set()
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ("img", "script", "source", "video", "audio"):
            if attrs.get("src"):
                self.urls.add(attrs["src"])
            if attrs.get("srcset"):
                self.urls.update(x.strip().split()[0] for x in attrs["srcset"].split(",") if x.strip())
        if tag == "link" and attrs.get("rel") == "stylesheet" and attrs.get("href"):
            self.urls.add(attrs["href"])

def snapshot(root):
    root = Path(root).resolve()
    result = {}
    for node in ET.parse(root / "sitemap.xml").findall("s:url/s:loc", NS):
        url = node.text
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.netloc != HOST or parsed.query or parsed.fragment:
            raise ValueError(f"Unexpected sitemap URL: {url}")
        file = root / unquote(parsed.path).lstrip("/")
        if file.is_dir():
            file = file / "index.html"
        if not file.is_file() or not file.resolve().is_relative_to(root):
            raise ValueError(f"Missing sitemap page: {url}")
        content = file.read_bytes()
        digest = hashlib.sha256(content)
        assets = Assets()
        assets.feed(content.decode("utf-8"))
        for ref in sorted(assets.urls):
            asset = urlsplit(urljoin(url, ref))
            if asset.netloc != HOST:
                continue
            p = root / unquote(asset.path).lstrip("/")
            if p.is_file() and p.resolve().is_relative_to(root):
                digest.update(asset.path.encode())
                digest.update(hashlib.sha256(p.read_bytes()).digest())
        result[url] = digest.hexdigest()
    if not result:
        raise ValueError("Sitemap contains no public URLs")
    SNAPSHOT.write_text(json.dumps(result, sort_keys=True), encoding="utf-8")
    print(f"Fingerprinted {len(result)} public sitemap URLs.")

def get(url):
    req = Request(url, headers={"User-Agent": "GitHub-Pages-IndexNow/1.0", "Cache-Control": "no-cache"})
    with urlopen(req, timeout=20) as response:
        return response.read()

def submit():
    current = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    previous = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    changed = sorted(url for url, value in current.items() if previous.get(url) != value)
    removed = sorted(set(previous) - set(current))
    urls = changed + removed
    if not urls:
        print("No public URL changes since the last successful submission.")
        return
    key_url = f"{SITE}/{KEY}.txt"
    for attempt in range(12):
        try:
            if get(key_url).decode().strip() != KEY:
                raise ValueError("Verification key content does not match")
            live = ET.fromstring(get(f"{SITE}/sitemap.xml?indexnow={os.environ.get('GITHUB_SHA', 'manual')}"))
            if {x.text for x in live.findall("s:url/s:loc", NS)} != set(current):
                raise ValueError("Published sitemap does not match the build snapshot")
            break
        except (OSError, ValueError, ET.ParseError) as exc:
            if attempt == 11:
                raise RuntimeError("Published key or sitemap not ready") from exc
            time.sleep(10)
    for start in range(0, len(urls), 10000):
        batch = urls[start:start+10000]
        data = json.dumps({"host": HOST, "key": KEY, "keyLocation": key_url,
                           "urlList": batch}).encode()
        req = Request("https://api.indexnow.org/indexnow", data=data,
                      headers={"Content-Type": "application/json; charset=utf-8",
                               "User-Agent": "GitHub-Pages-IndexNow/1.0"})
        with urlopen(req, timeout=30) as response:
            if response.status not in (200, 202):
                raise RuntimeError(f"Unexpected IndexNow status {response.status}")
            print(f"IndexNow HTTP {response.status}: accepted {len(batch)} URL(s).")
    STATE.write_text(json.dumps(current, sort_keys=True), encoding="utf-8")
    print(f"Submitted {len(changed)} new/changed and {len(removed)} removed URLs.")

if __name__ == "__main__":
    if sys.argv[1] == "snapshot":
        snapshot(sys.argv[2])
    elif sys.argv[1] == "submit":
        submit()
    else:
        raise SystemExit("Usage: indexnow.py snapshot <site-root> | submit")
