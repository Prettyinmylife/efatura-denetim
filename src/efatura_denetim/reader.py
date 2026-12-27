"""Reads UBL-TR invoices from XML files, folders and zip archives into plain data classes.

Amounts are Decimal all the way: a float would turn a correct 0.10 + 0.20 into a finding.
"""

import zipfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from xml.etree.ElementTree import Element, ParseError

from defusedxml import DefusedXmlException
from defusedxml.ElementTree import fromstring

INVOICE = "{urn:oasis:names:specification:ubl:schema:xsd:Invoice-2}Invoice"
NS = {
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
}
MAX_FILE_SIZE = 20 * 1024 * 1024
ZERO = Decimal(0)


class UnreadableFile(Exception):
    pass


@dataclass(frozen=True)
class Party:
    name: str
    tax_id: str
    scheme: str  # VKN, TCKN or "" when neither is given


@dataclass(frozen=True)
class Tax:
    code: str
    percent: Decimal | None
    taxable: Decimal | None
    amount: Decimal
    exemption: str = ""  # code or, failing that, the written reason


@dataclass(frozen=True)
class Line:
    number: str
    name: str
    quantity: Decimal | None
    unit_price: Decimal | None
    allowances: Decimal
    charges: Decimal
    total: Decimal | None


@dataclass(frozen=True)
class Invoice:
    source: str
    number: str
    uuid: str
    profile: str
    type_code: str
    issue_date: date | None
    currency: str
    exchange_rate: Decimal | None
    supplier: Party
    customer: Party
    lines: list[Line] = field(default_factory=list)
    line_count: Decimal | None = None
    taxes: list[Tax] = field(default_factory=list)
    tax_total: Decimal | None = None
    withholdings: list[Tax] = field(default_factory=list)
    withholding_total: Decimal = ZERO
    line_extension: Decimal | None = None
    tax_exclusive: Decimal | None = None
    tax_inclusive: Decimal | None = None
    allowance_total: Decimal = ZERO
    charge_total: Decimal = ZERO
    rounding: Decimal = ZERO
    payable: Decimal | None = None


def read_all(paths: list[Path]) -> Iterator[Invoice | UnreadableFile]:
    """Yields every invoice found; a broken file is yielded as an error so that the rest is still checked."""
    for path in paths:
        if path.is_dir():
            files = sorted(p for p in path.rglob("*") if p.suffix.lower() in (".xml", ".zip"))
            yield from read_all(files)
        elif path.suffix.lower() == ".zip":
            yield from _read_zip(path)
        else:
            try:
                size = path.stat().st_size
                content = path.read_bytes() if size <= MAX_FILE_SIZE else None
            except OSError as error:
                yield UnreadableFile(f"{path}: {error.strerror}")
                continue
            yield from _read_content(content, str(path))


def _read_zip(path: Path) -> Iterator[Invoice | UnreadableFile]:
    try:
        with zipfile.ZipFile(path) as archive:
            for entry in archive.infolist():
                if entry.filename.lower().endswith(".xml"):
                    content = archive.read(entry) if entry.file_size <= MAX_FILE_SIZE else None
                    yield from _read_content(content, f"{path}/{entry.filename}")
    except (zipfile.BadZipFile, OSError, RuntimeError) as error:
        yield UnreadableFile(f"{path}: zip açılamadı ({error})")


def _read_content(content: bytes | None, source: str) -> Iterator[Invoice | UnreadableFile]:
    if content is None:
        yield UnreadableFile(f"{source}: 20 MB sınırını aşıyor")
        return
    try:
        root = fromstring(content, forbid_dtd=True)
    except (ParseError, DefusedXmlException, ValueError) as error:
        yield UnreadableFile(f"{source}: XML okunamadı ({type(error).__name__})")
        return
    # An envelope (zarf) carries several invoices, an application response none.
    for node in root.iter(INVOICE):
        yield parse_invoice(node, source)


