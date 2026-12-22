"""Simple CLI for daily watchlist scans, stock detail, portfolio check, and journal."""

from __future__ import annotations

import sys

from backend.service import AdvisoryService


def _print_scan(service: AdvisoryService) -> None:
    dash = service.get_dashboard()
    macro = dash["macro"]
    fii = f"₹{macro['fii_net_cr']:+,.0f}Cr" if macro.get("fii_net_cr") is not None else "—"
    dii = f"₹{macro['dii_net_cr']:+,.0f}Cr" if macro.get("dii_net_cr") is not None else "—"
    gn = f"{macro['gift_nifty']:,.0f} ({macro.get('gift_nifty_change_pct') or 0:+.2f}%)" if macro.get("gift_nifty") else "—"
    ad = (
        f"{macro['nifty_advances']}A/{macro['nifty_declines']}D"
        if macro.get("nifty_advances") is not None
        else "—"
    )
    print(
        f"\nIndia Advisory Desk (READ-ONLY) | Data: {dash['meta']['data_mode'].upper()} "
        f"| Regime: {macro['regime']} | VIX: {macro['india_vix']} | Market: {macro.get('market_status') or '—'}"
    )
    print(
        f"  NIFTY: {macro['nifty50']} ({macro.get('nifty50_change_pct') or 0:+.2f}%) | "
        f"GIFT NIFTY: {gn} | Breadth: {ad} | FII: {fii} | DII: {dii}"
    )
    print("-" * 100)
    print(f"{'SYMBOL':<11} {'ACTION':<7} {'QTY':>5} {'LTP':>10} {'ENTRY ZONE':<18} {'STOP':>9} {'T1':>9} {'SCORE':>6}  HEADLINE")
    print("-" * 100)
    for c in dash["cards"]:
        s = c["sizing"]
        ez = f"{s['entry_low']:.0f}-{s['entry_high']:.0f}"
        print(
            f"{c['symbol']:<11} {c['action']:<7} {s['suggested_qty']:>5} "
            f"{c['ltp']:>10.2f} {ez:<18} {s['stop_loss']:>9.2f} {s['target_1']:>9.2f} "
            f"{c['composite_score']:>+6.1f}  {c['timing_window']}"
        )
    print("-" * 100)


def main() -> None:
    args = sys.argv[1:]
    cmd = args[0].lower() if args else "scan"
    service = AdvisoryService()

    if cmd == "scan":
        _print_scan(service)
    elif cmd == "stock" and len(args) >= 2:
        card = service.get_advice_detail(args[1])
        if not card:
            print(f"{args[1].upper()} is not in your watchlist.")
            sys.exit(1)
        print(f"\n{card['symbol']} — {card['action']} (score {card['composite_score']:+.1f}, conf {card['confidence']}%)")
        print(f"Headline: {card['headline']}")
        for g in card["gates"]:
            print(f"  [{g['status']:<4}] {g['gate']:<24} {g['summary']}")
    elif cmd == "portfolio":
        p = service.get_portfolio()
        print(f"\nPortfolio ({p['broker']}) | Cash: ₹{p['available_cash']:,.0f} | Total: ₹{p['total_capital']:,.0f}")
        for h in p["holdings"]:
            print(
                f"  {h['symbol']:<11} {h['quantity']:>5} sh | Avg {h['avg_price']:>8.2f} | "
                f"LTP {h['ltp']:>8.2f} | P&L {h['pnl_pct']:>+6.1f}% | Alloc {h['allocation_pct']:>5.1f}% | {h['action']}"
            )
    elif cmd == "snapshot":
        ids = service.snapshot_journal()
        print(f"Logged {len(ids)} recommendation(s) to advice journal.")
    elif cmd == "journal":
        for row in service.get_journal(limit=20):
            print(f"  #{row['id']} {row['created_at'][:10]} {row['symbol']:<10} {row['action']:<6} qty={row['suggested_qty']} @ ₹{row['ltp']:.2f}")
    else:
        print("Usage: python3 -m backend.cli [scan | stock <SYM> | portfolio | snapshot | journal]")


if __name__ == "__main__":
    main()
