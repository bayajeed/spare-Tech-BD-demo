# django imports
from django.forms.models import model_to_dict
from django.template.loader import select_template

# lfs imports
import lfs.core.utils
from lfs.settings import lfs_setting
from lfs.core.models import Country

# django-postal imports
from postal.library import form_factory


class AddressManagement(object):
    """
    Wrapper to manage the postal and the additional address.

    **Attributes:**

    address
        The address, which is managed.

    data
        Data, which is passed to the forms. This is similar to Django's forms
        data parameter.

    initial
        Initial data, which is passed to the forms. This is similar to Django's
        forms initial parameter.

    type
        The type of the address. This is one of ``invoice`` or ``shipping``.
        Based on that different forms can be rendered.

    """

    def __init__(self, customer, address, address_type, data=None, initial=None):
        self.customer = customer
        self.address = address
        self.data = data
        self.type = address_type
        self.initial = initial or self.get_address_as_dict()

    def get_address_as_dict(self):
        """
        Returns the postal address as dictionary.
        """
        if self.address is None:
            return {}
        values = {
            "line1": self.address.line1,
            "line2": self.address.line2,
            "city": self.address.city,
            "state": self.address.state,
            "code": self.address.zip_code,
        }
        if self.address.country_id:
            values["country"] = self.address.country.code.upper()
        return values

    def get_form_model(self):
        """
        Returns the form for the address based on the type of the address.
        """
        if self.type == "invoice":
            return lfs.core.utils.import_symbol(lfs_setting("LFS_INVOICE_ADDRESS_FORM"))
        else:
            return lfs.core.utils.import_symbol(lfs_setting("LFS_SHIPPING_ADDRESS_FORM"))

    def get_countries(self, request):
        """
        Returns available countries for the address based on the type of the
        address.
        """
        shop = lfs.core.utils.get_default_shop(request)
        if self.type == "invoice":
            return shop.invoice_countries.all()
        else:
            return shop.shipping_countries.all()

    def get_country_iso(self, request=None):
        """Return the address country, shop default, or first available country."""
        countries = self.get_countries(request)
        if self.address and self.address.country_id:
            if countries.filter(pk=self.address.country_id).exists():
                return self.address.country.code.upper()

        shop = lfs.core.utils.get_default_shop(request)
        if shop.default_country_id and countries.filter(pk=shop.default_country_id).exists():
            return shop.default_country.code.upper()

        country = countries.first()
        if country is None:
            raise ValueError(f"No {self.type} countries are configured for the shop.")
        return country.code.upper()

    def render(self, request, country_iso=None):
        """
        Renders the postal and the additional address form.
        """
        if country_iso is None:
            country_iso = self.get_country_iso(request)
        if self.data:
            country_iso = self.data.get("%s-country" % self.type) or country_iso

        form_model = form_factory(country_iso)
        initial = self.get_address_as_dict()
        initial.setdefault("country", country_iso)
        postal_form = form_model(initial=initial, data=self.data, prefix=self.type)

        countries = self.get_countries(request)
        postal_form.fields["country"].choices = [(c.code.upper(), c.name) for c in countries]

        address_form_model = self.get_form_model()
        address_form = address_form_model(instance=self.address, data=self.data, prefix=self.type, initial=self.initial)

        templates = ["lfs/addresses/address_form.html"]
        templates.insert(0, "lfs/addresses/%s_address_form.html" % self.type)
        template = select_template(templates)

        return template.render(
            {
                "postal_form": postal_form,
                "address_form": address_form,
            },
            request,
        )

    def is_valid(self):
        """
        Returns True if the postal and the additional form is valid and the country is one the shop invoices or
        ships to (by the type of the address).
        """
        if self.data:
            country_iso = self.data.get("%s-country" % self.type) or self.get_country_iso()
        else:
            country_iso = self.get_country_iso()
        form_model = form_factory(country_iso)
        postal_form = form_model(data=self.data, initial=self.get_address_as_dict(), prefix=self.type)
        # Only the countries the shop serves for this type, as offered by render; a forged one is refused.
        postal_form.fields["country"].choices = [(c.code.upper(), c.name) for c in self.get_countries(None)]

        address_form_model = self.get_form_model()
        address_form = address_form_model(data=self.data, instance=self.address, prefix=self.type)

        return postal_form.is_valid() and address_form.is_valid()

    def is_complete(self) -> bool:
        """
        Returns True if the stored address passes the same forms as is_valid, i.e. the customer has entered it in
        the checkout's addresses step; False for a missing address or one with a required field left empty.
        """
        if self.address is None or self.address.country_id is None:
            return False
        data = {**model_to_dict(self.address), **self.get_address_as_dict()}
        postal_form = form_factory(data["country"])(data=data)
        postal_form.fields["country"].choices = [(c.code.upper(), c.name) for c in self.get_countries(None)]
        address_form = self.get_form_model()(data=data, instance=self.address)
        return postal_form.is_valid() and address_form.is_valid()

    def save(self):
        """
        Saves the postal and the additional form.
        """
        self.address.line1 = self.data.get("%s-line1" % self.type)
        self.address.line2 = self.data.get("%s-line2" % self.type)
        self.address.city = self.data.get("%s-city" % self.type)
        self.address.state = self.data.get("%s-state" % self.type)
        self.address.zip_code = self.data.get("%s-code" % self.type)

        try:
            country = Country.objects.get(code__iexact=self.data.get("%s-country" % self.type))
            self.address.country = country
        except Country.DoesNotExist:
            pass

        self.address.customer = self.customer
        self.address.save()

        address_form_model = self.get_form_model()
        address_form = address_form_model(data=self.data, instance=self.address, initial=self.initial, prefix=self.type)
        address_form.save()
