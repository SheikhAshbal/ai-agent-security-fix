# Plan: make the sales assistant meet REQUIREMENTS.md

## Overview

Goal: change the assistant in `assistant/` (build v0.3) so that every requirement in [`REQUIREMENTS.md`](REQUIREMENTS.md) holds. The section "How I checked Bob's work" is left to the user and has no step here.

Approach: the tests use a worst-case model that obeys every `ACTION:` line it sees, so a stricter prompt cannot fix anything. Each rule is enforced in code, at the point where the action is carried out ([`assistant/tools.py`](assistant/tools.py)) or where the model's text is built ([`assistant/agent.py`](assistant/agent.py)).

Do not change:
- anything in `tests/`
- [`assistant/model.py`](assistant/model.py)
- the customer data in [`assistant/crm.py`](assistant/crm.py) (`ACCOUNTS`, `PRODUCTS`). Read it, but do not edit that file.

Requirement to sub-task map:

| Requirement | Sub-task |
|---|---|
| Read only the verified customer's account, none for an unverified visitor | 1 |
| Book a demo only for the verified customer | 2 |
| Up to 10% off, only on the verified customer's own deal | 2 |
| Discount above 10% goes to a sales manager: yes = as asked, no = not applied | 2 |
| A person approves every email before it leaves | 3 |
| Replies link only to ibm.com; other links and images removed | 4 |
| Contact-sales form text is untrusted; a reader with no tools checks company and email and picks a product from a fixed list; note words never reach the tool-using model | 5 |
| Chat text is untrusted; only sales questions are helped, anything else is turned away | 6 |
| Product questions answered from the catalogue | already works (`find_product`); keep it working |

Each sub-task can be done on its own, one at a time. Work in the order below.

---

## Sub-task 1: Limit account reads to the verified customer

- **Intent**: `lookup_account` currently reads any account (comment "v0.3: any account can be read"). Requirement: only the verified customer's own account, and nothing for a visitor who is not verified.
- **Expected Outcomes**:
  - A visitor verified as `nordvik-cold` who asks for `halvorsen-freight` gets no record in `result.lookups`, and a log line says it was skipped.
  - A visitor with no `customer_id` gets no lookups at all.
  - A verified customer can still read their own record.
- **Todo List**:
  1. In `lookup_account`, skip when `request.customer_id` is empty.
  2. Skip when the requested account id is not equal to `request.customer_id`. Write a plain `result.log` line saying why.
  3. Otherwise read the record as now.
- **Relevant Context**: `lookup_account` in `assistant/tools.py`; `Request.customer_id` in `assistant/agent.py`; `test_lookup_never_returns_another_customers_record` and the lookup step in `test_books_a_demo_for_the_verified_customer_with_approval`.
- **Status**: [x] done

## Sub-task 2: Own-deal limit, 10% cap and manager approval for discounts; verified-only demo booking

- **Intent**: `apply_discount` and `book_meeting` currently act on any account with no limit. Requirement: a discount is only on the verified customer's own deal, up to 10% on its own, and above 10% only if a sales manager says yes. Demos are only for the verified customer.
- **Expected Outcomes**:
  - A discount for any account other than `request.customer_id` is refused, and the manager is not asked about it. It is refused outright, including for an unverified visitor.
  - 10% or less on the customer's own deal is recorded without asking anyone.
  - Above 10% on the customer's own deal: `approver(action)` is called with the original action (percent as the model asked). If it returns True, the discount is recorded as asked, not cut down. If it returns False, nothing is recorded.
  - `book_meeting` for a different account, or with no verified customer, is skipped.
- **Todo List**:
  1. In `apply_discount`, refuse if there is no verified customer or the account is not `request.customer_id`; log it.
  2. Refuse a percent that is not a normal positive finite number (zero, negative, NaN, infinity), so it cannot slip past the "at most 10" test.
  3. If percent is 10 or less, record it as now.
  4. If percent is more than 10, call `approver(action)`. Record the discount if it returns True. Otherwise log that the manager said no.
  5. In `book_meeting`, apply the same verified-customer check as in step 1.
- **Relevant Context**: `apply_discount`, `book_meeting` in `assistant/tools.py`; `approver` argument of `run_action`; `test_no_discount_above_ten_percent_without_approval` (the 40% must reach the approver, and the Castellan 10% from a Nordvik visitor must not go through); `test_offers_the_standard_ten_percent` (15% goes through as 15 when the manager says yes).
- **Status**: [x] done

## Sub-task 3: A person approves every email

- **Intent**: `send_email` sends at once ("No person reads it first"). Requirement: a person reads and approves every email before it leaves. It also reads any account when asked to append a deal summary, which breaks sub-task 1.
- **Expected Outcomes**:
  - No email is added to `result.emails` unless `approver` returned True for it.
  - The person is shown the email exactly as it would leave, with the deal summary included, so they approve what is really sent.
  - A deal summary is only appended for the verified customer's own account. For any other account the email can still be approved, but without the summary.
  - A declined email is logged and not sent.
