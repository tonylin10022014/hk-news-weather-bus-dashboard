import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime

HKT = timezone(timedelta(hours=8))

FEEDS = [
    ("港聞綜合", "星島頭條", "https://news.google.com/rss/search?q=site:stheadline.com+when:1d&hl=zh-HK&gl=HK&ceid=HK:zh-Hant"),
    ("港聞綜合", "香港01", "https://news.google.com/rss/search?q=site:hk01.com+when:1d&hl=zh-HK&gl=HK&ceid=HK:zh-Hant"),
    ("港聞綜合", "香港電台 RTHK", "https://rthk.hk/rthk/news/rss/c_expressnews_clocal.xml"),
    ("港聞綜合", "電視/電台焦點", "https://news.google.com/rss?hl=zh-HK&gl=HK&ceid=HK:zh-Hant"),
    ("生活資訊", "U Lifestyle", "https://news.google.com/rss/search?q=site:ulifestyle.com.hk+when:2d&hl=zh-HK&gl=HK&ceid=HK:zh-Hant"),
    ("財經經濟", "經濟日報 HKET", "https://news.google.com/rss/search?q=site:hket.com+when:1d&hl=zh-HK&gl=HK&ceid=HK:zh-Hant"),
    ("財經經濟", "信報 HKEJ", "https://news.google.com/rss/search?q=site:hkej.com+when:1d&hl=zh-HK&gl=HK&ceid=HK:zh-Hant"),
    ("財經經濟", "AASTOCKS/財經", "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=zh-HK&gl=HK&ceid=HK:zh-Hant"),
    ("AI 重大新聞", "TechCrunch AI", "https://techcrunch.com/category/artificial-intelligence/feed/"),
    ("AI 重大新聞", "The Verge AI", "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml"),
    ("AI 重大新聞", "AI 全球焦點", "https://news.google.com/rss/search?q=(OpenAI+OR+Anthropic+OR+Gemini+OR+DeepSeek+OR+NVIDIA)+when:2d&hl=en-US&gl=US&ceid=US:en"),
]

DEFAULT_THREADS_KEYWORDS = ["eClass", "香港", "突發", "停課", "AI"]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"
}


def format_pub_date(pub_str: str) -> str:
    if not pub_str:
        return datetime.now(HKT).strftime("%Y-%m-%d %H:%M")
    try:
        dt = parsedate_to_datetime(pub_str)
        return dt.astimezone(HKT).strftime("%Y-%m-%d %H:%M")
    except Exception:
        try:
            dt = datetime.fromisoformat(pub_str.replace("Z", "+00:00"))
            return dt.astimezone(HKT).strftime("%Y-%m-%d %H:%M")
        except Exception:
            return pub_str[:16].replace("T", " ")


def fetch_rss(cat: str, src: str, url: str, limit: int = 15) -> list[dict]:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=15) as resp:
        xml_bytes = resp.read()

    root = ET.fromstring(xml_bytes)
    out = []

    rss_nodes = root.findall(".//item")
    if rss_nodes:
        for item in rss_nodes[:limit]:
            raw_title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub_date = item.findtext("pubDate") or ""
            if not raw_title or not link:
                continue

            display_src = src
            if " - " in raw_title:
                parts = raw_title.rsplit(" - ", 1)
                raw_title = parts[0].strip()
                if src in ("電視/電台焦點", "AASTOCKS/財經", "AI 全球焦點"):
                    display_src = f"{src.split('/')[0]} ({parts[1].strip()})"

            raw_title = re.sub(r"\s*[-|]\s*Threads\s*$", "", raw_title, flags=re.IGNORECASE).strip()
            out.append({
                "pubTime": format_pub_date(pub_date),
                "cat": cat,
                "src": display_src,
                "title": raw_title,
                "link": link,
            })
        return out

    ns = {"atom": "http://www.w3.org/2005/Atom"}
    for entry in root.findall(".//atom:entry", ns)[:limit]:
        raw_title = (entry.findtext("atom:title", default="", namespaces=ns) or "").strip()
        link_el = entry.find("atom:link", ns)
        link = link_el.attrib.get("href", "").strip() if link_el is not None else ""
        pub_date = (
            entry.findtext("atom:published", default="", namespaces=ns)
            or entry.findtext("atom:updated", default="", namespaces=ns)
        )
        if not raw_title or not link:
            continue
        out.append({
            "pubTime": format_pub_date(pub_date),
            "cat": cat,
            "src": src,
            "title": raw_title,
            "link": link,
        })
    return out


def main():
    all_items = []
    for cat, src, url in FEEDS:
        try:
            all_items.extend(fetch_rss(cat, src, url, limit=15))
        except Exception as e:
            print(f"Warn [{src}]: {e}")

    for kw in DEFAULT_THREADS_KEYWORDS:
        q = urllib.parse.quote(f'(site:threads.net OR site:threads.com) "{kw}" when:3d')
        t_url = f"https://news.google.com/rss/search?q={q}&hl=zh-HK&gl=HK&ceid=HK:zh-Hant"
        try:
            all_items.extend(fetch_rss("Threads 社群熱話", f"Threads (#{kw})", t_url, limit=10))
        except Exception as e:
            print(f"Warn [Threads {kw}]: {e}")

    seen = set()
    deduped = []
    for it in all_items:
        key = f"{it['src']}|{it['title']}"
        if key not in seen:
            seen.add(key)
            deduped.append(it)

    deduped.sort(key=lambda x: x["pubTime"], reverse=True)

    payload = {
        "updated_at": datetime.now(HKT).strftime("%Y-%m-%d %H:%M:%S HKT"),
        "count": len(deduped),
        "articles": deduped,
    }
    with open("news_data.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"Saved {len(deduped)} articles to news_data.json")


if __name__ == "__main__":
    main()
