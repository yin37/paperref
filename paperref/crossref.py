"""Crossref DOI 题录核验（联网，仅在 --crossref 时调用）。"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Dict, Optional

from . import __version__

API_URL = "https://api.crossref.org/works/"
_WORD_RE = re.compile(r"[a-z0-9]+")
_YEAR_RE = re.compile(r"(?:19|20)\d{2}")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")


@dataclass
class CrossrefMeta:
    doi: str
    title: str = ""
    container: str = ""
    year: str = ""
    volume: str = ""
    issue: str = ""
    page: str = ""


def _meta_from_message(doi: str, msg: Dict[str, Any]) -> CrossrefMeta:
    title = (msg.get("title") or [""])[0] or ""
    container = (msg.get("container-title") or [""])[0] or ""
    year = ""
    for key in ("issued", "published-print", "published-online", "created"):
        node = msg.get(key)
        if isinstance(node, dict):
            parts = node.get("date-parts") or []
            if parts and parts[0] and parts[0][0]:
                year = str(parts[0][0])
                break
    return CrossrefMeta(
        doi=doi,
        title=str(title),
        container=str(container),
        year=year,
        volume=str(msg.get("volume") or ""),
        issue=str(msg.get("issue") or ""),
        page=str(msg.get("page") or ""),
    )


def fetch(doi: str, mailto: Optional[str] = None, timeout: float = 20.0, retries: int = 1) -> CrossrefMeta:
    """按 DOI 向 Crossref 查询一条题录。失败时抛出异常。"""
    url = API_URL + urllib.parse.quote(doi, safe="")
    if mailto:
        url += "?mailto=" + urllib.parse.quote(mailto)
    ua = f"paperref/{__version__}"
    if mailto:
        ua += f" (mailto:{mailto})"
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept": "application/json"})

    last_err: Optional[Exception] = None
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return _meta_from_message(doi, data["message"])
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise LookupError(f"Crossref 查不到这个 DOI: {doi}") from None
            last_err = e
        except Exception as e:  # noqa: BLE001 - 把网络错误统一报给上层
            last_err = e
        if attempt < retries:
            time.sleep(1.0 + attempt)
    raise RuntimeError(f"Crossref 查询失败（{doi}）: {last_err}")


def _norm_spaces(s: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", s.lower()).strip()


def compare(ref_text: str, meta: CrossrefMeta) -> Dict[str, Any]:
    """把一条文献原文与 Crossref 元数据做宽松比对。

    返回 {title_ok, year_ok, title_hit, volume_ok, page_ok, note}。
    None 表示缺信息或不可比（不算失败）。
    """
    out: Dict[str, Any] = {
        "title_ok": None,
        "year_ok": None,
        "title_hit": "",
        "volume_ok": None,
        "page_ok": None,
        "note": "",
    }
    ref_norm = _norm_spaces(ref_text)

    if meta.title:
        t_norm = _norm_spaces(meta.title)
        # 例：中文期刊的 Crossref 只有英文译名，与中文文献题名不可比
        if _CJK_RE.search(ref_norm) and not _CJK_RE.search(t_norm):
            out["note"] = "题名是英文译名，无法比对"
        else:
            ref_compact = ref_norm.replace(" ", "")
            t_compact = t_norm.replace(" ", "")
            if len(t_compact) >= 6 and t_compact in ref_compact:
                out["title_ok"] = True
            else:
                toks = [t for t in t_norm.split() if len(t) >= 3]
                if toks:
                    hit = sum(1 for t in toks if t in ref_norm.split())
                    out["title_ok"] = (hit / len(toks)) >= 0.75
                    out["title_hit"] = f"{hit}/{len(toks)}"
                else:
                    out["title_hit"] = "0/0"

    if meta.year:
        years = _YEAR_RE.findall(ref_text)
        out["year_ok"] = (meta.year in years) if years else None

    # 卷 / 页（宽松：去空格、统一连字符后做包含判断）
    flat = ref_text.replace("–", "-").replace("—", "-").replace(" ", "").lower()
    if meta.volume:
        out["volume_ok"] = str(meta.volume).lower() in flat
    if meta.page:
        page = str(meta.page).replace(" ", "").replace("–", "-").replace("—", "-").lower()
        out["page_ok"] = page in flat
    return out


def status_of(comparison: Dict[str, Any]) -> str:
    if comparison.get("title_ok") is False or comparison.get("year_ok") is False:
        return "mismatch"
    return "ok"
