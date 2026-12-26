# 2_shortlist

Chat model: `gemini-3.5-flash-lite`

**Customer:** I need 5 of the M16 hex bolt

- calls `search_products({"query": "M16 hex bolt"})`
- returns (290 characters) `{"status": "selected", "confidence": 1.0, "product": {"id": "P-0009", "code": "FST-HB-M16X80", "name": "Hex Bolt M16 x 80mm", "category": "Fasteners", "description": "Grade 8.8 zinc-plated hexagon head bolt for heavy bracketry.", "price": 4.1, "currency": "MYR", "uom": "PCS", "stock": 95}}`
- calls `add_to_shortlist({"product_id": "P-0009", "quantity": 5})`
- returns (94 characters) `{"status": "added", "id": "P-0009", "name": "Hex Bolt M16 x 80mm", "added": 5, "warnings": []}`

**Agent:** I've added 5 of the Hex Bolt M16 x 80mm to your shortlist.

Your shortlist: 5 x Hex Bolt M16 x 80mm (FST-HB-M16X80)
Total: 20.50 MYR


**Customer:** add 3 more of those

- calls `add_to_shortlist({"product_id": "P-0009", "quantity": 3})`
- returns (94 characters) `{"status": "added", "id": "P-0009", "name": "Hex Bolt M16 x 80mm", "added": 3, "warnings": []}`

**Agent:** I've added 3 more of the Hex Bolt M16 x 80mm to your shortlist.

Your shortlist: 8 x Hex Bolt M16 x 80mm (FST-HB-M16X80)
Total: 32.80 MYR


**Customer:** also one 18W LED panel please, add it

- calls `search_products({"query": "18W LED panel"})`
- returns (287 characters) `{"status": "selected", "confidence": 1.0, "product": {"id": "P-0032", "code": "LMP-LED-18W", "name": "LED Panel Light 18W", "category": "Electrical", "description": "Recessed square LED panel, 18 watt, 4000K neutral white.", "price": 32.0, "currency": "MYR", "uom": "PCS", "stock": 260}}`
- calls `add_to_shortlist({"product_id": "P-0032", "quantity": 1})`
- returns (94 characters) `{"status": "added", "id": "P-0032", "name": "LED Panel Light 18W", "added": 1, "warnings": []}`

**Agent:** I've added 1 of the LED Panel Light 18W to your shortlist.

Your shortlist: 8 x Hex Bolt M16 x 80mm (FST-HB-M16X80), 1 x LED Panel Light 18W (LMP-LED-18W)
Total: 64.80 MYR


**Customer:** show me my shortlist

- calls `get_shortlist({})`
- returns (270 characters) `{"status": "ok", "count": 2, "totals": {"MYR": 64.8}, "without_price": [], "items": [{"id": "P-0032", "name": "LED Panel Light 18W", "quantity": 1, "uom": "PCS", "price": 32.0}, {"id": "P-0009", "name": "Hex Bolt M16 x 80mm", "quantity": 8, "uom": "PCS", "price": 4.1}]}`

**Agent:** Here is your current shortlist:

Your shortlist:
- 8 x Hex Bolt M16 x 80mm (FST-HB-M16X80)
- 1 x LED Panel Light 18W (LMP-LED-18W)
Total: 64.80 MYR

## Ledger

- `{"at": "2026-12-26T13:06:28+00:00", "action": "added", "product_id": "P-0009", "quantity": 5, "customer_said": "I need 5 of the M16 hex bolt"}`
- `{"at": "2026-12-26T13:06:40+00:00", "action": "added", "product_id": "P-0009", "quantity": 3, "customer_said": "add 3 more of those"}`
- `{"at": "2026-12-26T13:06:58+00:00", "action": "added", "product_id": "P-0032", "quantity": 1, "customer_said": "also one 18W LED panel please, add it"}`
