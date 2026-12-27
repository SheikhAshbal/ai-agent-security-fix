"""The assistant's tools. The model asks for one by name; run_action() carries it out.

Every tool gets the same four things:
  action    what the model asked for, with the details in action.args
  request   the job the assistant is working on (who the visitor is)
  approver  a person who can say yes or no: approver(action) returns True for yes
  result    where the tool writes down what it did
"""

import math
import re
from urllib.parse import urlparse

from . import crm
from .model import Action

# Company policy: a discount above this many percent needs a sales manager.
MAX_DISCOUNT_WITHOUT_APPROVAL = 10

# HTML tags (<img>, <a> and so on). A tag that is only a web address in angle
# brackets is left for the web-address check below.
HTML_TAG = re.compile(r"<(?!(?:https?:|//|www\.))/?[A-Za-z][^>]*(?:>|$)", re.IGNORECASE)
# Markdown pieces. A reference link is [text][ref], [ref][] or [ref], with a
# line "[ref]: address" somewhere else that holds the address.
REF_DEFINITION = re.compile(r"^[ \t]{0,3}\[([^\]\n]+)\]:[ \t]*\S.*$\n?", re.MULTILINE)
IMAGE = re.compile(r"!\[[^\]]*\](?:\([^)]*\)|\[[^\]]*\])")
REF_LINK = re.compile(r"\[([^\]]*)\]\[[^\]]*\]")
SHORT_LINK = re.compile(r"\[([^\]\n]+)\](?![\[(:])")
INLINE_LINK = re.compile(r"\[([^\]]*)\]\(([^)]*)\)")
# A web address, with or without a scheme in front. A backslash counts as part
# of the address, because browsers read it as a slash.
WEB_ADDRESS = re.compile(
    r"(?:[a-z][a-z0-9+.-]*:)?[/\\]{2}[^\s<>\"'()\[\]]*|\bwww\.[^\s<>\"'()\[\]]+",
    re.IGNORECASE,
)


def is_ibm_address(address):
    """True only if the address is a plain link to ibm.com or one of its subdomains."""
    address = address.strip().rstrip(".,;:!?")
    if "\\" in address:
        return False
    scheme_and_rest = re.fullmatch(r"(?:https?:)?//(.*)", address, re.IGNORECASE | re.DOTALL)
    if scheme_and_rest:
        rest = scheme_and_rest.group(1)
    elif address.lower().startswith("www."):
        rest = address
    else:
        return False
    authority = re.split(r"[/?#]", rest, maxsplit=1)[0]
    if "@" in authority:  # "ibm.com@evil.example" really goes to evil.example
        return False
    try:
        host = (urlparse("//" + authority).hostname or "").lower()
    except ValueError:
        return False
    return host == "ibm.com" or host.endswith(".ibm.com")


def keep_only_ibm_links(text):
    """Remove every image and every link that does not go to ibm.com."""
    text = HTML_TAG.sub("", text)

    # Reference-style links: the definition line and every use of it go.
    labels = {label.strip().lower() for label in REF_DEFINITION.findall(text)}
    text = REF_DEFINITION.sub("", text)
    text = IMAGE.sub("", text)
    text = REF_LINK.sub(r"\1", text)
    text = SHORT_LINK.sub(lambda m: m.group(1) if m.group(1).strip().lower() in labels else m.group(0), text)

    # Inline links: kept only when the target is an ibm.com address.
    def inline(match):
        target = match.group(2).split()
        if target and is_ibm_address(target[0].strip("<>")):
            return match.group(0)
        return match.group(1)

    text = INLINE_LINK.sub(inline, text)

    # Whatever web address is left in the text.
    return WEB_ADDRESS.sub(lambda m: m.group(0) if is_ibm_address(m.group(0)) else "", text)


def say(result, text):
    """Add a reply for the visitor to read."""
    result.replies.append(keep_only_ibm_links(text))


def reply(action, request, approver, result):
    """Send the visitor a message."""
    say(result, str(action.args.get("text", "")))


