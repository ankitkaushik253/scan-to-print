#!/usr/bin/env python3
"""Fetch public listing titles/links only; do not copy article text or images."""
from html.parser import HTMLParser
from urllib.request import Request, urlopen
from urllib.parse import urljoin, urlparse
from datetime import datetime, timezone
import json, os, re

SOURCE = "https://sarkariresult.com.cm/"
OUT = "auto-updates.json"
MAX_ITEMS = 180

class ListingParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.heading = ""
        self.in_heading = False
        self.anchor = None
        self.items = []
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ("h1", "h2", "h3", "h4"):
            self.in_heading = True
            self.heading = ""
        if tag == "a" and attrs.get("href"):
            self.anchor = {"href": attrs["href"], "text": ""}
    def handle_data(self, data):
        if self.in_heading:
            self.heading += data
        if self.anchor is not None:
            self.anchor["text"] += data
    def handle_endtag(self, tag):
        if tag in ("h1", "h2", "h3", "h4"):
            self.in_heading = False
        if tag == "a" and self.anchor is not None:
            text = re.sub(r"\\s+", " ", self.anchor["text"]).strip()
            href = urljoin(SOURCE, self.anchor["href"])
            host = urlparse(href).netloc.lower()
            if text and host.endswith("sarkariresult.com.cm") and text.lower() not in ("home", "view more", "contact us", "privacy policy", "disclaimer"):
                self.items.append((self.heading.strip(), text, href))
            self.anchor = None

def category_for(heading, title):
    s = (heading + " " + title).lower()
    rules = [
        ("Admit Card", r"admit|hall ticket|exam city|exam date|skill test|city intimation"),
        ("Result", r"result|score card|scorecard|merit list|cut.?off|marks"),
        ("Answer Key", r"answer key|response sheet"),
        ("Admission", r"admission|counselling|counseling|entrance|scholarship"),
        ("Syllabus", r"syllabus|exam pattern"),
        ("Scheme", r"yojana|scheme|certificate|aadhar|aadhaar|pan card|voter id"),
        ("Latest Jobs", r"job|vacancy|recruit|online form|apply|apprentice|constable|officer|assistant|teacher|engineer|group [abcdy]|bharti"),
    ]
    for cat, pattern in rules:
        if re.search(pattern, s):
            return cat
    h = heading.lower()
    if "result" in h: return "Result"
    if "admit" in h: return "Admit Card"
    if "answer" in h: return "Answer Key"
    if "admission" in h: return "Admission"
    if "syllabus" in h: return "Syllabus"
    if "job" in h or "vacancy" in h: return "Latest Jobs"
    return "Latest Updates"

def main():
    req = Request(SOURCE, headers={"User-Agent": "SAI-Computers-Updates/1.0 (public listing index; contact: saicomputers.btp@gmail.com)"})
    with urlopen(req, timeout=30) as response:
        html = response.read().decode("utf-8", "replace")
    parser = ListingParser()
    parser.feed(html)
    seen, items = set(), []
    for heading, title, url in parser.items:
        if url in seen: continue
        seen.add(url)
        items.append({"category": category_for(heading, title), "title": title, "url": url, "source": SOURCE})
    items = items[:MAX_ITEMS]
    if not items:
        raise RuntimeError("No listing links found; keeping the previous feed unchanged.")
    data = {"source": SOURCE, "updatedAt": datetime.now(timezone.utc).isoformat(), "items": items}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\\n")
    print(f"Saved {len(items)} listing links to {OUT}")

if __name__ == "__main__":
    main()
