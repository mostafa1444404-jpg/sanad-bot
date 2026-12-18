"""البحث في النت.

بيستخدم Tavily لو فيه مفتاح (أدق)، وإلا DuckDuckGo من غير أي مفتاح.
لو الاتنين فشلوا، البوت بيقول للمستخدم إن البحث مش شغال دلوقتي.
"""

from __future__ import annotations

import logging
import urllib.parse
from urllib.parse import quote
from dataclasses import dataclass

import httpx
from bs4 import BeautifulSoup

from config import Settings

log = logging.getLogger("sanad.search")

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")


class SearchError(RuntimeError):
    pass


@dataclass
class Result:
    title: str
    url: str
    snippet: str


async def _tavily(client: httpx.AsyncClient, settings: Settings, query: str) -> list[Result]:
    resp = await client.post(
        "https://api.tavily.com/search",
        json={
            "api_key": settings.tavily_api_key,
            "query": query,
            "max_results": 5,
            "search_depth": "basic",
            "include_answer": False,
        },
    )
    if resp.status_code >= 400:
        raise SearchError(f"tavily {resp.status_code}: {resp.text[:120]}")
    data = resp.json()
    out = []
    for item in data.get("results") or []:
        out.append(Result(
            title=(item.get("title") or "").strip(),
            url=(item.get("url") or "").strip(),
            snippet=(item.get("content") or "").strip()[:400],
        ))
    return out


def _clean_ddg_href(href: str) -> str:
    if href.startswith("//"):
        href = "https:" + href
    if "duckduckgo.com/l/" in href:
        qs = urllib.parse.urlparse(href).query
        target = urllib.parse.parse_qs(qs).get("uddg")
        if target:
            return target[0]
    return href


def _parse_ddg_html(html: str) -> list[Result]:
    soup = BeautifulSoup(html, "html.parser")
    out: list[Result] = []
    for block in soup.select("div.result"):
        link = block.select_one("a.result__a")
        if not link:
            continue
        snippet_el = block.select_one(".result__snippet")
        out.append(Result(
            title=link.get_text(" ", strip=True),
            url=_clean_ddg_href(link.get("href", "")),
            snippet=snippet_el.get_text(" ", strip=True) if snippet_el else "",
        ))
        if len(out) >= 5:
            break
    return out


def _parse_ddg_lite(html: str) -> list[Result]:
    soup = BeautifulSoup(html, "html.parser")
    out: list[Result] = []
    for link in soup.select("a.result-link"):
        snippet = ""
        row = link.find_parent("tr")
        if row is not None:
            nxt = row.find_next_sibling("tr")
            if nxt is not None:
                snippet = nxt.get_text(" ", strip=True)[:400]
        out.append(Result(
            title=link.get_text(" ", strip=True),
            url=_clean_ddg_href(link.get("href", "")),
            snippet=snippet,
        ))
        if len(out) >= 5:
            break
    return out


def _parse_bing(html: str) -> list[Result]:
    soup = BeautifulSoup(html, "html.parser")
    out: list[Result] = []
    for block in soup.select("li.b_algo"):
        link = block.select_one("h2 a")
        if not link or not link.get("href"):
            continue
        para = block.select_one("p")
        out.append(Result(
            title=link.get_text(" ", strip=True),
            url=link["href"],
            snippet=para.get_text(" ", strip=True)[:400] if para else "",
        ))
        if len(out) >= 5:
            break
    return out


def _parse_mojeek(html: str) -> list[Result]:
    soup = BeautifulSoup(html, "html.parser")
    out: list[Result] = []
    for block in soup.select("ul.results-standard li"):
        link = block.select_one("a.title") or block.select_one("h2 a")
        if not link or not link.get("href"):
            continue
        para = block.select_one("p.s") or block.select_one("p")
        out.append(Result(
            title=link.get_text(" ", strip=True),
            url=link["href"],
            snippet=para.get_text(" ", strip=True)[:400] if para else "",
        ))
        if len(out) >= 5:
            break
    return out


def _parse_rss(xml_text: str) -> list[Result]:
    import xml.etree.ElementTree as ET

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []
    out: list[Result] = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        desc = (item.findtext("description") or "").strip()
        if not title or not link:
            continue
        out.append(Result(title=title, url=link, snippet=desc[:400]))
        if len(out) >= 5:
            break
    return out


async def _ddg(client: httpx.AsyncClient, query: str) -> list[Result]:
    headers = {"User-Agent": UA, "Accept-Language": "ar,en;q=0.8"}
    q = quote(query)
    attempts = [
        ("bing-rss", f"https://www.bing.com/search?q={q}&format=rss", None, _parse_rss),
        ("gnews", f"https://news.google.com/rss/search?q={q}&hl=ar&gl=EG&ceid=EG:ar", None, _parse_rss),
        ("mojeek", f"https://www.mojeek.com/search?q={q}", None, _parse_mojeek),
        ("bing", f"https://www.bing.com/search?q={q}", None, _parse_bing),
        ("ddg-html", "https://html.duckduckgo.com/html/", {"q": query, "kl": "wt-wt"}, _parse_ddg_html),
        ("ddg-lite", "https://lite.duckduckgo.com/lite/", {"q": query}, _parse_ddg_lite),
    ]
    last: Exception | None = None
    for name, url, data, parser in attempts:
        try:
            if data is None:
                resp = await client.get(url, headers=headers)
            else:
                resp = await client.post(url, data=data, headers=headers)
            if resp.status_code >= 400:
                last = SearchError(f"{name} {resp.status_code}")
                continue
            results = parser(resp.text)
            if results:
                log.info("search ok via %s (%s نتايج)", name, len(results))
                return results
            last = SearchError(f"{name} مفيش نتايج")
        except (httpx.HTTPError, SearchError) as exc:
            last = exc
            log.warning("search %s failed: %r", name, exc)
    raise SearchError(f"كل محاولات البحث فشلت: {last!r}")


async def web_search(settings: Settings, query: str) -> list[Result]:
    if not settings.enable_search:
        raise SearchError("البحث مقفول")
    timeout = httpx.Timeout(30.0, connect=15.0)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        if settings.tavily_api_key:
            try:
                return await _tavily(client, settings, query)
            except (SearchError, httpx.HTTPError) as exc:
                log.warning("tavily failed: %s", exc)
        return await _ddg(client, query)


def format_for_model(results: list[Result]) -> str:
    if not results:
        return "مفيش نتايج بحث."
    lines = []
    for i, r in enumerate(results, 1):
        lines.append(f"{i}. {r.title}\n   {r.url}\n   {r.snippet}")
    return "\n".join(lines)


def sources_line(results: list[Result]) -> str:
    seen, parts = set(), []
    for r in results:
        domain = urllib.parse.urlparse(r.url).netloc.replace("www.", "")
        if domain and domain not in seen:
            seen.add(domain)
            parts.append(domain)
        if len(parts) >= 3:
            break
    return " • ".join(parts)
