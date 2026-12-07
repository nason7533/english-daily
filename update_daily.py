#!/usr/bin/env python3
"""Fetch one new learning-friendly news story and prepare a bilingual lesson."""
from __future__ import annotations

import html
import json
import random
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
DATA = ROOT
CURRENT = DATA / "current.json"
SEEN = DATA / "seen.json"
SOURCES = [
    {
        "name": "VOA Learning English · As It Is",
        "feed": "https://learningenglish.voanews.com/api/zkm-ql-vomx-tpej-rqi",
        "hosts": ("learningenglish.voanews.com",),
        "kind": "full-article",
    },
    {
        "name": "BBC News · World",
        "feed": "https://feeds.bbci.co.uk/news/world/rss.xml",
        "hosts": ("bbc.com", "bbc.co.uk"),
        "kind": "rss-summary",
    },
]
TZ = ZoneInfo("Asia/Taipei")
MAX_TRANSLATION_CHARS = 4000  # Keep room below MyMemory's anonymous daily limit.
HEADERS = {"User-Agent": "EnglishDailyReader/1.0 (personal learning project)"}
SKIP_WORDS = set("about after again against almost also among another around because before being below between could during every first from further have having into itself more most other our out over same should some such than their there these they thing through under until very what when where which while with would your".split())


def get(url: str, timeout: int = 30) -> bytes:
    request = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


class StoryParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.in_body = False
        self.body_depth = 0
        self.in_paragraph = False
        self.parts: list[str] = []
        self.paragraph: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        if tag == "div" and not self.in_body and ("content__body" in classes or "wsw" in classes or "article__text" in classes):
            self.in_body = True
            self.body_depth = 1
        elif tag == "div" and self.in_body:
            self.body_depth += 1
        if self.in_body and tag == "p":
            self.in_paragraph = True
            self.paragraph = []

    def handle_endtag(self, tag: str) -> None:
        if self.in_body and tag == "p" and self.in_paragraph:
            value = clean_text(" ".join(self.paragraph))
            if value:
                self.parts.append(value)
            self.in_paragraph = False
            self.paragraph = []
        elif tag == "div" and self.in_body:
            self.body_depth -= 1
            if self.body_depth <= 0:
                self.in_body = False

    def handle_data(self, data: str) -> None:
        if self.in_body and self.in_paragraph:
            self.paragraph.append(data)


def clean_text(value: str) -> str:
    value = html.unescape(value)
    return re.sub(r"\s+", " ", value).strip()


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def rss_items(source: dict[str, str]) -> list[dict[str, str]]:
    root = ET.fromstring(get(source["feed"]))
    items = []
    for item in root.findall(".//item"):
        def val(name: str) -> str:
            node = item.find(name)
            return clean_text("" if node is None else " ".join(node.itertext()))
        link = val("link")
        hostname = urllib.parse.urlparse(link).hostname or ""
        if link.startswith("https://") and any(hostname == host or hostname.endswith("." + host) for host in source["hosts"]):
            items.append({"title": val("title"), "link": link, "summary": val("description"), "published": val("pubDate"), "source": source["name"], "kind": source["kind"]})
    return items


def story_paragraphs(url: str) -> list[str]:
    parser = StoryParser()
    parser.feed(get(url).decode("utf-8", errors="replace"))
    paras = [p for p in parser.parts if len(p) > 35]
    # Remove audio player instructions and syndicated wire-service stories.
    return [p for p in paras if not p.lower().startswith(("listen to the story", "listen to this story"))]


def translate(text: str) -> str:
    query = urllib.parse.urlencode({"q": text, "langpair": "en|zh-TW"})
    for attempt in range(3):
        try:
            payload = json.loads(get("https://api.mymemory.translated.net/get?" + query, timeout=25))
            translated = clean_text(payload.get("responseData", {}).get("translatedText", ""))
            if payload.get("responseStatus") == 200 and translated:
                return translated
            raise RuntimeError("MyMemory did not return a translation")
        except (urllib.error.URLError, TimeoutError, RuntimeError, json.JSONDecodeError):
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)
    raise RuntimeError("Translation failed")


def translate_paragraph(text: str) -> str:
    # Keep requests short and split only at sentence boundaries where possible.
    sentences = re.split(r"(?<=[.!?])\s+", text)
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        while len(sentence) > 250:
            if current:
                chunks.append(current)
                current = ""
            chunks.append(sentence[:250])
            sentence = sentence[250:]
        if current and len(current) + len(sentence) + 1 > 250:
            chunks.append(current)
            current = sentence
        else:
            current = (current + " " + sentence).strip()
    if current:
        chunks.append(current)
    return " ".join(translate(chunk) for chunk in chunks)


