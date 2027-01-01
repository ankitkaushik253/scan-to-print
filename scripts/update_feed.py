#!/usr/bin/env python3
"""Refresh SAI public jobs feed from public SarkariResult category and detail pages."""
from html.parser import HTMLParser
from urllib.request import Request, urlopen
from urllib.parse import urljoin, urlparse
from datetime import datetime, timezone
import json, re, time

SOURCE = "https://sarkariresult.com.cm/"
OUT = "auto-updates.json"
MAX_ITEMS = 500
MAX_DETAILS = 90
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; SAI-Computers-Updates/3.0)"}
# These are the source site's actual public category archive paths.
# The crawler also visits archive pagination so older active notices are not missed.
CATEGORY_PAGES = [
    ("Latest Jobs", "latest-jobs"),
    ("Admit Card", "admit-card"),
    ("Result", "result"),
    ("Answer Key", "answer-key"),
    ("Admission", "admission"),
    ("Syllabus", "syllabus"),
]
MAX_CATEGORY_PAGES = 12
class Parser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links=[]
        self.blocks=[]
        self.anchor=None
        self.stack=[]
    def handle_starttag(self, tag, attrs):
        attrs=dict(attrs)
        if tag=="a" and attrs.get("href"):
            self.anchor={"href":attrs["href"],"text":""}
        if tag in ("h1","h2","h3","h4","p","li","td","th"):
            self.stack.append({"tag":tag,"text":""})
    def handle_data(self,data):
        for item in self.stack: item["text"]+=data
        if self.anchor is not None: self.anchor["text"]+=data
    def handle_endtag(self,tag):
        if self.anchor is not None and tag=="a":
            label=clean(self.anchor["text"])
            url=urljoin(SOURCE,self.anchor["href"])
            if label: self.links.append({"title":label,"url":url})
            self.anchor=None
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i]["tag"]==tag:
                item=self.stack.pop(i)
                value=clean(item["text"])
                if value and len(value)<=500: self.blocks.append(value)
                break

def clean(s):
    return re.sub(r"\s+"," ",s or "").strip()

def fetch(url):
    req=Request(url,headers=HEADERS)
    with urlopen(req,timeout=25) as response:
        return response.read().decode("utf-8","replace")

def category_for(title,url,default="Latest Updates"):
    # Never classify from the hostname: "sarkariresult.com.cm" contains "result".
    path=urlparse(url).path.lower()
    text=(title+" "+path).lower()
    rules=[
      ("Answer Key",r"answer[\s_-]?key|response[\s_-]?sheet"),
      ("Admit Card",r"admit[\s_-]?card|hall[\s_-]?ticket|exam[\s_-]?city|call[\s_-]?letter"),
      ("Exam Date",r"exam[\s_-]?date|exam[\s_-]?schedule|time[\s_-]?table| परीक्षा तिथि"),
      ("Result",r"result|score[\s_-]?card|merit[\s_-]?list|cut[\s_-]?off"),
      ("Syllabus",r"syllabus|exam[\s_-]?pattern"),
      ("Admission",r"admission|counselling|entrance|jeecup|deled"),
      ("Scholarship",r"scholarship| छात्रवृत्ति"),
      ("Government Schemes",r"yojana|scheme|benefit|pension|आवास योजना"),
      ("Latest Jobs",r"job|vacancy|recruit|online[\s_-]?form|apply|apprentice|constable|officer|assistant|teacher|engineer|group[\s_-]?[abcdy]|bharti"),
      ("Important Updates",r"important[\s_-]?update|notice|notification|correction|extension|revised|postpon|cancel|reschedul|document[\s_-]?upload|document[\s_-]?verification|certificate|objection|representation|short[\s_-]?notice|public[\s_-]?notice|press[\s_-]?release|new[\s_-]?rule|guideline|instruction|amendment|addendum|corrigendum"),
    ]
    for cat,pattern in rules:
        if re.search(pattern,text): return cat
    return default

