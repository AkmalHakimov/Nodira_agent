"""Bounded ingestion of teacher submissions and public feeds."""
import io
import json
import re
import zipfile
import xml.etree.ElementTree as ET
from urllib.request import urlopen
from urllib.parse import urlparse


def clean(text):
    text = re.sub(r"(?i)\b(?:sk-[\w-]{12,}|\d{6,}:[\w-]{25,}|(?:password|parol|api[_ -]?key|token)\s*[:=]\s*\S+)", "[redacted]", text)
    return text.replace("\x00", "").strip()


def xml(raw):
    if len(raw) > 4_000_000 or b"<!ENTITY" in raw.upper():
        raise ValueError("Unsupported XML")
    return ET.fromstring(raw)


def extract(name, raw):
    if len(raw) > 4_000_000:
        raise ValueError("File too large")
    ext = name.lower().split(".")[-1]
    if ext in {"txt", "md", "py", "csv"}:
        body = raw.decode("utf-8-sig")
    elif ext == "ipynb":
        body = "\n".join("".join(c["source"]) for c in json.loads(raw)["cells"])
    elif ext in {"docx", "pptx"}:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if sum(i.file_size for i in z.infolist()) > 16_000_000:
                raise ValueError("Large archive")
            paths = [p for p in z.namelist() if p == "word/document.xml" or
                     re.fullmatch(r"ppt/slides/slide\d+.xml", p)]
            body = "\n".join(" ".join(n.text or "" for n in xml(z.read(p)).iter()
                                        if n.tag.endswith("}t")) for p in paths)
    elif ext == "pdf":
        from pypdf import PdfReader
        pdf = PdfReader(io.BytesIO(raw))
        body = "\n".join(page.extract_text() or "" for page in pdf.pages[:40])
    else:
        raise ValueError("Unsupported file")
    body = clean(body)
    if not body:
        raise ValueError("Empty document")
    return body[:100_000]


def words(s):
    return set(re.findall(r"\w{3,}", s.casefold()))


def search(room, topic, query):
    terms = words(query)
    hits = []
    for mid, title, body in room.db.execute(
            "SELECT id,title,body FROM material WHERE topic=? ORDER BY id DESC", (topic,)):
        for i in range(0, len(body), 900):
            part = body[i:i+1100]
            hay = (title + " " + part).casefold()
            score = sum(1 for t in terms if t in hay or
                        (t.endswith(("lar", "ni", "ga")) and re.sub("(lar|ni|ga)$", "", t) in hay))
            if score:
                hits.append((score, f"#{mid} {title}\n{part}"))
    return tuple(v for _, v in sorted(hits, key=lambda x: -x[0])[:4])


FEEDS = {
    "ai": "https://rss.arxiv.org/rss/cs.AI",
    "ml": "https://rss.arxiv.org/rss/cs.LG",
    "economics": "https://rss.arxiv.org/rss/econ.GN",
    "math": "https://rss.arxiv.org/rss/math",
    "finance": "https://rss.arxiv.org/rss/q-fin",
    "programming": "https://rss.arxiv.org/rss/cs.PL",
}


def news(feed):
    with urlopen(FEEDS[feed], timeout=12) as stream:
        root = xml(stream.read(4_000_001))
    items = {}
    for node in root.findall(".//item"):
        url = node.findtext("link", "").strip()
        if urlparse(url).hostname != "arxiv.org" or not url.startswith("https://arxiv.org/abs/"):
            continue
        items[url] = clean(node.findtext("title", "") + " " + node.findtext("description", ""))[:600]
        if len(items) >= 8:
            break
    return tuple(f"Preprint {k}\n{v}" for k, v in items.items())