def vocabulary(paragraphs: list[str]) -> list[dict[str, str]]:
    text = " ".join(paragraphs)
    counts: dict[str, int] = {}
    for token in re.findall(r"\b[a-zA-Z][a-zA-Z'-]{4,}\b", text):
        word = token.lower().strip("'-")
        if len(word) >= 6 and word not in SKIP_WORDS and not token[0].isupper():
            counts[word] = counts.get(word, 0) + 1
    candidates = sorted(counts, key=lambda word: (counts[word], -len(word), word))[:5]
    result = []
    for word in candidates:
        sentence = next((p for p in paragraphs if re.search(rf"\b{re.escape(word)}\b", p, re.I)), "")
        example = next((s.strip() for s in re.split(r"(?<=[.!?])\s+", sentence) if re.search(rf"\b{re.escape(word)}\b", s, re.I)), sentence)
        result.append({"word": word, "meaning": translate(word), "example": example})
    return result


def quiz(words: list[dict[str, str]], title: str) -> list[dict]:
    questions = []
    for i, word in enumerate(words[:3]):
        distractors = list(dict.fromkeys(w["meaning"] for j, w in enumerate(words) if j != i and w["meaning"] != word["meaning"]))
        options = [word["meaning"], *distractors[:2]]
        while len(options) < 3:
            options.append("不在文章單字中")
        random.Random(title + word["word"]).shuffle(options)
        answer = options.index(word["meaning"])
        questions.append({"question": f"在文章中，‘{word['word']}’ 最接近哪個意思？", "options": options, "answer": answer})
    return questions


def main() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    today = datetime.now(TZ).date().isoformat()
    seen = read_json(SEEN, [])
    current = read_json(CURRENT, {})
    if current.get("status") == "published" and current.get("checkedOn") == today:
        return

    # Alternate the first source daily so the site does not stay on one publisher
    # while that feed continues to publish new stories.
    ordered_sources = SOURCES if datetime.now(TZ).timetuple().tm_yday % 2 == 0 else list(reversed(SOURCES))
    candidates = [item for source in ordered_sources for item in rss_items(source)]
    chosen = None
    body: list[str] = []
    for item in candidates:
        if item["link"] in seen:
            continue
        # BBC RSS provides a short news summary; link readers to BBC for the full story.
        paragraphs = story_paragraphs(item["link"]) if item["kind"] == "full-article" else [item["summary"]]
        paragraphs = [p for p in paragraphs if len(p) > 35]
        if not paragraphs:
            continue
        full_text = " ".join(paragraphs)
        lower = full_text.lower()
        if any(wire in lower for wire in ("reuters contributed", "the associated press", "associated press contributed", "afp contributed")):
            continue
        estimated_usage = len(full_text) + len(item["title"]) + min(420, len(item["summary"])) + 100
        if estimated_usage > MAX_TRANSLATION_CHARS:
            continue
        chosen, body = item, paragraphs
        break

    if not chosen:
        CURRENT.write_text(json.dumps({"status": "no-new", "checkedOn": today}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("No unseen article available; keeping the page free of repeat stories.")
        return

    try:
        title_zh = translate(chosen["title"])
        summary = chosen["summary"]
        translated_summary = translate(summary[:420]) if summary else ""
        bilingual = [{"en": p, "zh": translate_paragraph(p)} for p in body]
        words = vocabulary(body)
    except Exception as error:
        CURRENT.write_text(json.dumps({"status": "no-new", "checkedOn": today, "reason": "translation-unavailable"}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Translation unavailable; the article was not repeated: {type(error).__name__}")
        return
    article = {
        "status": "published", "checkedOn": today, "title": chosen["title"], "titleZh": title_zh,
        "summary": summary, "summaryZh": translated_summary, "url": chosen["link"],
        "published": chosen["published"], "source": chosen["source"], "contentType": chosen["kind"],
        "paragraphs": bilingual, "words": words, "questions": quiz(words, chosen["title"]),
    }
    CURRENT.write_text(json.dumps(article, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    seen = [chosen["link"], *[url for url in seen if url != chosen["link"]]][:365]
    SEEN.write_text(json.dumps(seen, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Prepared a new story: {chosen['title']}")


if __name__ == "__main__":
    main()
