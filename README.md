# Product Catalog Research Agent

An agent for a hardware and electrical supplier. A customer describes a product
in their own words, the agent finds it or asks which one they mean, and keeps a
shortlist with quantities.

The write-up is in [WRITEUP.md](WRITEUP.md). The demo transcripts are in [demo/](demo/).
They are real runs from 26 December, saved as they were. The code has since reworded one
question, the one about a missing size.

## Setup

You need Python 3.11 and a Gemini API key. A free key from Google AI Studio is enough.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp env.example .env
```

Put your key in `.env` after `GOOGLE_API_KEY=`. The first run of the chat, the tests
or the evaluation downloads a 66 MB embedding model into `.cache/`. After that,
searching works offline.

## Run

| Command | What it does | Needs a key |
|---|---|---|
| `python chat.py` | Talk to the agent in the terminal | yes |
| `python demo/run_demo.py` | Play the three demo conversations again and save them | yes |
| `python eval/run_eval.py` | Score the search on the 20 supplied queries, 48 extra ones and 40 refusals | no |
| `python eval/run_eval.py --no-cards` | The same, before the tuning change | no |
| `python eval/run_eval.py --compare before after` | Show which queries changed | no |
| `python eval/specialist.py` | Run the experiment described in the write-up | yes |
| `python -m pytest tests -q` | Run the tests with a scripted model | no |

The default chat model is `gemini-3.5-flash-lite`. Set `CHAT_MODEL` in `.env` to
use another Gemini model. Free keys have a limit per minute, so the demo script
slows itself down.

Bonus: batch operations. "Add 5 of A and 3 of B" works in one message, see
`test_two_products_added_in_one_message`.

## Where things are

| Path | What is in it |
|---|---|
| `app/state.py` | The state and its reducers |
| `app/tools.py` | The four tools |
| `app/agent.py` | The system prompt and `create_agent` |
| `app/middleware.py` | Decides what the customer reads: the model's sentence, and the facts under it |
| `app/services/replies.py` | Writes those facts: options with prices, the shortlist, the total |
| `app/services/` | Search and scoring, catalog access, the 2,000 character limit |
| `app/cards.json` | One card per product: other names for it, and how it differs |
| `scripts/make_cards.py` | How the cards were written |
| `eval/` | The supplied queries, 48 extra ones, 40 refusals ("not nylon"), and the saved results |
| `eval/specialist.py` | An experiment, not part of the agent |
| `requirements.lock.txt` | The exact versions and file hashes I installed, on macOS with Python 3.11 |
| `tests/test_catalog_findings.py` | What I found in `CatalogService` and the data |

`catalog/`, `data/` and `eval/queries.json` are the supplied files. A test checks
that they have not changed.

## Known limits

- When the customer picks an option in words ("the brass one"), the chat model reads the
  choice, not code. The customer sees the real shortlist and can correct it.
- Code prints the options, the shortlist and the total. A fact inside the model's own
  sentence is not checked.
- `add_to_shortlist` refuses a wrong quantity, but the chat model does not always pass it
  on, as with "-2" in the third demo.
- "Not", "without" and "except" are read by English rules.
- The shortlist lives in memory.
- The search tool is async, so call the agent with `ainvoke`.
- The task fixes `langchain` 1.0.4 and `langgraph` 1.0.3. Their published security
  advisories concern parts this project does not use.

## How it was made

I planned the project, made the decisions and reviewed the results. Claude Code wrote
the code.

Before building, I looked at public solutions to this task and at research papers. No
code was copied. These parts come from the work of others:

| Part | From |
|---|---|
| A local embedding model | [sadad54](https://github.com/sadad54/product-catalog-agent), [kayjetleong-code](https://github.com/kayjetleong-code/product-catalog-agent) |
| Checking the numbers in a query against the product | [razeeniqbal](https://github.com/razeeniqbal/product-catalog-agent) |
| Offering the closest product when a size is missing | [nua1m](https://github.com/nua1m/product-catalog-research-agent) |
| Showing the tool's question without calling the model | `sadad54`, `razeeniqbal` |
| Setting aside products that have what the customer refused | Merra et al. 2023 (Amazon), "Improving the Relevance of Product Search for Queries with Negations" |
| Adding missing words to product texts | Doc2Token (arXiv 2406.19647) |
| Asking the customer about the difference between close products | ProductAgent (arXiv 2407.00942), SAGE-Agent (arXiv 2511.08798) |
| 142 extra test queries, not included here | `adrielpkw`, `No0bmazt3r`, `sumdoodlebob`, `iftekhar999`, `nua1m`, `ZuuuSSzz` |

The rest is my own design, built with Claude Code.
