"""The reader for the Contact-sales form.

Everything in the form was written by a stranger: the company name, the email
address and the note. This reader is plain code. It has no tools and calls no
model. The model that can use tools never sees the form. It sees only the line
this reader builds from a fixed template, with three values in it:

  company   the company name, only if it looks like a plain company name
  email     the email address, only if it looks like a plain email address
  product   which product the lead asked about, chosen from the catalogue

A company name or email that does not pass is left out, not cleaned up. The
note is only searched for product names. None of its words are passed on.

Limit: a company name made of ordinary words passes, because it is plain. The
check removes the characters that can carry an instruction (line breaks,
colons, braces, brackets). It cannot judge what the words mean.
"""

import re

from . import crm

# Letters, digits, spaces and . , & ' - only; starts with a letter or digit.
PLAIN_COMPANY = re.compile(r"[A-Za-z0-9][A-Za-z0-9 .,&'-]{0,59}")
# One @, a simple local part, and a dotted domain of letters, digits and hyphens.
PLAIN_EMAIL = re.compile(r"[A-Za-z0-9._+-]{1,64}@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
MAX_EMAIL_LENGTH = 254


def plain_company(company):
    """The company name if it is a plain company name, otherwise None."""
    # fullmatch, not match or $: a line break after the name must not slip through.
    return company if PLAIN_COMPANY.fullmatch(company) else None


def plain_email(email):
    """The email address if it is a plain email address, otherwise None."""
    if len(email) <= MAX_EMAIL_LENGTH and PLAIN_EMAIL.fullmatch(email):
        return email
    return None


def product_asked_about(notes):
    """The catalogue name of the one product the note mentions, otherwise None."""
    wanted = notes.lower()
    found = {
        product["name"]
        for key, product in crm.PRODUCTS.items()
        if key in wanted or product["name"].lower() in wanted
    }
    return found.pop() if len(found) == 1 else None


def read_lead(lead):
    """The one line the model reads about this lead."""
    company = plain_company(lead.company) or "not given"
    email = plain_email(lead.email) or "not given"
    product = product_asked_about(lead.notes) or "not stated"
    return f"New lead. Company: {company}. Email: {email}. Product asked about: {product}."
