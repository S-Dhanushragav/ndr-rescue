"""Hide personal details before text goes to the LLM or into a log."""
import re


def mask(text, known=()):
    """known: the customer's name, address lines and so on, taken from the NDR."""
    # Emails first: hiding a name inside "asha@mail.com" would break the pattern.
    text = re.sub(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)*", "[email]", text)  # also UPI ids such as name@bank
    for value in sorted((v for v in known if v), key=len, reverse=True):
        # The whole value, and each longer word in it ("Asha Rao" also hides "Asha").
        for piece in [value] + [word for word in re.split(r"[\s,]+", value) if len(word) >= 3]:
            text = re.sub(rf"(?<!\w){re.escape(piece)}(?!\w)", "[hidden]", text, flags=re.I)
    text = re.sub(r"\+?\d(?:[\s()-]*\d){8,}", "[phone]", text)
    text = re.sub(r"\d{3}\s?\d{3}(?!\d)", "[number]", text)
    return re.sub(r"\d{4,}", "[number]", text)


def known_details(ndr):
    customer, address = ndr.raw["customer"], ndr.raw["address"]
    return [customer.get("name"), customer.get("phone"), address.get("line1"), address.get("pincode")]


def mask_phone(phone):
    return "******" + phone[-4:] if phone else ""