def parse_invoice(node: Element, source: str) -> Invoice:
    totals = node.find("cac:LegalMonetaryTotal", NS)
    if totals is None:
        totals = Element("missing")
    withholding = node.findall("cac:WithholdingTaxTotal", NS)
    tax_totals = node.findall("cac:TaxTotal", NS)
    return Invoice(
        source=source,
        number=_text(node, "cbc:ID"),
        uuid=_text(node, "cbc:UUID"),
        profile=_text(node, "cbc:ProfileID"),
        type_code=_text(node, "cbc:InvoiceTypeCode"),
        issue_date=_date(_text(node, "cbc:IssueDate")),
        currency=_text(node, "cbc:DocumentCurrencyCode"),
        exchange_rate=_number(node, "cac:PricingExchangeRate/cbc:CalculationRate"),
        supplier=_party(node.find("cac:AccountingSupplierParty/cac:Party", NS)),
        customer=_party(node.find("cac:AccountingCustomerParty/cac:Party", NS)),
        lines=[_line(line) for line in node.findall("cac:InvoiceLine", NS)],
        line_count=_number(node, "cbc:LineCountNumeric"),
        taxes=[_tax(sub) for total in tax_totals for sub in total.findall("cac:TaxSubtotal", NS)],
        tax_total=sum((_number(t, "cbc:TaxAmount") or ZERO for t in tax_totals), ZERO) if tax_totals else None,
        withholdings=[_tax(sub) for total in withholding for sub in total.findall("cac:TaxSubtotal", NS)],
        withholding_total=sum((_number(t, "cbc:TaxAmount") or ZERO for t in withholding), ZERO),
        line_extension=_number(totals, "cbc:LineExtensionAmount"),
        tax_exclusive=_number(totals, "cbc:TaxExclusiveAmount"),
        tax_inclusive=_number(totals, "cbc:TaxInclusiveAmount"),
        allowance_total=_number(totals, "cbc:AllowanceTotalAmount") or ZERO,
        charge_total=_number(totals, "cbc:ChargeTotalAmount") or ZERO,
        rounding=_number(totals, "cbc:PayableRoundingAmount") or ZERO,
        payable=_number(totals, "cbc:PayableAmount"),
    )


def _text(node: Element, path: str) -> str:
    return (node.findtext(path, "", NS) or "").strip()


def _number(node: Element, path: str) -> Decimal | None:
    try:
        value = Decimal(_text(node, path))
    except InvalidOperation:
        return None
    return value if value.is_finite() else None


def _date(value: str) -> date | None:
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _party(node: Element | None) -> Party:
    if node is None:
        return Party("", "", "")
    person = f"{_text(node, 'cac:Person/cbc:FirstName')} {_text(node, 'cac:Person/cbc:FamilyName')}".strip()
    name = _text(node, "cac:PartyName/cbc:Name") or person
    for identification in node.findall("cac:PartyIdentification/cbc:ID", NS):
        scheme = identification.get("schemeID", "")
        if scheme in ("VKN", "TCKN"):
            return Party(name, (identification.text or "").strip(), scheme)
    return Party(name, "", "")


def _tax(node: Element) -> Tax:
    return Tax(
        code=_text(node, "cac:TaxCategory/cac:TaxScheme/cbc:TaxTypeCode"),
        percent=_number(node, "cbc:Percent"),
        taxable=_number(node, "cbc:TaxableAmount"),
        amount=_number(node, "cbc:TaxAmount") or ZERO,
        exemption=_text(node, "cac:TaxCategory/cbc:TaxExemptionReasonCode")
        or _text(node, "cac:TaxCategory/cbc:TaxExemptionReason"),
    )


def _line(node: Element) -> Line:
    allowances = charges = ZERO
    for item in node.findall("cac:AllowanceCharge", NS):
        amount = _number(item, "cbc:Amount") or ZERO
        if _text(item, "cbc:ChargeIndicator").lower() in ("true", "1"):
            charges += amount
        else:
            allowances += amount
    return Line(
        number=_text(node, "cbc:ID"),
        name=_text(node, "cac:Item/cbc:Name"),
        quantity=_number(node, "cbc:InvoicedQuantity"),
        unit_price=_number(node, "cac:Price/cbc:PriceAmount"),
        allowances=allowances,
        charges=charges,
        total=_number(node, "cbc:LineExtensionAmount"),
    )
