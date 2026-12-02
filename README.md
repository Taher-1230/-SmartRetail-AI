# SmartRetail AI — AI-Powered Retail Management & Business Intelligence Platform

A full-stack retail operations and business intelligence platform built for small and medium-sized Indian retailers specializing in **travelling bags, handbags, men's accessories, wedding merchandise, decorative products, and festive combos**.

## Monorepo Structure

```text
SmartRetail-AI/
├── frontend/     # React + TypeScript + Vite + Tailwind CSS + shadcn/ui (Day 1)
├── backend/      # FastAPI REST API + PostgreSQL/SQLite (Planned Day 2)
├── ml/           # Demand forecasting & market basket models (Planned Day 3-4)
├── tests/        # Cross-stack integration & E2E test suites (Planned Day 5)
├── docs/         # Engineering guides, API contract, and QA test reports
├── README.md
└── .gitignore
```

## Current Status: Day 1 (Frontend + Service Layer + API Contract)

- **Enterprise UI Shell**: Collapsible dark navy sidebar (`#0F172A`), emerald primary accents (`#059669`), neutral background (`#F8FAFC`), and responsive layouts.
- **Point of Sale (POS)**: Barcode/SKU lookup, cart quantity & discount controls, stock-overflow protection, simulated Cash/UPI/Card checkout, automatic inventory deduction, and printable GST receipts.
- **Product & Inventory Management**: Full CRUD with Zod validation, unique SKU/barcode enforcement, stock valuation, negative-stock prevention, and timestamped adjustment audit history.
- **Dynamic Overview Dashboard**: Working `7D` / `30D` / `90D` / `All` date filters and Indian Rupee (`₹`) / `en-IN` date formatting.
- **Simulated AI Intelligence**: 7-day / 30-day demand forecast, dynamic restocking suggestions, and market basket pairs (explicitly labeled as simulated Day 1 demo data).
- **Backend-Ready Architecture**: Centralized service layer (`frontend/src/services/`), typed `apiClient` + `.env.example`, canonical TypeScript domain models (`frontend/src/types/index.ts`), and full REST contract in [docs/API_CONTRACT.md](docs/API_CONTRACT.md).
- **Automated Verification**: 14 Vitest unit & DOM integration tests (`services.test.ts` + `app-e2e.test.tsx`), `oxlint`, `tsc`, and `vite build`.

## Quick Start (Frontend)

```bash
cd frontend
cp .env.example .env.local   # Optional for Day 1; sets VITE_API_BASE_URL for Day 2
npm install
npm run dev
```

### Verification Commands

```bash
cd frontend
npm test        # Run Vitest unit & DOM E2E test suites
npm run lint    # Run Oxlint static checks
npm run build   # Run TypeScript check (tsc -b) and production Vite build
```

## Known Limitations (Day 1)

- Client-side `localStorage` persistence only (no database connected yet).
- Demo-only login (`LoginPage`) with no real password hashing or JWT verification.
- Simulated POS payments and simulated AI forecast heuristics.
- Live Chrome DevTools E2E verification could not run in this environment because `DevToolsActivePort` was unavailable on the host; automated DOM verification ran in `jsdom`.

## Documentation

- [docs/DAY1.md](docs/DAY1.md) — Architecture decisions, setup, Day 2 plan, and interview study guide.
- [docs/API_CONTRACT.md](docs/API_CONTRACT.md) — Proposed FastAPI REST endpoints, schemas, validation rules, and error payloads.
- [docs/DAY1_TEST_REPORT.md](docs/DAY1_TEST_REPORT.md) — Honest QA report covering passed tests, bug fixes, and remaining limitations.
