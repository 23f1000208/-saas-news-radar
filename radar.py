"""Local SaaS news ranking and extractive summarization."""
import argparse
import csv
import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, parse_qsl, urlencode

STOP = set("a an and are as at be by for from has in into is it of on or that the to was will with its this their new today".split())
TOPICS = {"saas", "b2b", "crm", "cloud", "subscription", "enterprise software",
          "business software", "developer tools", "software as a service", "hr software"}
EVENTS = {"launch", "release", "acquire", "acquisition", "raise", "funding",
          "pricing", "ipo", "merger", "outage", "breach", "announce", "integration",
          "partnership", "unveil", "introduce", "cut", "increase"}
ALIASES = {}
for group in ("launch launches launched launching releases released release unveils unveiled unveil introduces introduced introduce",
              "acquire acquires acquired acquisition buys bought buy takeover",
              "raise raises raised funding secures secured",
              "announce announces announced", "cut cuts reduced", "increase increases increased",
              "pricing prices price", "subscription subscriptions", "integration integrations"):
    for term in group.split():
        ALIASES[term] = group.split()[0]


def tokens(text):
    text = re.sub(r'\b(\d+)\s*million\b', r'\1m', text.lower())
    return [ALIASES.get(w, w) for w in re.findall(r'\w+', text) if w not in STOP]


def similarity(a, b):
    return len(a & b) / math.sqrt(len(a) * len(b)) if a and b else 0


def summarize(body, title):
    # TextRank on a weighted sentence graph, bounded for long documents.
    sentences = list(dict.fromkeys(re.split(r'(?<=[.!?])\s+|\n+', body.strip())))[:100]
    if not body.strip():
        return None
    words = [set(tokens(s)) for s in sentences]
    n = len(words)
    graph = [[similarity(a,b) if i != j else 0 for j,b in enumerate(words)]
             for i,a in enumerate(words)]
    totals = list(map(sum, graph))
    ranks = [1/n] * n
    for _ in range(25):
        base = (0.15 + 0.85 * sum(r for r,t in zip(ranks,totals) if not t)) / n
        ranks = [base + 0.85 * sum(ranks[j]*row[j]/totals[j] for j in range(n) if totals[j])
                 for row in graph]
    headline = set(tokens(title))
    chosen = []
    for i in sorted(range(n), key=lambda i: ranks[i]*(1+similarity(words[i],headline)), reverse=True):
        if words[i] and all(similarity(words[i], words[j]) < .85 for j in chosen):
            chosen.append(i)
        if len(chosen) == 2:
            break
    return " ".join(sentences[i] for i in sorted(chosen)) or None


def canonical(url):
    if not url:
        return None
    parts = urlsplit(url)
    if parts.scheme not in ('http','https') or not parts.hostname:
        raise ValueError("invalid article URL")
    query = sorted((k,v) for k,v in parse_qsl(parts.query,keep_blank_values=True)
                   if not k.lower().startswith('utm_') and k.lower() not in ('fbclid','gclid'))
    return (parts.netloc.lower().removeprefix('www.'), parts.path.rstrip('/'), urlencode(query))


def timestamp(value):
    if not value:
        return None
    d = datetime.fromisoformat(value)
    return d.astimezone(timezone.utc) if d.tzinfo else d.replace(tzinfo=timezone.utc)


def prepare(row, now):
    if not isinstance(row,dict):
        raise ValueError("expected article object")
    def field(*keys):
        for k in keys:
            v = row.get(k)
            if isinstance(v,str) and v.strip():
                return v.strip()
        return ""
    title = field("title","headline")
    if not title or not tokens(title):
        raise ValueError("missing usable title")
    body = field("content","body","text","description","summary")
    url = field("url","link")
    key = canonical(url)
    date = field("published_at","published","date")
    when = timestamp(date)
    headline = set(tokens(title))
    def matches(text):
        normalized = " " + " ".join(tokens(text)) + " "
        return {t for t in TOPICS if " "+t+" " in normalized}
    topics = matches(title) | matches(body[:1500])
    if not topics or (topics <= {"cloud","subscription"} and not re.search(r"\b(software|platform|infrastructure|computing|database|api|enterprise)\b", title+" "+body[:1500], re.I)):
        raise ValueError("no SaaS topic")
    if re.search(r'\b(sponsored|advertorial|coupon code|promo code|job opening|we are hiring)\b',title,re.I):
        raise ValueError("promotion or recruitment")
    events = headline & EVENTS
    age = (now-when).total_seconds()/86400 if when else None
    points = dict(topic=35, headline=15 if matches(title) else 0,
                  breadth=min(10,5*(len(topics)-1)), event=20 if events else 0,
                  freshness=round(20*2**(-age/7)) if age is not None and age>=0 else 0)
    result = dict(title=title,url=url,source=field("source"),published_at=date,
                  score=sum(points.values()),points=points,topics=sorted(topics),duplicates=[])
    return result, key, headline, when, body


def duplicate(a,b):
    if a[1] and a[1] == b[1]:
        return "same URL"
    if a[3] and b[3] and abs((a[3]-b[3]).total_seconds()) > 7*86400:
        return None
    x,y = a[2],b[2]
    if {w for w in x if w[0].isdigit()} != {w for w in y if w[0].isdigit()}:
        return None
    if x == y:
        return "matching headline"
    # Require a shared distinctive word beyond generic topic/event vocabulary.
    if (x & y) - TOPICS - EVENTS and similarity(x,y) >= .78:
        return "similar headline"


def run(rows, now=None):
    now = now or datetime.now(timezone.utc)
    candidates, kept, rejected = [], [], []
    for i,row in enumerate(rows,1):
        try:
            candidates.append(prepare(row,now))
        except ValueError as error:
            rejected.append(dict(record=i,reason=str(error)))
    bodies = {}
    for item in sorted(candidates,key=lambda a:(-a[0]["score"],-len(a[4]))):
        article = item[0]
        for leader in kept:
            reason = duplicate(leader,item)
            if reason:
                if not bodies[id(leader)] and item[4]:
                    bodies[id(leader)] = item[4]
                    leader[0]["summary_source"] = article["url"] or article["title"]
                leader[0]["duplicates"].append({k:article[k] for k in ("title","url","source")} | {"reason":reason})
                break
        else:
            kept.append(item)
            bodies[id(item)] = item[4]
    for leader in kept:
        article, body = leader[0], bodies[id(leader)]
        article["summary"] = summarize(body,article["title"])
    return dict(counts=dict(input=len(rows),filtered=len(rejected),duplicates=len(candidates)-len(kept),
                            stories=len(kept)),stories=[a[0] for a in kept],filtered=rejected)


def read(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        if path.suffix.lower()==".csv":
            return list(csv.DictReader(f))
        data = json.load(f)
        if isinstance(data,dict):
            data = data.get("articles")
        if not isinstance(data,list):
            raise ValueError("expected JSON array or articles array")
        return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input",type=Path)
    parser.add_argument("--as-of",type=timestamp)
    parser.add_argument("-o","--output",type=Path)
    args = parser.parse_args()
    try:
        if args.output and args.input.resolve()==args.output.resolve():
            parser.error("choose an output different from input")
        report = run(read(args.input),args.as_of)
        data = json.dumps(report,indent=2,ensure_ascii=False)
        if args.output:
            args.output.write_text(data,encoding="utf-8")
            print(report["counts"])
        else:
            print(data)
    except (OSError,ValueError) as error:
        parser.error(str(error))


