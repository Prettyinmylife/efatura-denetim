"""Findings as text, CSV and JSON, and the monthly VAT summary."""

import csv
import json
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from .audit import Audit
from .reader import ZERO, Invoice
from .rules import VAT, Finding, money

RETURNS = {"IADE", "TEVKIFATIADE", "YTBIADE", "YTBTEVKIFATIADE"}


def findings_text(findings: list[Finding]) -> str:
    by_source = defaultdict(list)
    for finding in findings:
        by_source[finding.source, finding.invoice].append(finding)
    blocks = []
    for (source, number), group in by_source.items():
        lines = [f"{number or '(numarasız)'}  {source}"]
        lines += [f"  {f.severity:<5}  {f.rule:<14}  {f.message}" for f in group]
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def write_csv(findings: list[Finding], path: Path) -> None:
    # Excel in Turkish expects a semicolon, and a BOM to recognise UTF-8.
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file, delimiter=";")
        writer.writerow(["dosya", "fatura_no", "onem", "kural", "aciklama"])
        writer.writerows([_plain(v) for v in (f.source, f.invoice, f.severity, f.rule, f.message)] for f in findings)


def _plain(value: str) -> str:
    """Text from an invoice must not run as a formula when the file is opened in Excel."""
    return f"'{value}" if value.startswith(("=", "+", "-", "@", "\t", "\r")) else value


def as_data(result: Audit) -> dict:
    """Amounts are written as text: a JSON number would be read back as a float and lose the kuruş."""
    return {
        "ozet": {"fatura": len(result.invoices), "hata": result.errors, "uyari": result.warnings},
        "okunamayan": [str(error) for error in result.unreadable],
        "bulgular": [
            {"dosya": f.source, "fatura_no": f.invoice, "onem": f.severity, "kural": f.rule, "aciklama": f.message}
            for f in result.findings
        ],
        "kdv": [
            {"ay": month, "oran": f"{rate:f}", "matrah": f"{taxable:.2f}", "vergi": f"{amount:.2f}"}
            for (month, rate), (taxable, amount) in vat_summary(result.invoices).items()
        ],
    }


def write_json(result: Audit, path: Path) -> None:
    path.write_text(json.dumps(as_data(result), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def vat_summary(invoices: list[Invoice]) -> dict[tuple[str, Decimal], tuple[Decimal, Decimal]]:
    """(month, rate) -> (taxable amount, VAT) in lira; returned goods are subtracted."""
    totals = defaultdict(lambda: (ZERO, ZERO))
    for invoice in invoices:
        if invoice.issue_date is None:
            continue
        rate = Decimal(1) if invoice.currency in ("TRY", "TRL") else invoice.exchange_rate
        if not rate:
            continue  # reported as a finding; a sum without the rate would be wrong
        sign = -1 if invoice.type_code in RETURNS else 1
        for tax in invoice.taxes:
            if tax.code == VAT and tax.percent is not None and tax.taxable is not None:
                key = f"{invoice.issue_date:%Y-%m}", tax.percent.normalize()
                taxable, amount = totals[key]
                totals[key] = taxable + sign * rate * tax.taxable, amount + sign * rate * tax.amount
    return dict(sorted(totals.items()))


def vat_summary_text(invoices: list[Invoice]) -> str:
    rows = [("Ay", "KDV", "Matrah (TL)", "Vergi (TL)")]
    rows += [
        (month, f"%{rate:f}", money(taxable), money(amount))
        for (month, rate), (taxable, amount) in vat_summary(invoices).items()
    ]
    return "\n".join(f"{month:<8}  {rate:>5}  {taxable:>18}  {amount:>16}" for month, rate, taxable, amount in rows)
