# Stock transfer form retry safety

The stock-transfer API already accepts an optional `Idempotency-Key`, stores the original response with the stock movement and audit event in one transaction, and replays the original HTTP 201 response for a matching retry. Reusing the same key with a different payload returns HTTP 409.

The browser form now uses the shared `commercialMutationIdempotencyKey` helper. Its scope is company plus transfer number, while the fingerprint covers the complete normalized request payload (warehouses, notes and all item quantities). The submit button is disabled while the request is pending. The key is cleared only after a successful API response; network failures or ambiguous responses retain the key for a safe retry.

After success, the form clears the transfer number, notes and quantities, then refreshes both warehouse balances and the company transfer ledger. A subsequent transfer therefore starts with a new operation identity. No API, schema, permission, stock valuation, or migration behavior changes in this candidate.
