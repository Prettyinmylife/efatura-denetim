"""Builds small UBL-TR invoices. The defaults describe a correct one; a test changes what it is about."""

HEADER = (
    '<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2" '
    'xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2" '
    'xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">'
)
# Published numbers of public institutions, used here because their check digits are real.
SUPPLIER, CUSTOMER = "1460415308", "7750409379"


def party(tag: str, tax_id: str, scheme: str = "VKN") -> str:
    return (
        f"<cac:{tag}><cac:Party><cac:PartyIdentification>"
        f'<cbc:ID schemeID="{scheme}">{tax_id}</cbc:ID></cac:PartyIdentification>'
        f"<cac:PartyName><cbc:Name>{tag}</cbc:Name></cac:PartyName></cac:Party></cac:{tag}>"
    )


def line(number=1, quantity="2", price="50.00", total="100.00", discount=None) -> str:
    allowance = (
        f"<cac:AllowanceCharge><cbc:ChargeIndicator>false</cbc:ChargeIndicator>"
        f"<cbc:Amount>{discount}</cbc:Amount></cac:AllowanceCharge>"
        if discount
        else ""
    )
    return (
        f"<cac:InvoiceLine><cbc:ID>{number}</cbc:ID><cbc:InvoicedQuantity>{quantity}</cbc:InvoicedQuantity>"
        f"<cbc:LineExtensionAmount>{total}</cbc:LineExtensionAmount>{allowance}"
        f"<cac:Item><cbc:Name>Kalem {number}</cbc:Name></cac:Item>"
        f"<cac:Price><cbc:PriceAmount>{price}</cbc:PriceAmount></cac:Price></cac:InvoiceLine>"
    )


def tax(taxable="100.00", percent="20", amount="20.00", code="0015", exemption="") -> str:
    reason = f"<cbc:TaxExemptionReasonCode>{exemption}</cbc:TaxExemptionReasonCode>" if exemption else ""
    return (
        f"<cac:TaxSubtotal><cbc:TaxableAmount>{taxable}</cbc:TaxableAmount><cbc:TaxAmount>{amount}</cbc:TaxAmount>"
        f"<cbc:Percent>{percent}</cbc:Percent><cac:TaxCategory>{reason}<cac:TaxScheme>"
        f"<cbc:TaxTypeCode>{code}</cbc:TaxTypeCode></cac:TaxScheme></cac:TaxCategory></cac:TaxSubtotal>"
    )


def invoice(
    number="ABC2026000000001",
    uuid="f47ac10b-58cc-4372-a567-0e02b2c3d479",
    type_code="SATIS",
    issue_date="2026-03-15",
    currency="TRY",
    exchange_rate=None,
    supplier=SUPPLIER,
    customer=CUSTOMER,
    customer_scheme="VKN",
    lines=None,
    line_count=None,
    taxes=None,
    tax_total="20.00",
    withholding=None,
    line_extension="100.00",
    tax_exclusive="100.00",
    tax_inclusive="120.00",
    allowance_total=None,
    charge_total=None,
    payable="120.00",
) -> str:
    lines = lines or [line()]
    taxes = taxes or [tax()]
    optional = "".join(
        f"<cbc:{tag}>{value}</cbc:{tag}>"
        for tag, value in (("AllowanceTotalAmount", allowance_total), ("ChargeTotalAmount", charge_total))
        if value
    )
    return "".join(
        [
            HEADER,
            f"<cbc:ProfileID>TICARIFATURA</cbc:ProfileID><cbc:ID>{number}</cbc:ID><cbc:UUID>{uuid}</cbc:UUID>",
            f"<cbc:IssueDate>{issue_date}</cbc:IssueDate><cbc:InvoiceTypeCode>{type_code}</cbc:InvoiceTypeCode>",
            f"<cbc:DocumentCurrencyCode>{currency}</cbc:DocumentCurrencyCode>",
            f"<cbc:LineCountNumeric>{line_count or len(lines)}</cbc:LineCountNumeric>",
            party("AccountingSupplierParty", supplier),
            party("AccountingCustomerParty", customer, customer_scheme),
            f"<cac:PricingExchangeRate><cbc:CalculationRate>{exchange_rate}</cbc:CalculationRate>"
            f"</cac:PricingExchangeRate>"
            if exchange_rate
            else "",
            f"<cac:TaxTotal><cbc:TaxAmount>{tax_total}</cbc:TaxAmount>{''.join(taxes)}</cac:TaxTotal>",
            f"<cac:WithholdingTaxTotal><cbc:TaxAmount>{withholding}</cbc:TaxAmount>"
            f"{tax(taxable='20.00', percent='90', amount=withholding, code='606')}</cac:WithholdingTaxTotal>"
            if withholding
            else "",
            f"<cac:LegalMonetaryTotal><cbc:LineExtensionAmount>{line_extension}</cbc:LineExtensionAmount>"
            f"<cbc:TaxExclusiveAmount>{tax_exclusive}</cbc:TaxExclusiveAmount>"
            f"<cbc:TaxInclusiveAmount>{tax_inclusive}</cbc:TaxInclusiveAmount>{optional}"
            f"<cbc:PayableAmount>{payable}</cbc:PayableAmount></cac:LegalMonetaryTotal>",
            *lines,
            "</Invoice>",
        ]
    )
