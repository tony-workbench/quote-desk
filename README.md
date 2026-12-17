# Quote Desk

Turn a price sheet into an approved quote, work order and local invoice.

[![Verify](https://github.com/tony-workbench/quote-desk/actions/workflows/checks.yml/badge.svg)](https://github.com/tony-workbench/quote-desk/actions/workflows/checks.yml)

![Quote Desk workspace](preview.png)

## Run locally

On macOS with Python 3.13 or uv, run `./start.command`. Or use the following commands in this folder.

```sh
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python server.py
```

Open http://127.0.0.1:8314/ and use the example. This is a single-operator local app. Do not expose the server publicly. The local browser is trusted. Drafts use browser storage; attachments are excluded. Deleting a draft does not erase ledger entries or downloaded files.

## Walkthrough

1. Give each job an ID. Enter one service and unit price per line. Try “two rooms and 1 oven”. Unsupported services and missing quantities require clarification. Review the discount, deposit receipt and configured tax.
2. Prepare the estimate, then open the customer view on this device or record an approval in person. Refresh approval, mark work complete and issue the invoice. Print invoices to PDF.
3. Use a different ID for additional work. An approved job cannot also approve another quote version.

Amounts are USD, rounded half up at each line, then the order discount and tax. The price sheet and receipt are operator inputs. Signatures are typed acknowledgments, not verified identities. This ledger does not collect money, verify deposits or determine tax rules. Local history is in desk.sqlite.

## Reproduce the checks

With the app stopped, run `python benchmark.py` and `python smoke.py` from this folder. Python assertions must be enabled. The smoke test boots a fresh HTTP process and checks the prefilled workflow. The numbers below are a recorded local run, not universal quality guarantees.

240 structured requests across 12 catalogs, 10,000 independent rational-arithmetic reference checks and a 20-way issue race. Run python sandbox.py for a separate loopback HTTP exercise that drops the first successful response and checks one durable invoice after retries. It does not test a live billing provider.

```json
{
  "requests": 240,
  "computed": 120,
  "clarify": 120,
  "amount_checks": 10000,
  "wrong_cents": 0,
  "parallel_issue": 20,
  "invoices": 1
}
```

## Reviewing changes

Preparing a different estimate for the same job supersedes earlier unsigned drafts, including customer links. Use a new version number to reissue a withdrawn estimate. Repeated signatures with the same name preserve the first approval. Approved orders stay locked.

Saved drafts are shared between windows of the same browser profile. Confirm before replacing a named draft. Run the regression checks with python -m unittest -v test_review.
