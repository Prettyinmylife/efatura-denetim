"""The checks. GİB's own schematron rules test the format; these test the arithmetic and the identities.

A rule stays silent when the data it needs is missing or the invoice type follows other arithmetic:
a false alarm costs an accountant more than a missed check.
"""

import re
from collections import defaultdict
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from .ids import PLACEHOLDERS, is_valid_tckn, is_valid_vkn
from .reader import ZERO, Invoice, Party

ERROR = "HATA"
WARNING = "UYARI"

CENT = Decimal("0.01")
VAT = "0015"
# Income and corporate tax withheld (0003, 0011), SCT withheld (4171) and the old VAT withholding code (9015)
# are subtracted rather than added, and issuers do not agree on where. Totals are not checked when they appear.
DEDUCTED_TAXES = {"0003", "0011", "4171", "9015"}
# Investment incentive exemptions: the VAT is worked out and shown, but not charged.
UNCHARGED_EXEMPTIONS = {"308", "339"}
# Invoice types GİB accepts with zero VAT and no exemption reason.
ZERO_VAT_TYPES = {"IADE", "YTBIADE", "IHRACKAYITLI", "OZELMATRAH", "SGK", "KONAKLAMAVERGISI"}

NUMBER_FORMAT = re.compile(r"[A-Z0-9]{3}20\d{2}\d{9}")
UUID_FORMAT = re.compile(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")


@dataclass(frozen=True)
class Finding:
    source: str
    invoice: str
    severity: str
    rule: str
    message: str


Result = Iterator[tuple[str, str, str]]
RULES: list[Callable[[Invoice], Result]] = []


def rule(check: Callable[[Invoice], Result]) -> Callable[[Invoice], Result]:
    RULES.append(check)
    return check


def check_invoice(invoice: Invoice) -> list[Finding]:
    return [
        Finding(invoice.source, invoice.number, severity, code, message)
        for check in RULES
        for severity, code, message in check(invoice)
    ]


def find_duplicates(invoices: list[Invoice]) -> list[Finding]:
    """Same ETTN, or same number from the same supplier, in different files."""
    by_uuid, by_number = defaultdict(list), defaultdict(list)
    for invoice in invoices:
        if invoice.uuid:
            by_uuid[invoice.uuid.lower()].append(invoice)
        if invoice.number and invoice.supplier.tax_id:
            by_number[invoice.supplier.tax_id, invoice.number].append(invoice)

    findings, seen = [], set()
    for label, groups in (("ETTN", by_uuid), ("satıcı ve fatura numarası", by_number)):
        for group in groups.values():
            for copy in group[1:]:
                if id(copy) not in seen:
                    seen.add(id(copy))
                    message = f"aynı {label} daha önce geçti: {group[0].source}"
                    findings.append(Finding(copy.source, copy.number, ERROR, "MUKERRER", message))
    return findings


def has_deducted_tax(invoice: Invoice) -> bool:
    return any(tax.code in DEDUCTED_TAXES for tax in invoice.taxes)


def charged_tax(invoice: Invoice) -> Decimal:
    return sum((tax.amount for tax in invoice.taxes if tax.exemption not in UNCHARGED_EXEMPTIONS), ZERO)


def money(value: Decimal) -> str:
    return f"{value:,.2f}".translate(str.maketrans(",.", ".,"))


def differs(a: Decimal, b: Decimal, terms: int = 1) -> bool:
    """Every rounded term may be off by a cent."""
    return abs(a - b) > CENT * max(terms, 1)


@rule
def number_and_uuid(invoice: Invoice) -> Result:
    if not NUMBER_FORMAT.fullmatch(invoice.number):
        yield ERROR, "FATURA_NO", f"'{invoice.number}' ABC2026000000001 biçiminde değil"
    elif invoice.issue_date and invoice.number[3:7] != str(invoice.issue_date.year):
        yield WARNING, "FATURA_NO", f"numaradaki yıl {invoice.number[3:7]}, fatura tarihi {invoice.issue_date}"
    if not UUID_FORMAT.fullmatch(invoice.uuid):
        yield ERROR, "ETTN", f"'{invoice.uuid}' geçerli bir ETTN değil"


@rule
def issue_date(invoice: Invoice) -> Result:
    if invoice.issue_date is None:
        yield ERROR, "TARIH", "fatura tarihi yok ya da okunamıyor"
    elif invoice.issue_date > date.today():
        yield ERROR, "TARIH", f"fatura tarihi ileride: {invoice.issue_date}"


@rule
def tax_ids(invoice: Invoice) -> Result:
    for role, party in (("satıcı", invoice.supplier), ("alıcı", invoice.customer)):
        if problem := _tax_id_problem(party):
            yield ERROR, "KIMLIK_NO", f"{role} {problem}"


def _tax_id_problem(party: Party) -> str | None:
    if not party.scheme:
        return "için VKN ya da TCKN yazılmamış"
    if party.tax_id in PLACEHOLDERS:
        return None
    valid = is_valid_vkn if party.scheme == "VKN" else is_valid_tckn
    return None if valid(party.tax_id) else f"{party.scheme} {party.tax_id} kontrol hanesini tutmuyor"


@rule
def line_totals(invoice: Invoice) -> Result:
    for line in invoice.lines:
        if line.quantity is None or line.unit_price is None or line.total is None:
            continue
        expected = line.quantity * line.unit_price - line.allowances + line.charges
        if differs(expected, line.total):
            yield (
                ERROR,
                "SATIR_TUTARI",
                f"{line.number}. satır ({line.name}): {money(expected)} olmalı, {money(line.total)} yazılmış",
            )


@rule
def line_count(invoice: Invoice) -> Result:
    if invoice.line_count is not None and invoice.line_count != len(invoice.lines):
        yield WARNING, "SATIR_SAYISI", f"{invoice.line_count} satır bildirilmiş, {len(invoice.lines)} satır var"


@rule
def document_totals(invoice: Invoice) -> Result:
    totals = [line.total for line in invoice.lines]
    if not totals or None in totals or invoice.line_extension is None or invoice.tax_exclusive is None:
        return
    terms = len(totals)
    line_allowances = sum((line.allowances for line in invoice.lines), ZERO)
    line_charges = sum((line.charges for line in invoice.lines), ZERO)
    net = sum(totals, ZERO)
    gross = net + line_allowances - line_charges

    # The guide's own sample writes the total before line discounts, many issuers write it after them.
    if differs(net, invoice.line_extension, terms) and differs(gross, invoice.line_extension, terms):
        yield (
            ERROR,
            "SATIR_TOPLAMI",
            f"satırlar {money(net)} ediyor, mal/hizmet toplamı {money(invoice.line_extension)} yazılmış",
        )
        return  # the next total is built on this one

    # Document totals may or may not include what was already given on the lines.
    expected = {
        net - allowance + charge
        for allowance in (invoice.allowance_total, invoice.allowance_total - line_allowances)
        for charge in (invoice.charge_total, invoice.charge_total - line_charges)
    }
    if invoice.type_code == "KOMISYONCU":  # a commission agent's costs come off the payable amount instead
        expected.add(net)
    if all(differs(value, invoice.tax_exclusive, terms) for value in expected):
        yield (
            ERROR,
            "VERGISIZ_TUTAR",
            f"iskonto ve masraflarla {money(net - invoice.allowance_total + invoice.charge_total)} olmalı, "
            f"{money(invoice.tax_exclusive)} yazılmış",
        )


@rule
def tax_amounts(invoice: Invoice) -> Result:
    terms = len(invoice.lines)
    for tax in invoice.taxes:
        if tax.percent is None or tax.taxable is None or invoice.type_code.endswith("TEVKIFATIADE"):
            continue  # specific duties have no rate; a withholding return states only part of the tax
        expected = tax.taxable * tax.percent / 100
        if differs(expected, tax.amount, terms):
            yield (
                ERROR,
                "VERGI_TUTARI",
                f"%{tax.percent.normalize():f} vergi {money(tax.taxable)} matrahta {money(expected)} olmalı, "
                f"{money(tax.amount)} yazılmış",
            )

    if invoice.tax_total is None or not invoice.taxes or has_deducted_tax(invoice):
        return
    total = charged_tax(invoice)
    # On a withholding invoice the total is the VAT left to the seller.
    if differs(total, invoice.tax_total, terms) and differs(
        total - invoice.withholding_total, invoice.tax_total, terms
    ):
        yield (
            ERROR,
            "VERGI_TOPLAMI",
            f"vergi kalemleri {money(total)} ediyor, toplam vergi {money(invoice.tax_total)} yazılmış",
        )


@rule
def payable_amounts(invoice: Invoice) -> Result:
    if invoice.type_code == "OZELMATRAH" or has_deducted_tax(invoice):
        return
    if invoice.tax_exclusive is None or invoice.tax_inclusive is None or invoice.payable is None:
        return
    terms = len(invoice.taxes)
    expected = invoice.tax_exclusive + charged_tax(invoice)
    if differs(expected, invoice.tax_inclusive, terms):
        yield (
            ERROR,
            "VERGILI_TUTAR",
            f"vergiler dahil {money(expected)} olmalı, {money(invoice.tax_inclusive)} yazılmış",
        )
    expected = invoice.tax_inclusive - invoice.withholding_total + invoice.rounding
    if invoice.type_code == "KOMISYONCU":
        expected -= invoice.charge_total
    if differs(expected, invoice.payable):
        yield ERROR, "ODENECEK_TUTAR", f"{money(expected)} olmalı, {money(invoice.payable)} yazılmış"


@rule
def zero_vat(invoice: Invoice) -> Result:
    if invoice.type_code in ZERO_VAT_TYPES:
        return
    for tax in invoice.taxes:
        if tax.code == VAT and tax.amount == 0 and not tax.exemption:
            yield ERROR, "ISTISNA", "KDV sıfır ama istisna sebebi yazılmamış"


@rule
def withholding(invoice: Invoice) -> Result:
    if invoice.type_code == "TEVKIFAT" and not invoice.withholdings:
        yield ERROR, "TEVKIFAT", "fatura tipi TEVKIFAT ama tevkifat bilgisi yok"
    vat = sum((tax.amount for tax in invoice.taxes if tax.code == VAT), ZERO)
    if invoice.withholding_total > vat + CENT:
        yield (
            ERROR,
            "TEVKIFAT",
            f"tevkifat ({money(invoice.withholding_total)}) hesaplanan KDV'den ({money(vat)}) büyük",
        )


@rule
def exchange_rate(invoice: Invoice) -> Result:
    if invoice.currency not in ("", "TRY", "TRL") and not invoice.exchange_rate:
        yield ERROR, "KUR", f"para birimi {invoice.currency} ama döviz kuru yazılmamış"
