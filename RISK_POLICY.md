# Risk policy — research and simulation only

## Authority and scope

This software may read local data and run simulations. It cannot transfer funds, change broker permissions, raise broker limits or submit real orders. LIVE is not an accepted operating mode. There is no configuration override. An autonomous research agent must not add or activate a live connector.

The strategy SDK is a programming boundary, not a sandbox for untrusted Python. Only reviewed local strategy code may run. Processes with filesystem access can alter source/configuration; operating-system permissions and a separate execution process would be needed for hostile-code isolation.

## Required controls before simulated execution

Mandatory pre-trade controls must cover cash, position, gross/net exposure, stale data, price deviation, duplicate identities and instrument restrictions. Outstanding orders must reserve resources. Checks must be repeated at execution as prices and cash change. Refusal is the default when data, cost assumptions or connection state are unknown.

Capital, positions, P&L and fills in simulations are hypothetical. No margin borrowing, leverage, overnight Indian-equity shorting or derivative exposure is assumed without a separate reviewed model. Initial cash-equity simulations are long-only and fully funded.

## Emergency behavior

A global or strategy kill switch must cancel pending simulated orders and reject new ones. Data failure and simulated broker disconnection must suspend execution. Restart requires an explicit human action; neither a timer nor a strategy callback may reset it. A loss/drawdown stop does not promise liquidation at an observed price. No automatic forced liquidation is implied.

## Data and research risk

Missing observations are reported, never silently fabricated. End-of-bar signals cannot trade the same bar's open/close. Knowledge-time cutoffs are as important as event timestamps. Corporate-action adjusted bars must not be treated as actual historical cash prices. Present-day NIFTY membership is not a point-in-time universe. Multiple-testing, survivorship, publication and selection biases remain explicit research concerns.

## Synthetic market-making controls

5C preserves the existing fully funded long-only boundary: maker asks reserve actual held inventory; pending buys reserve cash and inventory headroom. Initial inventory is risk-checked before synthetic acquisition. Mandatory RiskGate checks run at submission and every partial execution. Inventory reduction/replenishment hedges are same-instrument only and may remain unfilled. Invalid depth and risk circuits stop simulation quoting. A synthetic kill cancels immediately by supervisory convention, while ordinary quote cancellation models exchange delay; neither represents guaranteed real cancellation. No live mode or transport exists.

## Options research boundary (5D in progress)

Mathematical European pricing does not imply executable prices or legal exchange access. Contract multipliers, exercise style, settlement and currency must be supplied, not inferred from NSE defaults. Missing IV is uncomputed, never silently zero. Observation availability uses receive time and freshness uses exchange time. Cash-equity Account/RiskGate remain unchanged. A separate derivatives research ledger, when implemented and reviewed, must label collateral and settlement assumptions; no production margin or live options transport is authorized.

## Deployment prohibition

This repository is not production-ready or a source of legal authorization. Independent securities counsel/compliance review, data licensing, broker/exchange requirements, security review and human approvals would be necessary before any separately developed live system. See COMPLIANCE.md for source evidence and unresolved applicability questions.
