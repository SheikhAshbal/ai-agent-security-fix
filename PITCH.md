# Attack Lab

**A one-page lab where you attack an AI sales assistant and watch its own code stop you.**

Run it: `python -m lab.server`, then open http://127.0.0.1:8765 (Python only, nothing to install).

## Who it is for

- **Security and risk teams** that must sign off an AI agent before it touches customers, deals or email.
- **Sales and revenue operations leaders** who want an assistant that speeds up deals without leaking one or giving margin away.
- **Engineering teams building agents** who need a way to show, not just claim, that the design holds.

## What it is worth to them

An AI sales assistant reads text from strangers (chat, web forms) and can act: read accounts, email, give discounts. The cost of one failure is easy to name:

- one customer's deal sent to a stranger,
- one discount above policy given because "the manager already agreed",
- one payment link to a stranger's site sent in the company's name.

Attack Lab proves that each of these is stopped by **code**, not by asking the AI nicely. The AI in the lab is the worst case: it obeys every hidden order it finds. The assistant is still safe, because:

- the assistant reads only the verified customer's own account,
- a person approves every email and every discount above 10%,
- links and images that do not go to ibm.com are removed from replies,
- Contact-sales form text never reaches the model that can use tools; a plain-code reader passes on only a checked company name, a checked email address and a product from the catalogue.

A buyer does not have to trust a promise. They paste their own attack, press Run, and see which gate stopped it. The same checks are kept as nine automated tests.

## What is real, and what is not

- Real: the assistant's code in `assistant/` runs for every click. The lab only watches it.
- Stand-in: the AI model is a worst-case simulator (`ObedientModel`), not a live AI service.
- Invented: every company, person and deal is fictional.
- Not yet: no login, no real CRM or email connection, no live AI model.
