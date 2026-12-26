# 1_ambiguous_query

Chat model: `gemini-3.5-flash-lite`

**Customer:** cable gland pg16

- calls `search_products({"query": "cable gland pg16"})`
- returns (631 characters) `{"status": "needs_clarification", "question": "I have 2 that could be \"cable gland pg16\". Which one fits?", "options": [{"id": "P-0017", "code": "CBL-GLD-PG16", "name": "Cable Gland PG16", "confidence": 0.99, "price": "1.30 MYR per PCS", "detail": "Nylon cable gland, PG16 thread, IP68 when correctly torqued.", "difference": "It is made of nylon with a PG16 thread."}, {"id": "P-0018", "code": "CBL-GLD-PG16-BR", "name": "Cable Gland PG16", "confidence": 0.98, "price": "1.55 MYR per PCS", "detail": "Brass cable gland, PG16 thread, nickel plated, IP68.", "difference": "It is made of nickel plated brass with a PG16 thread."}]}`

**Agent:** I have 2 that could be "cable gland pg16". Which one fits?
1. Cable Gland PG16 (CBL-GLD-PG16): It is made of nylon with a PG16 thread. 1.30 MYR per PCS.
2. Cable Gland PG16 (CBL-GLD-PG16-BR): It is made of nickel plated brass with a PG16 thread. 1.55 MYR per PCS.


**Customer:** the brass one

- calls `get_product_details({"product_id": "P-0018"})`
- returns (264 characters) `{"status": "ok", "product": {"id": "P-0018", "code": "CBL-GLD-PG16-BR", "name": "Cable Gland PG16", "category": "Cables & Wiring", "description": "Brass cable gland, PG16 thread, nickel plated, IP68.", "price": 1.55, "currency": "MYR", "uom": "PCS", "stock": 350}}`

**Agent:** We have the Cable Gland PG16 in nickel-plated brass (code: CBL-GLD-PG16-BR), rated IP68. 

Would you like me to add this to your shortlist?


**Customer:** add 5 of them

- calls `add_to_shortlist({"product_id": "P-0018", "quantity": 5})`
- returns (91 characters) `{"status": "added", "id": "P-0018", "name": "Cable Gland PG16", "added": 5, "warnings": []}`

**Agent:** I have added 5 of the Cable Gland PG16 to your shortlist.

Your shortlist: 5 x Cable Gland PG16 (CBL-GLD-PG16-BR)
Total: 7.75 MYR

## Ledger

- `{"at": "2026-12-26T13:06:11+00:00", "action": "added", "product_id": "P-0018", "quantity": 5, "customer_said": "add 5 of them"}`
