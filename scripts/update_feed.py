#!/usr/bin/env python3
"""Build a factual jobs feed from public listing pages; avoid copying full article text."""
from html.parser import HTMLParser
from urllib.request import Request, urlopen
from urllib.parse import urljoin, urlparse
from datetime import datetime, timezone
import json, re, time

SOURCE = "https://sarkariresult.com.cm/"
OUT = "auto-updates.json"
MAX_ITEMS = 100
MAX_DETAILS = 80
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; SAI-Computers-Updates/2.0; +https://ankitkaushik253.github.io/scan-to-print/)"}

class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks, self.links = [], []
        self.capture = None
        self.anchor = None
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ("h1","h2","h3","h4","p","li"):
            self.capture = {"tag":tag,"text":""}
        if tag == "a" and attrs.get("href"):
            self.anchor = {"href":attrs["href"],"text":""}
    def handle_data(self, data):
        if self.capture is not None: self.capture["text"] += data
        if self.anchor is not None: self.anchor["text"] += data
    def handle_endtag(self, tag):
        if self.capture is not None and tag == self.capture["tag"]:
            text = clean(self.capture["text"])
            if text: self.blocks.append({"tag":self.capture["tag"],"text":text})
            self.capture = None
        if tag == "a" and self.anchor is not None:
            text = clean(self.anchor["text"])
            href = urljoin(SOURCE, self.anchor["href"])
            if text: self.links.append({"text":text,"url":href})
            self.anchor = None

def clean(s):
    return re.sub(r"\\s+"," ",s or "").strip()

def category_for(title):
    s=title.lower()
    for cat,pat in [
      ("Admit Card",r"admit|hall ticket|exam city|exam date"),
      ("Result",r"result|score.?card|merit list|cut.?off"),
      ("Answer Key",r"answer key|response sheet"),
      ("Admission",r"admission|counselling|entrance"),
      ("Syllabus",r"syllabus|exam pattern"),
      ("Latest Jobs",r"job|vacancy|recruit|online form|apply|apprentice|constable|officer|assistant|teacher|engineer|group [abcdy]|bharti"),
    ]:
        if re.search(pat,s): return cat
    return "Latest Updates"

def fetch(url):
    req=Request(url,headers=HEADERS)
    with urlopen(req,timeout=20) as r:
        return r.read().decode("utf-8","replace")

def facts_from_page(url):
    parser=PageParser()
    parser.feed(fetch(url))
    lines=[]
    for b in parser.blocks:
        t=b["text"]
        if len(t)>320: continue
        if t not in lines: lines.append(t)
    # Keep short, factual snippets only; never copy long article paragraphs.
    patterns=[
      ("Post Date",r"post date|published|updated on"),
      ("Total Posts",r"total post|total vacancy|vacancy details|number of post"),
      ("Apply Start",r"apply start|online apply|application start|registration start"),
      ("Last Date",r"last date|closing date|end date|last date for"),
      ("Exam Date",r"exam date| परीक्षा तिथि"),
      ("Fee",r"application fee|exam fee|fee details"),
      ("Age Limit",r"age limit|minimum age|maximum age"),
      ("Qualification",r"eligibility|educational qualification|qualification"),
      ("Selection",r"selection process|mode of selection"),
      ("Important",r"notification|admit card|answer key|result date"),
    ]
    facts=[]
    used=set()
    for label,pat in patterns:
        matches=[x for x in lines if re.search(pat,x,re.I)]
        if matches:
            # prefer concise lines and avoid entire paragraphs
            val=min(matches,key=len)[:240]
            if val not in used:
                facts.append({"label":label,"value":val})
                used.add(val)
    # Capture relevant official application/notification destinations.
    official=[]
    for a in parser.links:
        host=urlparse(a["url"]).netloc.lower()
        if host and "sarkariresult.com.cm" not in host and not any(x in host for x in ("google.com","youtube.com","whatsapp.com","instagram.com","facebook.com","play.google.com")):
            if any(k in (a["text"]+" "+a["url"]).lower() for k in ("official","apply","notification","short notice","recruit","rrb","ssc","upsc","gov.in")):
                item={"label":a["text"][:70],"url":a["url"]}
                if item not in official: official.append(item)
        if len(official)>=5: break
    return facts,official

def main():
    parser=PageParser()
    parser.feed(fetch(SOURCE))
    seen=set(); items=[]
    for a in parser.links:
        url=a["url"]; title=a["text"]
        host=urlparse(url).netloc.lower()
        if not title or not host.endswith("sarkariresult.com.cm") or url.rstrip("/") == SOURCE.rstrip("/"): continue
        if any(x in title.lower() for x in ("skip to content","view more","home","contact us","privacy policy","disclaimer","more")): continue
        if url in seen: continue
        seen.add(url)
        items.append({"category":category_for(title),"title":title,"url":url,"source":SOURCE})
    items=items[:MAX_ITEMS]
    if not items: raise RuntimeError("No listing links found; preserving previous feed.")
    enriched=[]
    for i,item in enumerate(items):
        if i < MAX_DETAILS:
            try:
                facts,official=facts_from_page(item["url"])
                item["facts"]=facts
                item["officialLinks"]=official
                item["detailChecked"]=True
            except Exception as e:
                item["facts"]=[]
                item["officialLinks"]=[]
                item["detailChecked"]=False
                item["detailError"]=str(e)[:140]
        enriched.append(item)
        time.sleep(0.15)
    data={"source":SOURCE,"updatedAt":datetime.now(timezone.utc).isoformat(),"items":enriched,
          "detailCount":sum(1 for x in enriched if x.get("detailChecked"))}
    with open(OUT,"w",encoding="utf-8") as f:
        json.dump(data,f,ensure_ascii=False,indent=2); f.write("\\n")
    print(f"Saved {len(enriched)} listings; detailed pages checked: {data['detailCount']}")

if __name__=="__main__": main()
