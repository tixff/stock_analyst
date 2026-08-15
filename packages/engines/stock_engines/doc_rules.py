"""Rule-based annual-report chunk matching for business six-Q and soft moat (V2.0)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable


@dataclass(frozen=True)
class DocChunk:
    page: int | None
    text: str
    source_uri: str | None = None


BUSINESS_KEYWORDS: dict[str, tuple[str, ...]] = {
    "sells_what": ("主营业务", "主要产品", "产品与服务", "经营范围", "酱香", "白酒", "产品系列"),
    "customers": ("客户", "经销商", "消费者", "下游", "销售渠道", "直销", "团购"),
    "how_earns": ("营业收入", "销售收入", "盈利模式", "定价", "毛利率", "销售模式"),
    "cost_drivers": ("营业成本", "原材料", "包装", "人工成本", "费用", "成本构成"),
    "growth_drivers": ("增长", "扩产", "产能", "新品", "市场拓展", "直营", "数字化"),
    "risks": ("风险因素", "风险提示", "可能面对的风险", "不确定性", "竞争风险", "政策风险"),
}

SOFT_MOAT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "brand": ("品牌", "商标", "知名度", "品牌价值", "国酒", "护城河"),
    "network_effects": ("网络效应", "用户越多", "平台效应", "生态"),
    "switching_costs": ("转换成本", "更换供应商", "粘性", "长期合作", "专用"),
    "scarce_assets": ("稀缺", "特许", "牌照", "产地", "窖池", "不可复制", "配额"),
}

SHARE_PATTERNS = (
    re.compile(r"(?:市占率|市场份额|市场占有率)[^。；\n]{0,40}?(\d+(?:\.\d+)?)\s*%"),
    re.compile(r"(\d+(?:\.\d+)?)\s*%[^。；\n]{0,20}(?:市占率|市场份额|市场占有率)"),
)

QUESTION_LABELS = {
    "sells_what": "卖什么",
    "customers": "客户是谁",
    "how_earns": "如何赚钱",
    "cost_drivers": "成本驱动",
    "growth_drivers": "增长驱动",
    "risks": "主要风险",
}

SOFT_LABELS = {
    "brand": "品牌",
    "network_effects": "网络效应",
    "switching_costs": "转换成本",
    "scarce_assets": "稀缺资产",
}


def _snippet(text: str, keyword: str, radius: int = 80) -> str:
    idx = text.find(keyword)
    if idx < 0:
        return text[: min(len(text), radius * 2)].strip()
    start = max(0, idx - radius)
    end = min(len(text), idx + len(keyword) + radius)
    out = text[start:end].strip()
    if start > 0:
        out = "…" + out
    if end < len(text):
        out = out + "…"
    return out


def find_keyword_hit(
    chunks: Iterable[DocChunk],
    keywords: Iterable[str],
) -> dict[str, Any] | None:
    for chunk in chunks:
        text = (chunk.text or "").strip()
        if not text:
            continue
        for kw in keywords:
            if kw in text:
                return {
                    "keyword": kw,
                    "quote": _snippet(text, kw),
                    "page": chunk.page,
                    "source_uri": chunk.source_uri,
                }
    return None


def match_business_checklist(chunks: list[DocChunk]) -> dict[str, dict[str, Any] | None]:
    return {qid: find_keyword_hit(chunks, kws) for qid, kws in BUSINESS_KEYWORDS.items()}


def match_soft_moats(chunks: list[DocChunk]) -> dict[str, dict[str, Any] | None]:
    return {dim: find_keyword_hit(chunks, kws) for dim, kws in SOFT_MOAT_KEYWORDS.items()}


def find_market_share_quote(chunks: list[DocChunk]) -> dict[str, Any] | None:
    for chunk in chunks:
        text = chunk.text or ""
        for pat in SHARE_PATTERNS:
            m = pat.search(text)
            if m:
                return {
                    "quote": _snippet(text, m.group(0)[:20] if m.group(0) else "市占"),
                    "value_pct": float(m.group(1)),
                    "page": chunk.page,
                    "source_uri": chunk.source_uri,
                }
    return None


def chunks_from_dicts(raw: list[dict[str, Any]] | None) -> list[DocChunk]:
    out: list[DocChunk] = []
    for r in raw or []:
        text = str(r.get("text") or "").strip()
        if not text:
            continue
        page = r.get("page")
        out.append(
            DocChunk(
                page=int(page) if page is not None else None,
                text=text,
                source_uri=r.get("source_uri"),
            )
        )
    return out
