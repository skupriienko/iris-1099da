# Commercial License & Community Grant (`LICENSE-COMMERCIAL.md`)

**Copyright (c) 2026 Serhii Kupriienko (`irs-iris-1099da-gate`). All rights reserved.**

This repository operates under an **Open-Core Dual-Contour Model** combining an open-source core (**`Apache-2.0`**, [`LICENSE`](LICENSE)) with a commercial **Common Paper Software License Agreement (Version 1.0)** Cover Page and RegTech Additional Conditions (`$189/mo` Enterprise tier).

---

## 1. Permanently Open-Source Core (`Apache-2.0`)

The following core components remain permanently free and open-source under the **Apache License, Version 2.0** ([`LICENSE`](LICENSE)), including for distribution via **PyPI** and open-source CI pipelines:

- Local CLI commands (`irs-iris-1099da-gate validate`, `check-tin`, `check-dti`, `receipt`)
- Stateless IRS IRIS Pub 5719 / Form 1099-DA validation engine (`engine.py`)
- ISO 24165 DTI, CUSIP Mod-10, and TIN/EIN format validators
- Canonical SHA-256 audit receipt generator and verifier

---

## 2. Common Paper Software License Agreement (v1.0) — Cover Page & Commercial Tiers

For all commercial, enterprise, and automated gateway usage outside Section 1, this document serves as the **Cover Page** incorporating by reference the **Common Paper Software License Agreement Standard Terms Version 1.0** (`https://commonpaper.com/standards/software-license-agreement/1.0/`).

### 2.1 Community Seed Grant (`$0/mo`, `< 200` Employees — Free)
Licensor grants a **no-cost Community Seed License** for self-hosted internal use (`IRS_1099DA_ENFORCE_LICENSE=0`) exclusively to:
1. Individual developers, open-source maintainers, and non-profit academic researchers; OR
2. Commercial organizations that, together with all corporate affiliates, employ **strictly fewer than 200 employees** AND generate **less than $10M USD** in annual gross revenue, for internal engineering/compliance use only.

### 2.2 Commercial Enterprise Subscription (`$189.00/mo` per Workspace / Gateway)
A paid commercial subscription (`irs_1099da_live_...` token supplied via `IRS_1099DA_LICENSE_KEY` when `IRS_1099DA_ENFORCE_LICENSE=1`) is **mandatory** where ANY of the following applies:
1. **200+ Employee Threshold:** Customer (including affiliates) has **200 or more employees** or **`>= $10M USD`** annual gross revenue.
2. **Production Broker Filing Gate & Paid MCP Governance:** Production use of automated MCP server (`irs-iris-1099da-gate-mcp`) or CI/CD pre-filing XML gating for IRS IRIS Pub 5719 submissions.
3. **Commercial Multi-Tenant / Managed Hosting:** Offering `irs-iris-1099da-gate` to third parties as a hosted SaaS or embedded tax-reporting service.

### 2.3 General Cap Amount
Licensor's total cumulative liability shall not exceed 100% of subscription fees paid in the preceding twelve (12) months (or **$100.00 USD** aggregate for `$0` Community Seed use).

---

## 3. Additional Conditions (Tax & Regulatory Non-Reliance, `"AS IS"` Disclaimer)

1. **Technical Pre-Flight Aid Only (No Tax or Legal Advice):** `irs-iris-1099da-gate` is an automated technical linter and pre-flight reconciliation utility. A passing report does **not** constitute tax, legal, or accounting advice, nor does it guarantee acceptance by the IRS IRIS intake system.
2. **Broker Responsibility:** The reporting digital asset broker remains solely responsible for compliance with IRC §6045, IRC §3406, IRS Publication 5719, and Form 1099-DA filing obligations.
3. **Warranty Disclaimer (`"AS IS"`):** PROVIDED `"AS IS"` WITHOUT WARRANTIES OF ANY KIND, EXPRESS OR IMPLIED.
4. **Exclusion of Penalties & Consequential Damages:** IN NO EVENT SHALL LICENSOR BE LIABLE FOR ANY IRS PENALTIES, BACKUP WITHHOLDING LIABILITIES, FILING REJECTIONS, OR CONSEQUENTIAL DAMAGES.
