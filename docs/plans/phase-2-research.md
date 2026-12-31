# Phase 2 research: how Shopify brands keep their policies

Done 2026-12-26, for the policy intake plan in [phase-2-tracker.md](phase-2-tracker.md).

## 1. What real stores do

I read the public home page and four standard policy pages of 24 D2C brands (Indian and US). 21 were
readable Shopify stores; the numbers below are out of those 21. It is a hand-picked sample, so treat
the numbers as a guide, not as market data.

| Standard Shopify page | Has real text | Page exists but is empty | No page |
|---|---|---|---|
| `/policies/refund-policy` | 19 | 0 | 2 |
| `/policies/shipping-policy` | 11 | 7 | 3 |
| `/policies/contact-information` | 7 | 9 | 5 |
| `/policies/terms-of-service` | 19 | 0 | 2 |

- **12 of 21** also link their own pages for returns, shipping or cancellation (`/pages/...`), so the
  standard page is often not the only version. Two versions can disagree.
- **12 of 21** link an FAQ or help page from the home page.
- **5 of 21** link a separate returns app or portal (Return Prime, Loop, ClickPost and similar).
- An empty policy page still answers "200 OK" with only its title. The importer must treat that as missing.

What the 19 refund pages talk about (keyword count, not read line by line):

| Fact | Pages | | Fact | Pages |
|---|---|---|---|---|
| A number of days or hours | 19 | | Damaged or defective items | 11 |
| How long the refund takes | 15 | | Exchanges | 11 |
| Return shipping or fees | 13 | | Item condition (unused, tags) | 8 |
| How the refund is paid | 13 | | Items that can't be returned | 8 |
| | | | Cancellation | 8 |
| | | | Photo or video proof | 5 |

Real rules are rarely a single number. Examples from the pages:

- Snitch: 7 days, and ₹100 is taken off the refund once per order.
- Mamaearth: 7 days for a wrong or expired item, but 2 days for a damaged or missing one.
- Nicobar: 15 days, store credit only, no refunds.
- Suta: items bought in a sale get store credit only.
- SUGAR: cash-on-delivery orders are refunded another way than prepaid ones.

## 2. What Shopify itself stores

| What | Where the owner sets it | How we can read it |
|---|---|---|
| Written policies: refund, shipping, contact, terms, privacy, legal, subscription | Settings → Policies | Public pages, or `shopPolicies` with the `read_legal_policies` permission |
| Return rules: accepts returns, window in days, counted from when, per market | Settings → Policies → Return and cancellation rules | `returnPolicyProfiles`, same permission, API version 2026-10 or later |
| Return shipping cost, restocking fee, final-sale items | Same screen | Not among the return-rule fields I found in the API, so read them from the text or ask |
| Custom pages: FAQ, About, own return page | Online Store → Pages | Public pages, or `pages` with `read_content` or `read_online_store_pages` |

Shopify's written policy and its return rules are separate, and Shopify tells owners to check that they
match. A mismatch is something we can catch for them.

## 3. What other support bots ask for

| Product | What it takes | What we learn |
|---|---|---|
| Gorgias AI Agent | Syncs the store website by itself; also single links, documents, hand-written guidance | Start from the website, not from an upload form |
| Tidio Lyro | A link or whole site (up to 60 pages), question-and-answer pairs, answers to questions it missed | Let owners fill gaps from real questions |

In July 2026 Gorgias cut website re-syncs from daily to once every 30 days, because Shopify put stricter
limits on outside tools that read store pages. So: read a handful of policy pages, not the whole site,
and use the Shopify connection when there is one.

Neither page I read describes turning a policy into a short list of rules that the owner confirms. That
is what Resolv can do differently.

## Sources

- [Shopify: adding store policies](https://help.shopify.com/en/manual/checkout-settings/refund-privacy-tos)
- [Shopify: return and cancellation rules](https://help.shopify.com/en/manual/fulfillment/managing-orders/returns/return-rules)
- [Shopify API: ShopPolicy](https://shopify.dev/docs/api/admin-graphql/latest/objects/ShopPolicy)
- [Shopify API: ReturnPolicyProfile](https://shopify.dev/docs/api/admin-graphql/2026-10/objects/ReturnPolicyProfile)
- [Shopify API: return rules](https://shopify.dev/docs/api/admin-graphql/2026-10/objects/ReturnPoliciesReturnRules)
- [Shopify API: Page](https://shopify.dev/docs/api/admin-graphql/2026-10/objects/Page)
- [Gorgias: sync store website and URLs](https://docs.gorgias.com/en-US/sync-and-manage-content-from-your-store-website-and-urls-4036582)
- [Gorgias: changes to website sync](https://updates.gorgias.com/publications/changes-to-website-sync-for-ai-agent)
- [Tidio: Lyro data sources](https://help.tidio.com/hc/en-us/articles/14543666652316-Data-sources-Lyro%E2%80%99s-knowledge-base)
