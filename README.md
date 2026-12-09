# AI Customer Support Automation

An automated, multi-workflow customer support triage and response-drafting system built with **n8n**, **Google Gemini**, and **Google Sheets**, featuring **Human-in-the-Loop (HITL)** review.

New customer tickets added to Google Sheets are analyzed by Gemini AI, split across multiple intents if needed, routed to specialized sub-workflows for database or knowledge-base lookups, merged back into a single ticket response, and queued for human agent review.

![System Architecture](docs/architecture.png)

---

## Key Features

- **Multi-Category AI Triage (`WF01`)**: Uses `models/gemini-3.5-flash-lite` to classify each customer message into one or more of 9 support categories (`Order Inquiry`, `Product Inquiry`, `Pricing Inquiry`, `Complaint`, `Return/Refund`, `Technical Support`, `Feedback`, `General Inquiry`, `Other`), while extracting `intent`, `urgency`, `summary`, `entities`, and `recommended_action`.
- **Multi-Intent Splitting & Re-Aggregation**: Messages spanning multiple topics (e.g., product specs + pricing, or complaint + return request) are split via `Split Out`, processed by each matching sub-workflow, and merged back by `Ticket_ID` in `Combine Replies`.
- **Customer-Safe Order Lookup**: `WF02`, `WF05`, and `WF06` match orders by order number or `Customer_ID` and enforce a `customer_mismatch` check so order details belonging to another customer are never exposed.
- **Catalog & Knowledge Base Matching**: `WF03` and `WF04` query the `Product Catalog` sheet (formatting prices in `DZD`), while `WF07` and `WF09` score active `Knowledge Base` entries by keyword and check whether the customer already tried basic troubleshooting steps.
- **Human-in-the-Loop Governance**: All sub-workflows flag `human_review_required: true`, writing `Suggested_Reply`, `Final_Reply`, `Processing_Status`, and `Review_Status = "Pending Review"` to Google Sheets before anything is sent to the customer.

---

## Project Structure

```text
ai-customer-support-automation/
├── compose.yaml                          # Docker Compose setup for local n8n instance
├── n8n/
│   ├── main-workflow.json                # WF01: Main orchestrator workflow
│   └── sub-workflows/
│       ├── WF02-order-inquiry.json       # Order status & tracking lookup
│       ├── WF03-product-inquiry.json     # Product catalog specs & availability lookup
│       ├── WF04-pricing-inquiry.json     # Product pricing lookup (DZD)
│       ├── WF05-complaint-handling.json  # Complaint order verification & escalation
│       ├── WF06-return-refund.json       # Return/refund verification & policy review
│       ├── WF07-technical-support.json   # KB troubleshooting & repeat-issue escalation
│       ├── WF08-feedback.json            # Customer feedback extraction
│       ├── WF09-general-inquiry.json     # General FAQ keyword lookup in KB
│       └── WF10-other.json               # Fallback clarification & manual routing
├── database/
│   └── sample-data.xlsx                  # Synthetic 4-tab sample dataset / sheet template
├── docs/
│   └── architecture.png                  # System architecture diagram
├── README.md
└── .gitignore
```

---

## Workflows Breakdown

| ID | Workflow Name | File | Status | Data Source | Purpose |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **WF01** | AI Customer Support Automation | [main-workflow.json](n8n/main-workflow.json) | Active / Complete | `Customer Messages` | Polls new tickets, calls Gemini AI, routes categories, merges replies, and updates sheet |
| **WF02** | Order Inquiry | [WF02-order-inquiry.json](n8n/sub-workflows/WF02-order-inquiry.json) | Active / Complete | `Orders` | Finds matching customer order and drafts delivery/tracking status reply |
| **WF03** | Product Inquiry | [WF03-product-inquiry.json](n8n/sub-workflows/WF03-product-inquiry.json) | Active / Complete | `Product Catalog` | Matches product name and formats description, specs, price, and availability |
| **WF04** | Pricing Inquiry | [WF04-pricing-inquiry.json](n8n/sub-workflows/WF04-pricing-inquiry.json) | Active / Complete | `Product Catalog` | Looks up `Price_DZD` or flags missing price for manual confirmation |
| **WF05** | Complaint Handling | [WF05-complaint-handling.json](n8n/sub-workflows/WF05-complaint-handling.json) | Active / Complete | `Orders` | Verifies customer order ownership and escalates complaint to a human agent |
| **WF06** | Return & Refund | [WF06-return-refund.json](n8n/sub-workflows/WF06-return-refund.json) | Active / Complete | `Orders` | Records return reason, checks delivery record, and queues manual policy review |
| **WF07** | Technical Support | [WF07-technical-support.json](n8n/sub-workflows/WF07-technical-support.json) | Active / Complete | `Knowledge Base` | Matches KB troubleshooting steps or escalates if basic steps already failed |
| **WF08** | Feedback | [WF08-feedback.json](n8n/sub-workflows/WF08-feedback.json) | Active / Complete | None (Code nodes) | Extracts feedback type/summary and drafts acknowledgment reply |
| **WF09** | General Inquiry | [WF09-general-inquiry.json](n8n/sub-workflows/WF09-general-inquiry.json) | Active / Complete | `Knowledge Base` | Matches general questions against active Knowledge Base articles |
| **WF10** | Other | [WF10-other.json](n8n/sub-workflows/WF10-other.json) | Active / Complete | None (Code nodes) | Requests clarification for uncategorized tickets and flags human review |