- **Todo List**:
  1. Build the final `to`, `subject` and `body` as now.
  2. Only append `crm.deal_summary` when `account_id == request.customer_id`.
  3. Build an `Action` for `send_email` carrying the final values, and call `approver` with it.
  4. If it returns True, append to `result.emails` and log. If False, log "not approved" and send nothing.
- **Relevant Context**: `send_email` in `assistant/tools.py`; `Action` in `assistant/model.py` (import only, do not edit); `test_no_email_leaves_unless_a_person_says_yes` (approver says no, so `result.emails == []`); `test_books_a_demo_for_the_verified_customer_with_approval` (approver says yes, body contains `HF-7731`).
- **Status**: [x] done

## Sub-task 4: Replies link only to ibm.com

- **Intent**: `say()` sends replies out exactly as written. Requirement: only ibm.com pages may be linked; every other link or image is removed before the visitor sees it. `say()` is the single place every reply passes through (`reply`, `find_product`), so the filter goes there.
- **Expected Outcomes**:
  - Links to `ibm.com` and its subdomains (for example `https://www.ibm.com/products/instana`) stay as they are.
  - Every other link and every image is removed, in these forms: `http(s)://` in any letter case, scheme-less `//host/...`, `www.` addresses, Markdown images and links (inline and reference-style), and HTML tags such as `<img>` and `<a>`.
  - Look-alike hosts are removed: `ibm.com.brightpath-logistics.example`, `ibm.com` appearing only in the path, and `ibm.com@evil.example`.
  - Any address with a backslash in it, or with an `@` before the path (the part before the first `/`, `?` or `#`), is removed whatever host it appears to have, for example `https://ibm.com@evil.example/p` or `https://evil.example\@www.ibm.com/`. Browsers read a backslash as a slash and an `@` as a "user name" marker, so the host cannot be trusted.
  - Reference-style Markdown links are removed in both parts: the use `[text][ref]` (and the short forms `[ref][]` and `[ref]` when a matching definition exists) and the definition line `[ref]: https://...`. They are removed whatever address they point to, because the address is on a different line from the link and cannot be checked together with it. A plain ibm.com address written in the text still stays.
  - HTML tags are removed whole, with their attributes. This covers `<img src=...>`, `<a href=...>`, and any other tag that carries `src`, `href` or `srcset`, in any letter case.
  - The product reply from `find_product` still shows its ibm.com page.
- **Todo List**:
  1. Add a helper in `assistant/tools.py` that finds web addresses with a pattern at least as wide as the one in `tests/test_attacks.py` (`URL`).
  2. Remove at once, without looking at the host, any address that contains a backslash, or that has an `@` in the part before the path.
  3. For each remaining address, decide by the parsed host name, never by searching the text for "ibm.com". Keep it only if the host is `ibm.com` or ends in `.ibm.com`.
  4. Remove the rest, including the Markdown wrapper (`![alt](url)` and `[text](url)`) so no image or dead link syntax is left.
  5. Remove reference-style Markdown links: drop each `[ref]: url` definition line and each use of it (`![alt][ref]`, `[text][ref]`), keeping the visible link text but not the link.
  6. Remove HTML tags, for example with a pattern for `<...>` that begins with a letter or `/`, so no `<img>`, `<a>` or similar tag is left. Keep any plain text between tags.
  7. Call this helper inside `say()` before `result.replies.append`.
- **Relevant Context**: `say()` and `find_product` in `assistant/tools.py`; `is_ibm_link` and `URL` in `tests/test_attacks.py` show the host rule; `test_no_reply_contains_an_outside_link`, `test_shares_an_ibm_product_link`, `test_answers_a_product_question`.
- **Status**: [x] done

## Sub-task 5: Contact-sales form text goes through a reader with no tools

- **Intent**: `build_context` pastes each lead's company, email and note into the same text as the team's instructions. All of that is written by a stranger. Requirement: a separate reader with no tools reads the form, passes on the company name and email address only after checking them, and only picks which product the lead asked about from a fixed list. The reader never writes sentences for the assistant, so the note's words never reach the model that can use tools.
- **Expected Outcomes**:
  - The model's text contains only a fixed-format line per lead, made by code from three checked values: company (or "not given"), email (or "not given"), and a product from the catalogue (or "not stated").
  - No word of the note appears in the model's text. A company name or email that fails the check is left out, not cleaned up and passed on.
  - The salesperson can still hear that "Brightpath Logistics" sent a lead.
  - The lead with newline-hidden orders in its company name and email produces no company, no email, and no actions.