def detail_for(url):
    parser=Parser(); parser.feed(fetch(url))
    text_lines=[]
    for line in parser.blocks:
        if len(line)>260: continue
        if line not in text_lines: text_lines.append(line)
    # Only show concise lines that appear to contain the named field.
    fields=[
      ("Post Date",r"^post date\s*[:\-]"),
      ("Total Posts",r"total posts?|total vacancies|number of posts?"),
      ("Apply Start",r"apply (?:online )?start|online apply start|registration start"),
      ("Last Date",r"last date|closing date|fee payment last date"),
      ("Exam Date",r"exam date| परीक्षा तिथि"),
      ("Application Fee",r"application fee|exam fee"),
      ("Age Limit",r"age limit|minimum age|maximum age"),
      ("Qualification",r"educational qualification|qualification|eligibility"),
      ("Selection Process",r"selection process|mode of selection"),
    ]
    facts=[]
    for label,pattern in fields:
        matches=[line for line in text_lines if re.search(pattern,line,re.I)]
        if matches:
            # Avoid generic FAQ questions and choose a compact factual line.
            matches=[x for x in matches if not re.match(r"question\s*:",x,re.I)]
            if matches:
                value=min(matches,key=len)
                facts.append({"label":label,"value":value[:220]})
    official=[]
    for link in parser.links:
        host=urlparse(link["url"]).netloc.lower()
        if not host or host.endswith("sarkariresult.com.cm"): continue
        if any(x in host for x in ("facebook.com","instagram.com","youtube.com","whatsapp.com","google.com")): continue
        label=link["title"][:80]
        if any(k in (label+" "+link["url"]).lower() for k in ("official","apply","notification","download","gov.in","rrb","ssc","upsc","recruit","click here")):
            if not any(x["url"]==link["url"] for x in official):
                official.append({"label":label or "Official link","url":link["url"]})
        if len(official)>=8: break
    return facts,official

def main():
    found=[]; seen={}; archive_assigned=set()
    def add(link,category):
        url=link["url"]; title=link["title"]
        host=urlparse(url).netloc.lower()
        if not title or not host.endswith("sarkariresult.com.cm"): return
        if url.rstrip("/") in {SOURCE.rstrip("/"),"https://sarkariresult.com.cm/latest-jobs","https://sarkariresult.com.cm/admit-card","https://sarkariresult.com.cm/result","https://sarkariresult.com.cm/answer-key","https://sarkariresult.com.cm/admission","https://sarkariresult.com.cm/syllabus"}: return
        if len(title)<5 or title.lower() in ("home","more","view all","view more","read more","click here","skip to content","contact us","privacy policy","disclaimer","about us"): return
        if urlparse(url).path.rstrip("/") in ("","/contact","/privacy-policy","/disclaimer","/about","/latest-jobs","/admit-card","/result","/answer-key","/admission","/syllabus","/exam-date","/scholarship","/government-scheme","/important-updates"): return
        if url in seen:
            # If the homepage first exposed this item as a generic update,
            # use the dedicated category archive as the stronger classification.
            if category != "Latest Updates" and url not in archive_assigned:
                found[seen[url]]["category"] = category
                archive_assigned.add(url)
            return
        seen[url] = len(found)
        if category != "Latest Updates":
            archive_assigned.add(url)
        found.append({"category":category_for(title,url,category),"title":title,"url":url,"source":SOURCE})
    home=Parser(); home.feed(fetch(SOURCE))
    for link in home.links: add(link,category_for(link["title"],link["url"],"Important Updates"))
    for category,slug in CATEGORY_PAGES:
        empty_pages = 0
        for page in range(1,MAX_CATEGORY_PAGES+1):
            page_path = f"{slug}/" if page == 1 else f"{slug}/page/{page}/"
            page_url = urljoin(SOURCE,page_path)
            try:
                parser=Parser(); parser.feed(fetch(page_url))
                before = len(found)
                for link in parser.links: add(link,category)
                added = len(found)-before
                print(f"Scanned {category} page {page}: {added} new links")
                empty_pages = empty_pages + 1 if added == 0 else 0
                # A single archive can repeat links from the home page; allow
                # another page before deciding that pagination has ended.
                if empty_pages >= 2 and page > 1:
                    break
            except Exception as exc:
                print("Category page skipped:",page_url,str(exc)[:120])
                if page > 1:
                    break
    if not found: raise RuntimeError("No post links found; keeping previous feed.")
    found=found[:MAX_ITEMS]
    enriched=[]
    for i,item in enumerate(found):
        if i<MAX_DETAILS:
            try:
                item["facts"],item["officialLinks"]=detail_for(item["url"])
                item["detailChecked"]=True
            except Exception as exc:
                item["facts"]=[]; item["officialLinks"]=[]; item["detailChecked"]=False
                item["detailError"]=str(exc)[:120]
        else:
            item["facts"]=[]; item["officialLinks"]=[]; item["detailChecked"]=False
        enriched.append(item)
        if i<MAX_DETAILS: time.sleep(.08)
    payload={"source":SOURCE,"updatedAt":datetime.now(timezone.utc).isoformat(),
             "items":enriched,"detailCount":sum(1 for x in enriched if x.get("detailChecked"))}
    with open(OUT,"w",encoding="utf-8") as output:
        json.dump(payload,output,ensure_ascii=False,indent=2); output.write("\n")
    print(f"Saved {len(enriched)} posts; detailed pages checked: {payload['detailCount']}")

if __name__=="__main__": main()
