-- Optional inclusive calendar-date deadline for supplier quotations on an RFQ.
-- Existing RFQs remain valid with a NULL deadline.
ALTER TABLE rfqs ADD COLUMN response_due_date DATE;

CREATE INDEX ix_rfqs_company_response_due_date
    ON rfqs(company_id, response_due_date, status);
