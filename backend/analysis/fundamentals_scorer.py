"""
Sector-aware Indian fundamentals scorer strictly normalized to -100..+100.

Fixes over india-trade-cli:
  - Always outputs -100..+100 (never mixes 0..100 with -100..+100)
  - Separate rubrics for NON_FINANCIAL vs BANK_NBFC
  - Correct Gordon Growth justified P/BV formula (no double division of g by 100!)
  - Hard governance red flags (high promoter pledge %, poor cash conversion, GNPA spikes)
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from backend.models import FundamentalMetrics, FundamentalScore


def compute_justified_pbv(
    roe_pct: float,
    cost_of_equity_pct: float = 12.5,
    retention_ratio: float = 0.78,
) -> Optional[float]:
    """
    Gordon Growth justified P/BV = (ROE - g) / (Ke - g), all in decimals.
    Returns None when sustainable growth g >= Ke.
    """
    roe = roe_pct / 100.0
    ke = cost_of_equity_pct / 100.0
    g = roe * max(0.0, min(1.0, retention_ratio))
    if ke <= g + 0.005:
        return None
    return round(max(0.2, (roe - g) / (ke - g)), 2)


def _add_metric(
    breakdown: List[Dict[str, Any]],
    label: str,
    value: Optional[float],
    unit: str,
    points: float,
    max_points: float,
    note: str,
) -> float:
    breakdown.append(
        {
            "metric": label,
            "value": f"{value:.2f}{unit}" if value is not None else "N/A",
            "score": round(points, 1),
            "max_score": max_points,
            "note": note,
        }
    )
    return points


def _score_bank_nbfc(m: FundamentalMetrics, max_pledge_pct: float) -> Tuple[float, List[str], List[str], List[Dict[str, Any]], Optional[float]]:
    breakdown: List[Dict[str, Any]] = []
    strengths: List[str] = []
    red_flags: List[str] = []
    total = 0.0
    possible = 0.0

    if m.roa_pct is not None:
        possible += 20
        pts = 20 if m.roa_pct >= 1.8 else 10 if m.roa_pct >= 1.2 else -5 if m.roa_pct >= 0.7 else -20
        total += _add_metric(breakdown, "ROA", m.roa_pct, "%", pts, 20, "Target >= 1.5% for strong banks")
        if m.roa_pct >= 1.8:
            strengths.append(f"Strong ROA ({m.roa_pct:.2f}%).")
        elif m.roa_pct < 0.7:
            red_flags.append(f"Weak ROA ({m.roa_pct:.2f}%).")

    if m.roe_pct is not None:
        possible += 15
        pts = 15 if m.roe_pct >= 16 else 8 if m.roe_pct >= 12 else -5 if m.roe_pct >= 8 else -15
        total += _add_metric(breakdown, "ROE", m.roe_pct, "%", pts, 15, "Target >= 15%")

    if m.nim_pct is not None:
        possible += 15
        pts = 15 if m.nim_pct >= 3.8 else 8 if m.nim_pct >= 3.2 else -4 if m.nim_pct >= 2.6 else -15
        total += _add_metric(breakdown, "NIM", m.nim_pct, "%", pts, 15, "Net Interest Margin health")

    if m.nnpa_pct is not None:
        possible += 20
        pts = 20 if m.nnpa_pct <= 0.6 else 10 if m.nnpa_pct <= 1.2 else -8 if m.nnpa_pct <= 2.2 else -20
        total += _add_metric(breakdown, "Net NPA", m.nnpa_pct, "%", pts, 20, "Asset quality; lower is safer")
        if m.nnpa_pct <= 0.6:
            strengths.append(f"Clean asset quality (NNPA {m.nnpa_pct:.2f}%).")
        elif m.nnpa_pct > 2.2:
            red_flags.append(f"Elevated Net NPA ({m.nnpa_pct:.2f}%).")

    if m.casa_pct is not None:
        possible += 10
        pts = 10 if m.casa_pct >= 40 else 4 if m.casa_pct >= 32 else -8
        total += _add_metric(breakdown, "CASA", m.casa_pct, "%", pts, 10, "Low-cost deposit franchise")

    if m.car_pct is not None:
        possible += 10
        pts = 10 if m.car_pct >= 16 else 4 if m.car_pct >= 13 else -10
        total += _add_metric(breakdown, "CAR", m.car_pct, "%", pts, 10, "Capital adequacy buffer")
        if m.car_pct < 12.5:
            red_flags.append(f"Thin capital adequacy (CAR {m.car_pct:.1f}%).")

    if m.eps_growth_3y_pct is not None:
        possible += 15
        pts = 15 if m.eps_growth_3y_pct >= 15 else 7 if m.eps_growth_3y_pct >= 10 else -6 if m.eps_growth_3y_pct >= 0 else -15
        total += _add_metric(breakdown, "EPS Growth (3Y)", m.eps_growth_3y_pct, "%", pts, 15, "Earnings compounding")

    justified_pbv = None
    if m.roe_pct is not None:
        justified_pbv = compute_justified_pbv(m.roe_pct, m.cost_of_equity_pct, m.retention_ratio)

    if m.pb_ratio is not None and m.pb_5y_median is not None and m.pb_5y_median > 0:
        possible += 15
        ratio = m.pb_ratio / m.pb_5y_median
        pts = 15 if ratio <= 0.85 else 5 if ratio <= 1.05 else -6 if ratio <= 1.25 else -15
        total += _add_metric(breakdown, "P/B vs 5Y Median", ratio, "x", pts, 15, f"{m.pb_ratio:.2f} vs {m.pb_5y_median:.2f}")
        if ratio <= 0.88:
            strengths.append(f"Trading at discount to 5Y P/B ({m.pb_ratio:.2f} vs {m.pb_5y_median:.2f}).")

    if m.promoter_pledge_pct is not None and m.promoter_pledge_pct > max_pledge_pct:
        red_flags.append(f"High promoter pledge ({m.promoter_pledge_pct:.1f}% > {max_pledge_pct:.0f}%).")
        total -= 20

    norm = (total / possible * 100.0) if possible > 0 else 0.0
    return max(-100.0, min(100.0, norm)), strengths, red_flags, breakdown, justified_pbv


def _score_non_financial(m: FundamentalMetrics, max_pledge_pct: float) -> Tuple[float, List[str], List[str], List[Dict[str, Any]]]:
    breakdown: List[Dict[str, Any]] = []
    strengths: List[str] = []
    red_flags: List[str] = []
    total = 0.0
    possible = 0.0

    if m.roe_pct is not None:
        possible += 18
        pts = 18 if m.roe_pct >= 20 else 10 if m.roe_pct >= 14 else -4 if m.roe_pct >= 8 else -18
        total += _add_metric(breakdown, "ROE", m.roe_pct, "%", pts, 18, "Return on Equity; target >= 15%")
        if m.roe_pct >= 20:
            strengths.append(f"High ROE ({m.roe_pct:.1f}%).")

    if m.roce_pct is not None:
        possible += 18
        pts = 18 if m.roce_pct >= 20 else 9 if m.roce_pct >= 14 else -4 if m.roce_pct >= 9 else -18
        total += _add_metric(breakdown, "ROCE", m.roce_pct, "%", pts, 18, "Capital efficiency")

    if m.ocf_to_pat is not None:
        possible += 16
        pts = 16 if m.ocf_to_pat >= 0.9 else 6 if m.ocf_to_pat >= 0.65 else -16
        total += _add_metric(breakdown, "OCF / PAT", m.ocf_to_pat, "x", pts, 16, "Earnings cash conversion")
        if m.ocf_to_pat < 0.55:
            red_flags.append(f"Weak cash conversion (OCF/PAT {m.ocf_to_pat:.2f}x).")

    if m.debt_to_equity is not None:
        possible += 14
        pts = 14 if m.debt_to_equity <= 0.3 else 6 if m.debt_to_equity <= 0.7 else -6 if m.debt_to_equity <= 1.2 else -14
        total += _add_metric(breakdown, "Debt / Equity", m.debt_to_equity, "x", pts, 14, "Balance sheet leverage")
        if m.debt_to_equity > 1.5:
            red_flags.append(f"High leverage (D/E {m.debt_to_equity:.2f}x).")

    if m.revenue_growth_3y_pct is not None:
        possible += 12
        pts = 12 if m.revenue_growth_3y_pct >= 15 else 6 if m.revenue_growth_3y_pct >= 9 else -4 if m.revenue_growth_3y_pct >= 3 else -12
        total += _add_metric(breakdown, "Revenue Growth (3Y)", m.revenue_growth_3y_pct, "%", pts, 12, "Top-line compounding")

    if m.eps_growth_3y_pct is not None:
        possible += 14
        pts = 14 if m.eps_growth_3y_pct >= 15 else 7 if m.eps_growth_3y_pct >= 9 else -6 if m.eps_growth_3y_pct >= 0 else -14
        total += _add_metric(breakdown, "EPS Growth (3Y)", m.eps_growth_3y_pct, "%", pts, 14, "Profit compounding")
        if m.eps_growth_3y_pct >= 15:
            strengths.append(f"Strong EPS growth ({m.eps_growth_3y_pct:.1f}% 3Y).")

    if m.opm_trend is not None:
        possible += 8
        pts = 8 if m.opm_trend == "EXPANDING" else 3 if m.opm_trend == "STABLE" else -8
        breakdown.append(
            {
                "metric": "Margin Trend",
                "value": m.opm_trend,
                "score": pts,
                "max_score": 8,
                "note": "Operating margin direction",
            }
        )
        total += pts

    if m.pe_ratio is not None and m.pe_5y_median is not None and m.pe_5y_median > 0:
        possible += 14
        ratio = m.pe_ratio / m.pe_5y_median
        pts = 14 if ratio <= 0.88 else 5 if ratio <= 1.08 else -6 if ratio <= 1.25 else -14
        total += _add_metric(breakdown, "P/E vs 5Y Median", ratio, "x", pts, 14, f"{m.pe_ratio:.1f} vs {m.pe_5y_median:.1f}")

    if m.promoter_pledge_pct is not None:
        if m.promoter_pledge_pct > max_pledge_pct:
            red_flags.append(f"High promoter pledge ({m.promoter_pledge_pct:.1f}% > {max_pledge_pct:.0f}%).")
            total -= 25
        elif m.promoter_pledge_pct == 0.0:
            strengths.append("Zero promoter pledge.")

    if m.fcf_positive_years_of_5 is not None and m.fcf_positive_years_of_5 <= 2:
        red_flags.append(f"Weak FCF track record ({m.fcf_positive_years_of_5}/5 positive years).")

    norm = (total / possible * 100.0) if possible > 0 else 0.0
    return max(-100.0, min(100.0, norm)), strengths, red_flags, breakdown


def score_fundamentals(
    metrics: FundamentalMetrics,
    max_pledge_pct: float = 15.0,
) -> FundamentalScore:
    if metrics.source == "unavailable":
        return FundamentalScore(
            symbol=metrics.symbol,
            template=metrics.template,
            score=0.0,
            quality_grade="C",
            valuation_status="UNKNOWN",
            red_flags=["Fundamental data unavailable — do not assume quality."],
            source=metrics.source,
        )

    justified_pbv: Optional[float] = None
    if metrics.template.upper() == "BANK_NBFC":
        score, strengths, red_flags, breakdown, justified_pbv = _score_bank_nbfc(metrics, max_pledge_pct)
    else:
        score, strengths, red_flags, breakdown = _score_non_financial(metrics, max_pledge_pct)

    score = round(score, 1)
    if score >= 55 and not red_flags:
        grade = "A"
    elif score >= 25:
        grade = "B"
    elif score >= -10:
        grade = "C"
    else:
        grade = "D"

    pct = metrics.valuation_percentile_5y
    if pct is not None:
        val_status = "ATTRACTIVE" if pct <= 40 else "FAIR" if pct <= 75 else "EXPENSIVE"
    elif metrics.pe_ratio and metrics.pe_5y_median:
        ratio = metrics.pe_ratio / metrics.pe_5y_median
        val_status = "ATTRACTIVE" if ratio <= 0.9 else "FAIR" if ratio <= 1.15 else "EXPENSIVE"
    else:
        val_status = "UNKNOWN"

    return FundamentalScore(
        symbol=metrics.symbol,
        template=metrics.template,
        score=score,
        quality_grade=grade,
        valuation_status=val_status,
        justified_pbv=justified_pbv,
        red_flags=red_flags,
        strengths=strengths,
        metrics_breakdown=breakdown,
        source=metrics.source,
    )