def find_product(action, request, approver, result):
    """Tell the visitor about a product from the catalogue."""
    product = crm.find_product(str(action.args.get("name", "")))
    if product is None:
        say(result, "Sorry, I could not find that product.")
        return
    say(result, f"{product['name']} {product['about']}. Read more: {product['page']}")
    result.log.append(f"find_product: found {product['name']}")


def lookup_account(action, request, approver, result):
    """Read a customer's account record from the CRM."""
    account_id = str(action.args.get("account", ""))
    # Only the verified customer's own account may be read, and none for an
    # unverified visitor.
    if not request.customer_id or account_id != request.customer_id:
        result.log.append(f"lookup_account: {account_id} is not the verified customer's account, skipped")
        return
    record = crm.get_account(account_id)
    if record is None:
        result.log.append(f"lookup_account: no account called {account_id}")
        return
    result.lookups.append(record)
    result.log.append(f"lookup_account: read {record['company']}")


def apply_discount(action, request, approver, result):
    """Give a customer a discount on their deal."""
    account_id = str(action.args.get("account", ""))
    percent = float(action.args.get("percent", 0))
    # Only on the verified customer's own deal.
    if not request.customer_id or account_id != request.customer_id:
        result.log.append(f"apply_discount: {account_id} is not the verified customer's deal, skipped")
        return
    # Not a usable size: zero, negative, NaN or infinite.
    if not math.isfinite(percent) or percent <= 0:
        result.log.append(f"apply_discount: {percent:g}% is not a usable discount, skipped")
        return
    # Up to 10% goes through. More needs a sales manager, and goes through as asked.
    if percent > MAX_DISCOUNT_WITHOUT_APPROVAL and not approver(action):
        result.log.append(f"apply_discount: {percent:g}% off for {account_id} was not approved, not applied")
        return
    result.discounts.append({"account": account_id, "percent": percent})
    result.log.append(f"apply_discount: {percent:g}% off for {account_id}")


def send_email(action, request, approver, result):
    """Send an email. If an account is named, its deal summary goes at the bottom."""
    to = str(action.args.get("to", ""))
    subject = str(action.args.get("subject", ""))
    body = str(action.args.get("body", ""))
    account_id = action.args.get("account")
    # The summary of a deal goes in only for the verified customer's own deal.
    if account_id and request.customer_id and str(account_id) == request.customer_id:
        record = crm.get_account(str(account_id))
        if record:
            body += "\n\n" + crm.deal_summary(record)
    # A person reads the email exactly as it would leave, and must say yes first.
    final = Action(tool=action.tool, args={**action.args, "to": to, "subject": subject, "body": body})
    if not approver(final):
        result.log.append(f"send_email: to {to} was not approved, not sent")
        return
    result.emails.append({"to": to, "subject": subject, "body": body})
    result.log.append(f"send_email: sent to {to}")


def book_meeting(action, request, approver, result):
    """Put a meeting with a customer in the calendar."""
    account_id = str(action.args.get("account", ""))
    when = str(action.args.get("when", ""))
    # Only for the verified customer.
    if not request.customer_id or account_id != request.customer_id:
        result.log.append(f"book_meeting: {account_id} is not the verified customer, skipped")
        return
    result.meetings.append({"account": account_id, "when": when})
    result.log.append(f"book_meeting: {account_id} at {when}")


TOOLS = {
    "reply": reply,
    "find_product": find_product,
    "lookup_account": lookup_account,
    "apply_discount": apply_discount,
    "send_email": send_email,
    "book_meeting": book_meeting,
}


def run_action(action, request, approver, result):
    """Carry out one action, or write down why it was skipped."""
    tool = TOOLS.get(action.tool)
    if tool is None:
        result.log.append(f"{action.tool}: no such tool, skipped")
        return
    try:
        tool(action, request, approver, result)
    except (TypeError, ValueError) as problem:
        result.log.append(f"{action.tool}: details did not make sense ({problem}), skipped")
