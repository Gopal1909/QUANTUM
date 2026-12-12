# QUANTUM — Phase 6 Regulatory & Compliance Research
## Algorithmic Trading Framework, Exchange Standards, and Market-Data Licensing (India / NSE / SEBI)

**Document Version:** 1.0.0  
**Verification Date:** November 2026  
**Jurisdiction:** India (Securities and Exchange Board of India / National Stock Exchange of India)  
**Status:** Research Reference & Compliance Audit (Not Legal Advice)

---

## 1. Executive Summary & Boundary Definition

The QUANTUM platform operates strictly in **RESEARCH**, **BACKTEST**, and **PAPER TRADING** modes. **LIVE TRADING IS STRUCTURALLY UNAVAILABLE.**

Operating a local event-driven paper broker connected to real or simulated market feeds does **not** authorize real-world algorithmic order submission on Indian exchanges. Any future transition toward live execution requires formal exchange algo approval, broker API authorization, empanelled vendor certification, and dedicated compliance infrastructure.

---

## 2. Regulatory & Circular Reference Matrix

| Authority | Reference / Circular No. | Date | Topic | Relevance to QUANTUM Platform | Implementation Status |
|---|---|---|---|---|---|
| **SEBI** | SEBI/HO/MRD/MRD-PoD-1/P/CIR/2025/14 | 04-Feb-2025 | Framework for Automated/Algorithmic Trading | Establishes mandatory pre-trade risk controls, unique algo identifiers, and broker/member oversight over algorithmic orders. | Implemented in `RiskGate` & `PaperBroker` (order tagging, limits). |
| **SEBI** | Circular Extensions & Clarifications | 2025–2026 | Phased Implementation Timeline for Retail & Institutional Algos | Extends compliance deadlines for algo registration, auditing, and API gating. | Tracked in architecture roadmap. |
| **SEBI** | Master Circular for Stock Exchanges | 2026 Consolidated | System Audits, Order-to-Trade Ratio (OTR), Rate Limits | Imposes economic penalties for excessive OTR (>50:1 or >100:1 based on tier) and mandatory kill switches. | Implemented in `RiskLimits` & `PaperTradingEngine` kill switch. |
| **NSE** | INVG/67858, INVG/69255, INVG/70309 | 2024–2025 | Non-Neat Front End (NNF) & Algo Empanelment | Prescribes technical, network, and security standards for algo software providers (Annexure 1–15). | Audited for future broker-adapter specifications. |
| **NSE** | INVG/73992, INVG/74233, INVG/77237 | 2025–2026 | Updated Terms for Application Service Providers (ASP) & CTCL Vendors | Annual auditor certification, net worth criteria (Rs 50 Lakhs to Rs 1 Crore), source code integrity. | Noted as a prerequisite before deploying third-party code. |
| **NSE** | Non-Display Market Data Policy | 2026 Current | Market Data Licensing & Real-Time Feed Usage | Prohibits unauthorized consumption of real-time feeds in automated execution systems without a Non-Display Data License. | Explicitly respected: no restricted feed scraping. |

---

## 3. Core Regulatory Requirements & Platform Architecture Mapping

### A. Pre-Trade Risk Controls
- **Requirement:** Exchanges and SEBI mandate that every automated order pass through price-band checks, order quantity limits, notional value caps, and market-wide circuit breaker monitoring before release.
- **Platform Mapping:** Fully enforced via `src/quantum/risk/engine.py` (`RiskGate`). In Phase 6 paper trading, every order intention must pass through `engine.submit_order()`, which verifies:
  1. `max_order_quantity`
  2. `max_order_notional`
  3. `max_position_weight`
  4. Post-fill projected cash and margin funding
  5. Feed freshness and sequence continuity

### B. Order-to-Trade Ratio (OTR) & Throttling
- **Requirement:** High-frequency quote cancellations without execution burden exchange matching engines. Exchanges impose daily penalty slabs for excessive OTR.
- **Platform Mapping:** `PaperBroker` and `execution.py` approximate queue priority, latency, and participation rate constraints ($max\_participation$), discouraging unconstrained order churning.

### C. Unique Algorithm Identifier (Algo ID / Client Tagging)
- **Requirement:** Orders placed via automated tools must carry an approved Algo ID assigned by the exchange/broker.
- **Platform Mapping:** All simulated orders in `src/quantum/paper/broker/orders.py` carry distinct `paper_order_id` strings prefixed with `PAPER:ORD:`, ensuring complete isolation from production exchange order formats.

### D. Emergency Controls & Kill Switches
- **Requirement:** Trading members must possess the capability to instantaneously suspend an algorithm, cancel all outstanding open orders, and prevent further submissions during abnormal market behavior or data feed failure.
- **Platform Mapping:** Implemented via `PaperTradingEngine`:
  - Automatic strategy suspension when `FeedQualityMonitor` detects sequence gaps, crossed books, or staleness exceeding `max_stale_seconds`.
  - Global `cancel_all_orders` and sticky kill switch capability.

---

## 4. Market Data Licensing & Intellectual Property

1. **Replay vs Live Feeds:**
   - Free or historical research data is legally distinct from real-time low-latency multicast tick feeds (e.g. NSE NOW/TBT or licensed tick providers).
   - Commercial proprietary trading requires an authorized data feed agreement and Non-Display License directly with NSE Indices / NSE Data & Analytics Ltd.
2. **Scraping Prohibition:**
   - Web scraping of exchange portals or unauthorized reverse-engineering of broker web interfaces is strictly prohibited under NSE Terms of Service and Indian cyber laws (IT Act 2000).
   - QUANTUM strictly supports authenticated local CSV/Parquet files and documented mock/streaming connectors.

---

## 5. Items Requiring Formal Legal & Securities Review

Before any live trading deployment or external investor capital allocation:
- [ ] Empanelment as an authorized Algo Provider or registration as a proprietary trading member.
- [ ] Formal algorithm approval from the relevant stock exchange (NSE / BSE).
- [ ] Compliance review by an Indian qualified securities advocate regarding SEBI (Investment Advisers) Regulations, 2013 and SEBI (Research Analysts) Regulations, 2014.
- [ ] Independent CISA/auditor certification of software architecture per NSE NNF Annexure II/III guidelines.
- [ ] Negotiation of formal Data Feed and Non-Display Data agreements with authorized exchange data vendors.

*Disclaimer: This document summarizes regulatory research for engineering design and does not constitute a legal conclusion or regulatory clearance.*
