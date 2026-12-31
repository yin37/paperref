"""paperref 命令行入口。"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from typing import Any, Dict, List, Optional

from . import __version__
from .audit import AuditResult, audit
from .crossref import compare, fetch, status_of
from .parser import Document, ParseError, find_doi, load


def _setup_stdout() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def render_report(doc: Document, res: AuditResult, context: int) -> str:
    nums = [r.number for r in doc.references]
    lo, hi = (min(nums), max(nums)) if nums else (0, 0)
    out: List[str] = []
    out.append(f"paperref {__version__} · 参考文献核验")
    out.append(f"文件: {doc.path}")
    out.append(
        f"参考文献: {len(doc.references)} 条（编号 {lo}–{hi}） | "
        f"正文引用: {len(res.citations)} 处（涉及 {len(res.cited_numbers)} 个编号）"
    )
    out.append("")
    out.append("== 结构检查 ==")
    if res.dangling:
        out.append(f"[FAIL] 悬空引用（正文引了、文献表里没有）: {res.dangling}")
    else:
        out.append("[ OK ] 悬空引用: 0")
    if res.uncited:
        out.append(f"[WARN] 列而未用（文献表有、正文没引）: {res.uncited}")
    else:
        out.append("[ OK ] 列而未用: 0")
    if doc.duplicate_numbers:
        out.append(f"[WARN] 文献表里的重复编号: {doc.duplicate_numbers}")
    if res.missing_numbers:
        out.append(f"[WARN] 编号不连续，缺号: {res.missing_numbers}")
    out.append("")
    out.append(f"== 引用指向核对：每处引用前 {context} 字（人工比对是否指向该文献） ==")
    out.append("  #  文献     行   前文")
    for idx, c in enumerate(res.citations, 1):
        out.append(f"{idx:>3}  [{c.ref}]  {c.line:>4}   {c.prefix}")
    return "\n".join(out)


def _run_crossref(doc: Document, mailto: Optional[str]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for r in doc.references:
        doi = find_doi(r.text)
        if not doi:
            rows.append({"number": r.number, "doi": None, "status": "no_doi", "detail": "条目未写 DOI，跳过"})
            continue
        try:
            meta = fetch(doi, mailto=mailto)
            cmp = compare(r.text, meta)
            bits = []
            if cmp["year_ok"] is True:
                bits.append(f"年 {meta.year} 相符")
            elif cmp["year_ok"] is False:
                bits.append(f"年份不符（文献里不含 {meta.year}）")
            else:
                bits.append("文献未写年份")
            if cmp["title_ok"] is True:
                bits.append("题名命中")
            elif cmp["title_ok"] is False:
                bits.append(f"题名疑似不符（命中 {cmp.get('title_hit') or '0'}）")
            elif cmp.get("note"):
                bits.append(cmp["note"])
            else:
                bits.append("无题名可比")
            if cmp.get("volume_ok") is True:
                bits.append("卷号命中")
            elif cmp.get("volume_ok") is False:
                bits.append("卷号未见")
            if cmp.get("page_ok") is True:
                bits.append("页码命中")
            elif cmp.get("page_ok") is False:
                bits.append("页码未见")
            rows.append(
                {
                    "number": r.number,
                    "doi": doi,
                    "status": status_of(cmp),
                    "detail": "；".join(bits),
                    "comparison": cmp,
                    "meta": {
                        "title": meta.title,
                        "container": meta.container,
                        "year": meta.year,
                        "volume": meta.volume,
                        "issue": meta.issue,
                        "page": meta.page,
                    },
                }
            )
        except Exception as e:  # noqa: BLE001
            rows.append({"number": r.number, "doi": doi, "status": "error", "detail": str(e)})
    return rows


def print_crossref(rows: List[Dict[str, Any]]) -> None:
    print()
    print("== Crossref 题录核验（联网，--crossref） ==")
    labels = {"ok": "OK", "mismatch": "MISMATCH", "error": "ERROR", "no_doi": "SKIP"}
    for row in rows:
        lab = labels.get(row["status"], row["status"])
        prefix = f"[{row['number']:>2}] {lab:<8}"
        if row["status"] == "no_doi":
            print(f"{prefix} — {row['detail']}")
        else:
            print(f"{prefix} {row['doi']} — {row['detail']}")


def write_csv(path: str, res: AuditResult) -> None:
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["序号", "文献编号", "行号", "列号", "原始标记", "前文", "后文"])
        for idx, c in enumerate(res.citations, 1):
            w.writerow([idx, c.ref, c.line, c.col, c.raw, c.prefix, c.suffix])


def json_payload(
    doc: Document,
    res: AuditResult,
    crossref_rows: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "tool": "paperref",
        "version": __version__,
        "file": doc.path,
        "reference_count": len(doc.references),
        "citation_count": len(res.citations),
        "references": [
            {"number": r.number, "line": r.line, "text": r.text, "doi": find_doi(r.text)}
            for r in doc.references
        ],
        "citations": [
            {
                "ref": c.ref,
                "line": c.line,
                "col": c.col,
                "raw": c.raw,
                "prefix": c.prefix,
                "suffix": c.suffix,
            }
            for c in res.citations
        ],
        "dangling": res.dangling,
        "uncited": res.uncited,
        "missing_numbers": res.missing_numbers,
        "duplicate_numbers": doc.duplicate_numbers,
    }
    if crossref_rows is not None:
        payload["crossref"] = crossref_rows
    return payload


def main(argv: Optional[List[str]] = None) -> int:
    _setup_stdout()
    parser = argparse.ArgumentParser(
        prog="paperref",
        description="Markdown 论文的参考文献核验：结构检查、引用上下文对照、Crossref DOI 题录比对。",
    )
    parser.add_argument("--version", action="version", version=f"paperref {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="{check}")
    p = sub.add_parser("check", help="核验一篇 Markdown 论文")
    p.add_argument("file", help="论文 Markdown 文件")
    p.add_argument("--context", type=int, default=26, help="每处引用取前多少字作为上下文（默认 26）")
    p.add_argument("--csv", metavar="FILE", help="把引用上下文对照表导出为 CSV")
    p.add_argument("--json", action="store_true", help="输出 JSON（便于二次加工）")
    p.add_argument("--crossref", action="store_true", help="联网按 DOI 向 Crossref 核验题录")
    p.add_argument("--mailto", metavar="EMAIL", help="给 Crossref 的联系邮箱（进入 polite pool，可选）")

    args = parser.parse_args(argv)
    if args.command != "check":
        parser.print_help()
        return 2

    try:
        doc = load(args.file)
    except (OSError, ParseError) as e:
        print(f"paperref: {e}", file=sys.stderr)
        return 2

    res = audit(doc, context=max(args.context, 0))
    crossref_rows = _run_crossref(doc, args.mailto) if args.crossref else None

    if args.json:
        print(json.dumps(json_payload(doc, res, crossref_rows), ensure_ascii=False, indent=2))
    else:
        print(render_report(doc, res, max(args.context, 0)))
        if crossref_rows is not None:
            print_crossref(crossref_rows)

    if args.csv:
        write_csv(args.csv, res)

    return 1 if (res.dangling or doc.duplicate_numbers) else 0
