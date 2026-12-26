# Write-up

The idea behind the design: the chat model understands the customer and writes one
friendly sentence. Code decides which product was found, what is on the list, and the total.

## (a) How the score works, and when auto-select is wrong

`0.5 x meaning + 0.5 x words + 0.5 if the full code or id was typed + 0.1 if both strategies put it in their top 5`

The agent picks alone when the best score is at least 0.60 **and** at least 0.10 ahead of
the second. Below 0.10, or with only one shared word and no similar meaning, the product
was not found. The rest is a question. Three rules sit around the score: one full code or
id is picked directly, a size that no product has is always a question, and a word the chat
model added cannot decide the pick. The task says "return the top 5"; I return up to 5, but
only those that reach 70% of the best score. "Cable gland" should offer two glands, not two
glands and three cables.

**The trade-off** is more questions. On 125 queries from other public solutions to this
task, the agent asks 39 times, and in 31 of those its first option was already right.
Without the gap rule it asks 33 times but picks a wrong product twice. I kept the rule: an
extra question costs one message, and a wrong part costs a return and a delay. When one
option is left, the agent suggests it, the way a shop assistant would.

**When it is wrong:** a plain search does not understand "not". On 40 sentences like "cable
gland pg16 not nylon", it confidently picks the refused product 26 times. Now the refused
part is cut from the query and products that have it are set aside: 0 of 40
(`eval/refusals.json`). These are a few English rules, so unusual wording can still slip
through.

## (b) What I checked about `CatalogService`

I ran it before building on it. Each finding is a test in `tests/test_catalog_findings.py`:

- `category=` is ignored.
- In `legacy` page mode, paging never ends: it repeats the last page.
- `get_product` returns the live row, so changing it changes the catalog.
- `search_async` blocks the event loop while it searches.
- In the data: two glands share one name, one row has its name and code swapped, one
  category is spelled two ways, and some prices and stock levels are missing.

So one file (`app/services/gateway.py`) talks to the service and copies every row, and the
slow part of a search runs in a thread.

One product alone is longer than 2,000 characters. Repeated sentences are dropped first,
because they say nothing new, then sentences from the end. The result says how many were
left out, so the model does not present a short text as complete.

## (c) Evaluation

| | Ranked first | Shown first to the customer | Not ranked first |
|---|---|---|---|
| The kit's keyword search | 10/20 | | |
| Before | 17/20 | 16/20 | `dynabolt`, `rust loosener can`, `disposable hand protection` |
| After | 19/20 | 18/20 | `dynabolt` |

**The one change** is adding other names to each product ("hard hat" for the safety
helmet). A model wrote them from the catalog rows only, without seeing the queries. I
reviewed the doubtful ones and removed 6.

**Why not a weight?** I tried that first. With 0.6 for meaning the score was 18, failing on
`dynabolt` and `rust loosener can`: the catalog never uses those words. At 0.7 it was 17
again, but `TORQMAX` broke. On the 125 queries, 0.6 changed nothing (101 before and after),
while the names gave 112, and the agent's questions went from 61 to 39.

**What the totals hide:**

- `fluorescent worker jacket` ranks first, but its score is 0.07, so the customer is told
  it was not found. I did not lower the limit: that would be tuning on the supplied queries.
- On my 48 extra queries the total stayed at 43. The names fixed `glue for metal`, but for
  `water heater`, which the shop does not sell, the agent now offers a tap and a pipe.

In all of these queries the agent never picked a wrong product on its own. I saw them while
building, so this is a good sign, not a guarantee.

## (d) What stops an invented `product_id`

Code stops it, not the prompt. `add_to_shortlist` refuses an id that is not in the catalog,
and also a real id that no search returned in this conversation and the customer did not
type. When the customer answers a list of options with only "2", code reads the choice.

Real runs showed me two more cases: the model wrote a product code that does not exist, and
once a wrong total. So codes that no tool returned are removed, and code prints the options
with prices, the shortlist and its total. A price inside the model's own sentence is not
checked.

**What is still open:** when the customer answers in words ("the brass one"), the model can
add the other option, or a wrong quantity. Rules that compared their words with the add
refused clear requests, so I removed them. Instead the mistake is visible and easy to fix:
the customer sees the real list and can say "make it 3, not 5" or "remove it". A ledger,
like the log of a cash drawer, keeps every change with the customer's own words.

## (e) What I would improve next: fewer questions, without wrong picks

In a shop, an assistant who is unsure calls the colleague who knows that shelf. I tested
that idea (`eval/specialist.py`, one run): a second model call reads the whole department
and answers with one product, "ask" or "none". On 27 unsure queries it was right 24 times,
including `dynabolt`, and too careful once. Twice it was wrong: it picked one of two sockets
that share a code, and offered an anchor bolt for "concrete mixer". So I did not switch it on.

Next, it would only suggest, and the customer confirms. Their answers would then build a
dictionary: a word collects points for the product the customer kept, and loses them if it
is returned. A word with enough points needs no question.
