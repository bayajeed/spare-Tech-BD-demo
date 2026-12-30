"""Addresses: how an address is shown, the postal form that follows its country, and the fields an invoice address
needs but a shipping address does not."""

import pytest

from lfs.addresses.models import Address
from lfs.addresses.utils import AddressManagement
from lfs.core.models import Country
from lfs.customer.models import Customer

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("shop")]


def address(country="de", **fields):
    values = {"firstname": "Jane", "lastname": "Doe", "line1": "Hauptstr. 1", "city": "Berlin", "zip_code": "10115"}
    values.update(fields)
    return Address.objects.create(country=Country.objects.get(code=country), **values)


def test_the_values_around_the_postal_part_leave_out_empty_ones():
    jane = address(company_name="", phone="030 123", email="")

    assert [(v["attribute"], v["div"]) for v in jane.get_values_before_postal()] == [
        ("firstname", False),
        ("lastname", False),
    ]
    assert [v["value"] for v in jane.get_values_after_postal()] == ["030 123"]


def test_as_html_shows_the_address(request_):
    html = address(company_name="Doe Ltd.").as_html(request_, "invoice")

    for text in ("Jane", "Doe", "Doe Ltd.", "Hauptstr. 1", "10115", "Berlin"):
        assert text in html


def test_the_postal_form_follows_the_country_and_offers_the_shops_countries(request_):
    customer = Customer.objects.create()
    request = request_

    us = AddressManagement(customer, address("us", state="TX"), "invoice").render(request)
    de = AddressManagement(customer, address("de"), "invoice").render(request)

    assert 'name="invoice-state"' in us and 'name="invoice-state"' not in de
    assert 'value="NL"' not in de
    assert 'value="NL"' in AddressManagement(customer, address("de"), "shipping").render(request)


def test_a_null_address_country_uses_the_shop_default_country(request_, shop):
    customer = Customer.objects.create()
    bangladesh = Country.objects.create(code="bd", name="Bangladesh")
    shop.default_country = None
    shop.save(update_fields=["default_country"])
    shop.invoice_countries.set([bangladesh])
    shop.shipping_countries.set([bangladesh])
    address_without_country = Address.objects.create(firstname="Jane", lastname="Doe", city="Dhaka")

    html = AddressManagement(customer, address_without_country, "invoice").render(request_)

    assert 'value="BD" selected' in html


def test_validating_a_new_address_does_not_require_an_existing_country(shop):
    customer = Customer.objects.create()
    bangladesh = Country.objects.create(code="bd", name="Bangladesh")
    shop.invoice_countries.set([bangladesh])
    shop.shipping_countries.set([bangladesh])
    data = {
        "shipping-firstname": "Jane",
        "shipping-lastname": "Doe",
        "shipping-line1": "House 1",
        "shipping-city": "Dhaka",
        "shipping-code": "1200",
        "shipping-country": "BD",
    }

    assert AddressManagement(customer, None, "shipping", data).is_valid()


def test_an_address_without_a_country_is_incomplete(shop):
    customer = Customer.objects.create()
    address_without_country = Address.objects.create(firstname="Jane", lastname="Doe", city="Dhaka")

    assert not AddressManagement(customer, address_without_country, "shipping").is_complete()


@pytest.mark.parametrize(
    "missing, valid", [("invoice-phone", False), ("invoice-email", False), ("shipping-phone", True)]
)
def test_an_invoice_address_needs_phone_and_email_a_shipping_address_not(missing, valid):
    customer = Customer.objects.create()
    data = {
        "invoice-firstname": "Jane",
        "invoice-lastname": "Doe",
        "invoice-line1": "Hauptstr. 1",
        "invoice-city": "Berlin",
        "invoice-code": "10115",
        "invoice-country": "DE",
        "invoice-phone": "030 123",
        "invoice-email": "jane@example.com",
        "shipping-firstname": "Jane",
        "shipping-lastname": "Doe",
        "shipping-line1": "Hauptstr. 1",
        "shipping-city": "Berlin",
        "shipping-code": "10115",
        "shipping-country": "DE",
        "shipping-phone": "030 123",
    }
    del data[missing]
    address_type = missing.split("-")[0]

    assert AddressManagement(customer, address(), address_type, data).is_valid() is valid
