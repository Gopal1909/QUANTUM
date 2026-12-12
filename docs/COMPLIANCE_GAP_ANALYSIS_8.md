# Phase 8F: Indian Securities Market Compliance & Regulatory Gap Analysis

**Auditor Role:** Regulatory Compliance Specialist & Indian Securities Market Researcher  
**Regulatory Framework:** Securities and Exchange Board of India (SEBI) & National Stock Exchange of India (NSE)  
**Primary Authorities:**
- SEBI Circular `SEBI/HO/MIRSD/MIRSD-PoD/P/CIR/2025/0000013` (February 4, 2025)
- NSE Circular on Algorithmic Trading Framework Implementation (April 30, 2026 & subsequent updates)
- SEBI (Stock Brokers) Regulations, 1992 & SEBI (Investment Advisers / Portfolio Managers) Regulations
**Verdict:** **COMPLIANCE GAPS IDENTIFIED FOR REAL DEPLOYMENT — PRE-DEPLOYMENT REMEDIATION REQUIRED**

---

## 1. Executive Summary

This compliance audit evaluates the legal and regulatory prerequisites for operating QUANTUM under Indian securities regulations. 

Building an algorithm does not confer legal authorization to deploy it. In India, algorithmic trading is strictly regulated under exchange and SEBI mandates. Crucially, the regulatory requirements diverge fundamentally across four distinct business models:
1. **Model A:** Proprietary Trading using 100% founding team / corporate-owned capital.
2. **Model B:** Software vendor / SaaS provider offering algo tools to retail broker clients.
3. **Model C:** Operating strategies or managing money for external investors (PMS / AIF).
4. **Model D:** Regulated Registered Investment Adviser (RIA) or Research Analyst (RA).

---

## 2. Regulatory Gap Analysis Matrix

| Requirement / Standard | Official Regulatory Source | Applicable Model | Current Implementation Status in QUANTUM | Compliance Gap / Action Required | Legal Review Needed? |
|---|---|---|---|---|---|
| **Exchange Algorithm Approval & Registration** | NSE Circular / SEBI Circular 2025/13 | Model A (Prop Trading) | Strategy SDK defines standardized parameters and logic | **GAP:** Every algo must receive an exchange-assigned Unique Algo ID through a Trading Member before execution. | **YES** (Trading Member approval required) |
| **Order-to-Trade Ratio (OTR) Penalties** | NSE Circular on OTR Penalties | Model A & B | Local paper broker enforces participation caps | **GAP:** NSE imposes steep penalty tiers if OTR exceeds thresholds (e.g. >50:1 or >100:1). Order throttling engine required. | **NO** (Technical implementation needed) |
| **Non-Display Market Data Licensing** | NSE Data Infotech Limited (NDIL) Licensing Policy | All Models | Replay connector / Kite test adapter | **GAP:** Using real-time NSE tick data for automated algo generation requires an authorized Non-Display Data License from NDIL. Retail web-portal data is restricted. | **YES** (Commercial contract with NDIL) |
| **SEBI Feb 4, 2025 Circular Compliance (Retail Algos)** | `SEBI/HO/MIRSD/MIRSD-PoD/P/CIR/2025/0000013` | Model B (Retail Algo Provider) | `PaperTradingEngine` isolated locally | **CRITICAL GAP:** Third-party retail algo providers must be formally empaneled by stockbrokers. Direct API-key trading by retail without broker vetting is prohibited. | **YES** (Broker empanelment agreement) |
| **External Investor Capital Management** | SEBI (AIF) Regulations, 2012 / SEBI (PMS) Regulations | Model C (External Investors) | Multi-strategy portfolio accounting | **LEGAL PROHIBITION:** Managing third-party money without an AIF Category III or Portfolio Management license is illegal under SEBI regulations. | **CRITICAL** (Requires licensed entity structure) |
| **Global Emergency Kill-Switch & Circuit Breakers** | SEBI Risk Management Mandates | Model A & B | `PaperTradingEngine.trigger_kill_switch` implemented | **COMPLIANT IN SOFTWARE:** Implemented at API and engine level. Must be wired to broker OMS kill-switch via broker API. | **NO** |
| **Immutable Audit Trail & Tape Retention (5 Years)** | SEBI Prevention of Market Manipulation Circulars | Model A | `MarketEventRecorder` with SHA-256 JSONL tape | **PARTIALLY COMPLIANT:** JSONL recorder logs ticks and fills; production deployment requires encrypted WORM storage retained for 5 years. | **YES** (Audit compliance) |

---

## 3. Business Model Comparison & Strategic Recommendation

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                   INDIAN ALGORITHMIC TRADING BUSINESS MODELS                │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │
         ┌─────────────────────────────┴─────────────────────────────┐
         ▼                                                           ▼
[ MODEL A: PROPRIETARY TRADING ]                      [ MODEL B: RETAIL ALGO SAAS ]
• 100% Corporate / Founder Capital                    • Sells tools / strategies to retail
• Account opened as Corporate Prop Trading            • Highly restricted under SEBI Feb 2025
• No third-party investor money                       • Requires broker empanelment & API audits
• Highest regulatory feasibility                      • Extreme legal liability for vendor
• Gated only by broker & exchange algo approval       • RECOMMENDED: AVOID FOR INITIAL LAUNCH
                                                                     │
         ┌───────────────────────────────────────────────────────────┘
         ▼
[ MODEL C: ASSET MANAGEMENT (PMS / AIF) ]
• Manages external capital from institutions / HNIs
• Requires SEBI Registered PMS (Min ₹50L/client, ₹5 Cr net worth)
• Or Category III Alternative Investment Fund (AIF, Min ₹1 Cr/investor, ₹20 Cr corpus)
• Long-term vision; requires institutional track record and regulatory licensing.
```

### Strategic Recommendation for QUANTUM Team:
1. **Adopt Model A (Proprietary Trading) Exclusively:** Establish an incorporated private entity (e.g. Private Limited Company) where all capital is subscribed by founders.
2. **Obtain Trading Member Sponsorship:** Partner with an institutional execution broker (e.g., Zerodha, Edelweiss, Motilal Oswal, or ICICI Securities Institutional Equities) to sponsor the algorithm registration with NSE.
3. **Execute Non-Display Market Data Licensing:** Acquire official historical and real-time tick feeds from authorized market data vendors (NSE Data Infotech Limited or licensed distributors).
4. **Never Solicit External Capital Prematurely:** Do not pool funds from university peers, retail investors, or online followers.

---

## 4. Disclaimer
*This document provides technical and regulatory analysis for software engineering purposes and does not constitute formal legal advice. A qualified Indian securities lawyer must review the final corporate entity structure and exchange submission documents prior to live capital deployment.*
