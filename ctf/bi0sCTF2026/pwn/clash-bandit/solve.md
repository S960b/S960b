# Clash Bandit: security review

[Русская версия](solve.ru.md) | [Challenge overview](README.md)

## 0. Scope

Review the supplied Solidity contracts, understand the trust boundaries of the treasury, and distinguish source-confirmed facts from the reported competition result. The challenge was an isolated CTF instance; the public edition documents the security finding rather than providing a transaction exploit.

## 1. Setup and the challenge condition

The bootstrap contract creates a Treasury and ExecutionModule, provides initial funding of 100 ether, records a permission configuration, and transfers ownership. The challenge checks whether the player's balance exceeds the initial funding threshold.

The updated write-up correctly distinguishes recording a permission configuration from applying it. The constructor calls `setPermissionConfig`, which records the configuration hash. A separate application operation is responsible for updating the installed-module and whitelist state. The supplied Setup source does not establish that the latter operation actually occurred in a live instance. The challenge condition reads the player's balance, not the permission state.

## 2. Trust boundaries in the treasury

The architecture exposes both direct execution and module-based execution. The intended security boundary is that a caller must be authorized before the treasury can make a value-bearing external call on its behalf. The module path contains restrictions related to registered modules and return-data validation.

Those restrictions are not a substitute for authorization across the treasury's entire externally reachable interface. An audit needs to enumerate the paths that affect the same protected assets and verify that each path enforces the same trust boundary.

## 3. Module accounting

The ExecutionModule maintains user deposit balances and checks withdrawal eligibility, including a whitelist and an EOA restriction. These are local controls on a particular route. An accounting balance, a whitelist and an EOA restriction are distinct controls; none of them automatically protects other entry points into the treasury.

The supplied withdrawal logic also updates its balance accounting after external interactions. This ordering deserves review under the checks-effects-interactions principle, even though no separate exploit of that ordering was established in this review.

## 4. Finding: missing authorization

**Severity: critical.** The direct Treasury execution function does not enforce an authorized-caller check. Its lock prevents certain nested calls, but it does not determine who may initiate a call. The module restrictions therefore do not cover the entire attack surface.

Impact: unauthorized use of treasury assets and violation of the intended ownership boundary. This finding is supported by static inspection of the supplied contracts.

## 5. Remediation and regression tests

Enforce explicit caller authorization on every value-bearing execution entry point. Apply a consistent policy to direct calls and module-mediated calls. Review which roles may install modules or update permission configurations, and ensure the caller's authority is checked before performing external interactions. Do not treat a reentrancy lock, an EOA restriction or a return selector as a replacement for authorization.

Recommended local regression tests:

- An unauthorized caller cannot invoke a protected execution entry point.
- An authorized caller can perform an explicitly permitted operation.
- Invalid module configuration and unauthorized configuration changes are rejected.
- Permission recording and application are tested separately.
- A reverted operation does not leave authorization or accounting state inconsistent.
- Treasury asset balances remain unchanged following rejected operations.

These are proposed defensive tests, not tests executed during this review.

## 6. Verification and limits

The archive passed ZIP CRC verification. All five Python files passed Python syntax parsing. The supplied Setup source supports the corrected description of permission configuration recording. The missing authorization finding was confirmed by source review.

The competition report describes a successful solve. No original transaction hash, receipt or final balance log was supplied. The previous report reconstructs the expected outcome from the tooling; it is not a recorded transaction result. No RPC endpoint was contacted and no live transaction was repeated during this review.

Two additional build limitations were identified: the masked deployment script uses placeholders that are not valid Solidity literals, and the supplied Foundry configuration pins Solidity 0.8.16 while the deployment script requires at least 0.8.20. The complete project was not compiled. The public edition is not a runnable copy of the handout.

## 7. Other approaches and lessons

The intended module path was relevant to understanding the architecture, but source inspection demonstrated that a separate authorization boundary also required attention. The main lesson is to audit all entry points that can affect the same assets rather than assuming a sophisticated module or whitelist design protects the whole system.

## 8. Summary

The vulnerability class is broken access control in a treasury execution interface. The competition material illustrates why a guard against reentrancy and module-specific permission checks must be paired with explicit caller authorization throughout the contract.

## 9. Evidence

See [evidence/README.md](evidence/README.md) and the [source inventory](assets/README.md). Original operational scripts and transaction instructions remain outside this public edition.
