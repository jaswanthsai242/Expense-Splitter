# Expense Splitter (IITR Hostel Edition)

**Contributor:** Jaswanth Sai (`@jaswanthsai242`)  
**Program:** Tinkering Lab Winter Projects 2026 — Software Vertical

## Overview
A mobile-friendly, ledger-backed web app for splitting shared expenses across hostel rooms, mess outings, trips, and club events. Users can form groups, add expenses with Equal, Exact, or Percentage splits, track live zero-drift balances, and settle debts with a minimized transfer plan.

## Planned Tech Stack
- **Backend:** Python, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2
- **Auth:** Custom Argon2id password hashing (`pwdlib`) + HS256 JWT (`PyJWT`) with strict group-membership checks
- **Database:** PostgreSQL (Neon) in production; SQLite for local development and automated tests
- **Frontend:** React, Vite, TypeScript, Tailwind CSS
- **Deployment:** Render (backend API) + Vercel (frontend) + Neon (PostgreSQL)

## Key Design Decisions
- **Integer Money Math (Zero Floating-Point Drift):** Store all currency amounts as integer paise (`BIGINT`) and percentage splits in integer basis points (`10000 = 100.00%`) using the Largest Remainder Method for leftover paise.
- **Ledger-Derived Balances:** Compute net balances directly from `expenses`, `expense_splits`, and `settlements` rather than storing a mutable balance column, preserving `SUM(net_balance) == 0`.
- **Debt Simplification (`O(N log N)`):** Use two `heapq` max-heaps (creditors and debtors) to iteratively settle balances in at most `N - 1` transfers.
- **Real-World Group Governance:** Support consent-based email invites, rotatable group join codes with admin approval, Owner / Co-Admin roles, zero-balance leave guards, and a group activity history log.

## Planned Database Tables
- Core ledger: `users`, `groups`, `group_members`, `expenses`, `expense_splits`, `settlements`
- Access & activity: `group_invites`, `group_join_requests`, `group_activities`

## Implementation Roadmap
1. **Backend Core & Auth:** Project setup, SQLAlchemy models, Alembic migrations, JWT registration/login, and group creation.
2. **Financial Engines & Unit Tests:** Pure Python split engine (equal, exact, percentage) and heap-based debt simplification verified with `pytest`.
3. **Ledger & Governance APIs:** Atomic expense CRUD, live balances, settlements, consent-based invites, join codes, RBAC, leave-group rules, activity history, and CSV export.
4. **Frontend UI:** Responsive React + TypeScript interface with Dashboard net balances, modular Group Detail tabs, UPI payment links + scannable UPI QR codes, and CSV export.
5. **Testing, Deployment & Demo:** End-to-end backend/frontend tests, live deployment (Neon + Render + Vercel), hostel testing with friends, project notes, and a 2-minute demo video.
