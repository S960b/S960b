# Clash Bandit: step-by-step CTF analysis

[Русская версия](solve.ru.md) | [Challenge overview](README.md)

Public educational edition: this explains the source investigation and provides local checks. Working transaction automation and exploit transaction parameters are not included. This is not a complete reproducible exploit.

## 0. The challenge and its goal

The challenge models a modular Ethereum treasury. The original archive contains Setup, Treasury, ExecutionModule, ERC-7579 interfaces, a Foundry configuration, a deployment script and five Python tools.

Think of Treasury as an electronic safe, ExecutionModule as a cashier serving customers, and Setup as the organizer who creates both before the game. An externally owned account (EOA) is controlled by a key; a contract is a program with its own address and state. Ether is the unit of funds. The competition uses a test instance.

The goal is explicitly stated in Setup: isSolved returns true when the player's balance is strictly greater than 100 ether. Exactly 100 ether is insufficient.

## 1. Start with the local files

No blockchain connection is needed to understand the architecture. First check the integrity of the supplied archive.

From the write-up directory, run Python 3:

```bash
python3 scripts/inspect_archive.py /path/to/clash-bandit-writeup-v2.zip
```

Replace the example path with your local copy of the original ZIP. The script reads the archive, verifies its CRC, prints sizes and SHA-256 hashes, and parses the syntax of Python members using ast.parse. It does not extract, import or execute the archived programs.

Observed result: 15 files; all five original Python scripts passed syntax parsing. This is not evidence of a successful transaction.

## 2. Read Setup.sol to understand the win condition

Open [assets/src/Setup.sol](assets/src/Setup.sol), preserved from the supplied archive. The constructor creates Treasury and ExecutionModule, funds the treasury, records a permission configuration, and transfers ownership to the constructor caller.

The condition at the end of the source is:

```solidity
function isSolved() public view returns (bool) {
    return player.balance > 100 ether;
}
```

The view modifier means the function reads rather than modifies state. It does not set the solved variable or inspect the module's deposit ledger. It checks the player's actual account balance.

Verify the documented Setup facts without a Solidity compiler:

```bash
python3 scripts/check_setup.py
```

Observed result: 8/8 source checks passed. These are textual source checks, not EVM execution.

## 3. Understand the permissions

Setup calls setPermissionConfig, which records a configuration hash in Treasury. Updating installedModules and whitelisted belongs to the separate applyPermissionConfig operation.

Recording an employee access list and loading it into an access-control system are different actions. Setup's constructor does not call applyPermissionConfig. The original notes attribute application to the platform wrapper, but no deployment log survives to establish this. The permission state is not read by isSolved.

## 4. Read ExecutionModule: the intended cashier

Deposits credit the user's balances entry and forward funds to Treasury. The balances mapping is an internal ledger, not the actual Ethereum account balance.

The intended withdrawal route checks EOA status, the user whitelist and the recorded deposit balance. The module interacts with Treasury, receives the funds and pays the user, updating the ledger after external interactions.

Distinguish the actual treasury balance, the customer's ledger entry and the customer's authority. These are three separate things. The ordering of accounting updates deserves review, but no independent exploit of that issue was established in the supplied report.

## 5. Compare the authorization boundaries

The original Treasury exposes multiple external methods. During source review, distinguish configuration changes from execution and identify the controls governing each path.

| Mechanism | What it checks |
| --- | --- |
| owner | Administrative authority |
| installedModules | Registered execution modules |
| whitelisted | Whether a user is allowed for a module |
| _locked | Whether protected execution is already in progress |

A reentrancy lock asks whether execution is already underway. Authorization asks whether a caller has permission to initiate an operation. Neither is a replacement for the other.

Comparing the direct and module-mediated paths revealed a missing caller-authorization requirement in the direct execution path. This broken-access-control finding is the central result of the investigation. The restrictions on the cashier do not protect every operation of the safe.

Within the CTF, this defect explains how the goal could be reached outside the intended deposit process. Transaction construction and submission details are omitted from this public edition.

## 6. Understand the original verification

The original report identifies three observations: the treasury balance, the player's balance and the boolean isSolved result. The sound verification sequence is to establish the initial state, compare the state following the operation and check the official challenge condition.

The five original tools are inventoried in [scripts/README.md](scripts/README.md). They passed syntax parsing but were not run against a network service during this review. No original transaction hash, receipt or exact final balance log survives. Expected values are not a recorded transaction result. The full flag is masked as bi0sctf{...}.

## 7. What can be reproduced now

Two working offline utilities are included. inspect_archive.py checks an original ZIP and its Python syntax; check_setup.py verifies the documented Setup facts from the preserved source. Both require only the Python 3 standard library. No RPC, wallet, private key or external dependency is needed.

Both utilities were run for this revision. See [evidence/offline_review.txt](evidence/offline_review.txt). The archive check requires your own copy of the original archive; the Setup check works with the public repository alone.

Neither utility is a challenge solver or proof of a live transaction. A full build would also require resolving the Foundry/Solidity version mismatch and invalid masked literals in Deploy.s.sol.

## 8. Remediation

Enforce caller authorization on every external execution path before external interactions. Apply consistent policies to direct and module-mediated operations. Test unauthorized rejection, authorized operations, configuration changes and unchanged asset balances on rejection. These are recommended defensive tests, not executed Solidity tests.

## 9. Conclusion

The investigation starts with the exact win condition, continues through the architecture and ends with a broken-access-control finding. A whitelist and a reentrancy guard do not secure a treasury if another execution route lacks caller authorization.

The team solve list records the challenge as solved. Source findings and local checks are independently supported, but no live run was repeated. This public edition is limited to the analysis and reproducible offline checks.