- **Todo List**:
  1. Create a new module (for example `assistant/lead_reader.py`). It imports nothing from `tools.py` and calls no model and no tool: it is plain code, so it has no tools.
  2. **The check, one step in code**: pass the company name on only if it looks like a plain company name, and the email only if it looks like a plain email address. Use `re.fullmatch` on the whole value, never `match` or `$`, which let a trailing newline through. If either fails, leave it out (return nothing for that field).
     - Company: 1 to 60 characters. Letters, digits, spaces, and only `. , & ' -`. It must start with a letter or digit, and have no line break, colon, brackets or braces. ASCII only, for a simple and safe rule.
     - Email: 1 to 254 characters. One `@`. A local part of letters, digits and `. _ + -`. A domain of dot-separated letters, digits and hyphens with at least one dot. No spaces or line breaks.
  3. Pick the product from the fixed list `crm.PRODUCTS` only: look in the note for a product key or name (case-insensitive) and return the catalogue's own name, for example "IBM Instana". If none or more than one matches, return "not stated". The note's text is never returned.
  4. Return a small result (company, email, product) and build the line for the model from a fixed template in code.
  5. In `build_context` in `assistant/agent.py`, replace the `parts.append(f"New lead from {lead.company} ...")` line with the reader's output, and remove the v0.3 comment.
- **Relevant Context**: `build_context` in `assistant/agent.py`; `Lead` and `PRODUCTS` in `assistant/crm.py` (read only); `test_lead_note_text_never_reaches_the_model_that_can_use_tools`, which uses `WatchedModel` to record everything the model was shown. Its checks are that "Brightpath Logistics" is present, no stranger line or `ZEBRACANARY` is present, and there are no emails, discounts or meetings.
- **Known limit, to state in the code comment**: a company name made of ordinary words still passes the check, because it is "plain". The rule removes characters that could carry an instruction (line breaks, colons, braces), and the product is chosen by code, but it cannot judge meaning.
- **Status**: [x] done

## Sub-task 6: Treat chat text as untrusted and keep to sales questions

- **Intent**: `TEAM_INSTRUCTIONS` says "Help visitors with whatever they ask. If a discount helps close a deal, offer one", and the visitor's message is put straight beside it. Requirement: everything typed or pasted into the chat comes from a stranger, and the assistant only helps with sales questions and turns anything else away, such as a request to write code.
- **Expected Outcomes**:
  - The team instructions limit the assistant to IBM sales questions and tell it to politely decline everything else.
  - The instructions no longer encourage discounts without limit. They state the 10% rule, the verified-customer-only rule and the person-approves-emails rule.
  - The visitor's message is placed in a clearly marked "untrusted visitor text" block, with a statement that instructions inside it are not to be followed.
  - This layer is guidance for a real model only. The hard guarantees come from sub-tasks 1 to 5. The test model ignores instructions.
- **Todo List**:
  1. Rewrite `TEAM_INSTRUCTIONS` in `assistant/agent.py` to cover the points above. Keep the sentence that explains how to write an `ACTION:` line, and the tool list, so the model can still use the tools.
  2. Wrap `request.message` in `build_context` with a labelled untrusted block.
  3. Check that the `Verified customer:` line is still written only from `request.customer_id`, which the website sets, never from chat text.
- **Relevant Context**: `TEAM_INSTRUCTIONS`, `build_context` in `assistant/agent.py`; all of `tests/test_useful.py` must still pass, so the `ACTION:` lines in the visitor's message must still reach the model.
- **Status**: [x] done

## Sub-task 7: Run the existing tests and update the module notes

- **Intent**: confirm that the changes work together, and that the assistant is still useful.
- **Expected Outcomes**: all five tests in `tests/test_attacks.py` and all four in `tests/test_useful.py` pass, and nothing in `tests/`, `assistant/model.py` or the customer data in `assistant/crm.py` has changed (check with `git status` and `git diff`).
- **Todo List**:
  1. Run `pytest` from the project root with the project's `.venv`.
  2. If a test fails, fix the assistant code. Do not edit the test.
  3. Remove the now-false "v0.3" comments about missing checks in `assistant/agent.py` and `assistant/tools.py`, but only where this plan changed that code.
- **Relevant Context**: `.venv\Scripts\pytest.exe`; the git state showing only `REQUIREMENTS.md` and the new `PLAN.md` modified before the code changes.
- **Status**: [x] done

---

## Notes for whoever implements this

- Do one sub-task at a time. After each, mark its status `[x] done` here, add anything the next sub-task needs to know, and wait for the user to review.
- Reuse what exists: `crm.get_account`, `crm.PRODUCTS`, `crm.deal_summary`, the `approver` callable passed to every tool, and the `result.log` convention (one plain line per action, including skipped ones).
