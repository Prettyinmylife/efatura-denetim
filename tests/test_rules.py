from datetime import date, timedelta
from xml.etree.ElementTree import fromstring

import pytest
from builder import invoice, line, tax

from efatura_denetim.reader import parse_invoice
from efatura_denetim.rules import check_invoice, find_duplicates


def parse(source="a.xml", **changes):
    return parse_invoice(fromstring(invoice(**changes)), source)


def codes(**changes):
    return [finding.rule for finding in check_invoice(parse(**changes))]


CORRECT = {
    "plain": {},
    "discount, total before it": dict(
        lines=[line(quantity="2", price="60.00", discount="20.00", total="100.00")],
        line_extension="120.00",
        allowance_total="20.00",
    ),
    "discount, total after it": dict(
        lines=[line(quantity="2", price="60.00", discount="20.00", total="100.00")],
        line_extension="100.00",
        allowance_total="20.00",
    ),
    "discount on the whole invoice": dict(
        lines=[line(quantity="2", price="60.00", total="120.00")],
        line_extension="120.00",
        allowance_total="20.00",
    ),
    "withholding, net tax total": dict(type_code="TEVKIFAT", withholding="18.00", tax_total="2.00", payable="102.00"),
    "withholding, gross tax total": dict(
        type_code="TEVKIFAT", withholding="18.00", tax_total="20.00", payable="102.00"
    ),
    "commission agent": dict(type_code="KOMISYONCU", charge_total="7.50", payable="112.50"),
    "exempt": dict(
        type_code="ISTISNA",
        taxes=[tax(percent="0", amount="0", exemption="301")],
        tax_total="0",
        tax_inclusive="100.00",
        payable="100.00",
    ),
    "incentive, tax shown but not charged": dict(
        type_code="ISTISNA",
        taxes=[tax(exemption="308")],
        tax_total="0",
        tax_inclusive="100.00",
        payable="100.00",
    ),
    "foreign currency": dict(currency="USD", exchange_rate="41.25"),
    "retail customer": dict(customer="11111111111", customer_scheme="TCKN"),
    "rounded unit price": dict(lines=[line(quantity="3", price="33.3333", total="100.00")]),
}


@pytest.mark.parametrize("changes", CORRECT.values(), ids=CORRECT.keys())
def test_correct_invoices_give_no_findings(changes):
    assert codes(**changes) == []


FLAWED = {
    "FATURA_NO": dict(number="ABC20260000001"),
    "ETTN": dict(uuid="123"),
    "TARIH": dict(issue_date="15.03.2026"),
    "KIMLIK_NO": dict(supplier="1460415309"),
    "SATIR_TUTARI": dict(lines=[line(quantity="3", price="50.00", total="100.00")]),
    "SATIR_SAYISI": dict(line_count=2),
    "SATIR_TOPLAMI": dict(line_extension="110.00"),
    "VERGISIZ_TUTAR": dict(allowance_total="10.00"),
    "VERGI_TOPLAMI": dict(tax_total="18.00"),
    "ODENECEK_TUTAR": dict(payable="121.00"),
    "TEVKIFAT": dict(type_code="TEVKIFAT"),
    "KUR": dict(currency="EUR"),
}


@pytest.mark.parametrize("rule", FLAWED)
def test_each_flaw_is_reported_once_and_alone(rule):
    assert codes(**FLAWED[rule]) == [rule]


def test_wrong_vat_amount():
    changes = dict(taxes=[tax(amount="18.00")], tax_total="18.00", tax_inclusive="118.00", payable="118.00")
    assert codes(**changes) == ["VERGI_TUTARI"]


def test_wrong_tax_inclusive_amount():
    assert codes(tax_inclusive="118.00", payable="118.00") == ["VERGILI_TUTAR"]


def test_zero_vat_needs_a_reason_except_on_returns():
    changes = dict(taxes=[tax(percent="0", amount="0")], tax_total="0", tax_inclusive="100.00", payable="100.00")
    assert codes(**changes) == ["ISTISNA"]
    assert codes(type_code="IADE", **changes) == []


def test_future_date():
    tomorrow = date.today() + timedelta(days=1)
    assert codes(issue_date=tomorrow.isoformat(), number=f"ABC{tomorrow.year}000000001") == ["TARIH"]


def test_year_in_the_number_differs_from_the_date():
    [finding] = check_invoice(parse(number="ABC2025000000001"))
    assert (finding.rule, finding.severity) == ("FATURA_NO", "UYARI")


def test_totals_are_left_alone_when_income_tax_is_withheld():
    taxes = [tax(), tax(code="0003", percent="20", amount="20.00")]
    assert codes(taxes=taxes, tax_total="0", payable="100.00") == []


def test_missing_amounts_do_not_raise():
    assert codes(line_extension="", tax_exclusive="", tax_inclusive="x", payable="NaN") == []


def test_message_names_the_line_and_both_amounts():
    [finding] = check_invoice(parse(lines=[line(quantity="30", price="50.00", total="100.00")]))
    assert finding.message == "1. satır (Kalem 1): 1.500,00 olmalı, 100,00 yazılmış"


def test_duplicates():
    first = parse("a.xml")
    same_uuid = parse("b.xml", number="ABC2026000000002", uuid=first.uuid.upper())
    same_number = parse("c.xml", uuid="00000000-0000-4000-8000-000000000001")
    other_supplier = parse("d.xml", supplier="7750409379", uuid="00000000-0000-4000-8000-000000000002")
    findings = find_duplicates([first, same_uuid, same_number, other_supplier])
    assert [(f.source, f.rule) for f in findings] == [("b.xml", "MUKERRER"), ("c.xml", "MUKERRER")]
    assert all("a.xml" in f.message for f in findings)


def test_an_identical_copy_is_reported_once():
    assert len(find_duplicates([parse("a.xml"), parse("b.xml")])) == 1