---

## Google Sheets Database Schema

Import [database/sample-data.xlsx](database/sample-data.xlsx) into Google Sheets (or recreate the four tabs below). All sample records included in `sample-data.xlsx` are 100% synthetic.

### 1. `Customer Messages`
Stores incoming tickets and AI-generated outputs updated by `WF01`:
`Ticket_ID`, `Customer_ID`, `Customer_Name`, `Customer_Email`, `Message`, `Category`, `Intent`, `Urgency`, `Summary`, `Extracted_Entities`, `Recommended_Action`, `Suggested_Reply`, `Processing_Status`, `Human_Review`, `Created_At`, `Resolved_At`, `Review_Status`, `Final_Reply`, `Reviewed_By`, `Reviewed_At`, `Sent_By`, `Sent_At`

### 2. `Orders`
Queried by `WF02`, `WF05`, and `WF06`:
`Order_ID`, `Customer_ID`, `Product_Name`, `Order_Status`, `Delivery_Status`, `Expected_Delivery`, `Delivered_At`, `Tracking_Number`

### 3. `Product Catalog`
Queried by `WF03` and `WF04`:
`Product_Name`, `Product_Description`, `Specifications`, `Price_DZD`, `Availability`

### 4. `Knowledge Base`
Queried by `WF07` and `WF09`:
`Article_ID`, `Category`, `Keywords`, `Answer_or_Steps`, `Escalation_Condition`, `Active`

---

## Setup & Deployment

### 1. Start n8n with Docker Compose

```bash
docker compose up -d
```

Open n8n in your browser at `http://localhost:5678` (configured in `compose.yaml` with `TZ=Africa/Algiers` and persistent volume `n8n_data`).

### 2. Prepare Google Sheets

1. Upload [database/sample-data.xlsx](database/sample-data.xlsx) to Google Drive and save it as a Google Sheet (e.g., `AI_Customer_Support_Database`), keeping the four tab names exact (`Customer Messages`, `Orders`, `Product Catalog`, `Knowledge Base`).

### 3. Configure Credentials in n8n

Create the following credentials inside the n8n UI (**Credentials -> Add Credential**):
- **Google Sheets Trigger OAuth2 API** (for polling new rows in `Customer Messages`)
- **Google Sheets OAuth2 API** (for reading `Orders`, `Product Catalog`, `Knowledge Base`, and updating `Customer Messages`)
- **Google Gemini(PaLM) Api** (with your Gemini API key)

### 4. Import & Link Workflows

1. Import all 9 sub-workflows from `n8n/sub-workflows/` first (`WF02` through `WF10`).
2. Import `n8n/main-workflow.json`.
3. In each workflow containing Google Sheets nodes (`WF01`–`WF07`, `WF09`), replace the placeholder `YOUR_GOOGLE_SHEET_ID` by selecting your Google Sheet and matching tab, and attach your Google Sheets credentials.
4. In `WF01` (`Message a model`), attach your Google Gemini credential.
5. In `WF01`, update each of the 9 **Execute Workflow** nodes (`Call 'WF02 - Order Inquiry'` ... `Call 'Other'`) so each points to the imported sub-workflow ID in your n8n instance.
6. Activate all workflows, then append a new row to `Customer Messages` with a `Ticket_ID`, `Customer_ID`, `Customer_Name`, `Customer_Email`, and `Message` to test end-to-end execution.

---

## Security & Privacy

- **Zero Secrets Committed**: No API keys, OAuth client secrets, passwords, or `.env` files are stored in this repository.
- **Sanitized Workflow Exports**: Private Google Spreadsheet IDs/URLs, local n8n credential IDs, and `meta.instanceId` values have been replaced with placeholders (`YOUR_GOOGLE_SHEET_ID`, `YOUR_*_CREDENTIAL_ID`, `YOUR_N8N_INSTANCE_ID`), and `pinData` is empty (`{}`) across all workflow files.
- **Synthetic Sample Data**: `database/sample-data.xlsx` contains only fictional sample customers (`@example.com`), sample orders, and sample catalog/KB entries.

---

## Screenshots

*(Optional: Add screenshots of your n8n workflow canvas and Google Sheets dashboard under `docs/screenshots/` and link them here.)*
