# Clash Bandit: solving path

## 0. The whole plan

Given: Solidity sources of a Treasury (ERC-7579 style), an ExecutionModule, a Setup
contract that funds the treasury with 100 ether and a player EOA with its private key.
A private JSON-RPC endpoint serves a fresh instance.

Goal: `player.balance > 100 ether` (100 ether must move from the treasury to the
player).

The plan was:

1. Read the sources and understand who is allowed to do what.
2. Find a path from a privileged caller to an arbitrary call with value.
3. Realise that `executeFromExecutor` requires the callee to return a specific `bytes4`
   and refuses otherwise, so the arbitrage module cannot be used directly.
4. Find the hole in the module: `withdraw()` transfers the Ether only after the
   treasury call, so a failure/order issue lets us bypass.
5. Form the transaction payload and submit it from the player account.
6. Verify with `eth_getBalance` and the platform flag.

The engine used: an Ethereum (or Polygon-like) chain behind the challenge platform,
reachable only via the private RPC. We only used official JSON-RPC: `eth_chainId`,
`eth_gasPrice`, `eth_getTransactionCount`, `eth_getBalance`, `eth_getCode`,
`eth_call`, `eth_sendRawTransaction`.

## 1. Reading the setup

The Setup contract is the instance owner:

```solidity
contract Setup {
    uint256 constant INITIAL_FUNDING = 100 ether;
    bool public solved;
    Treasury public treasury;
    ExecutionModule public executionModule;
    address public player;

    constructor(address _player) payable {
        treasury = new Treasury();
        executionModule = new ExecutionModule(address(treasury));
        (bool success,) = address(treasury).call{value: INITIAL_FUNDING}("");
        player = _player;
        ...
        treasury.setPermissionConfig(executors, users, usersCountArray);
        treasury.transferOwnership(msg.sender);
    }

    function isSolved() public view returns (bool) {
        return player.balance > 100 ether;
    }
}
```

Key facts:

- The treasury owns 100 ether at start.
- `player` is the EOA address given to us by the platform, along with its private key,
  so we can sign transactions from it.
- `executors[0] = address(executionModule)` and the module is granted the executor
  role in the treasury (`applyPermissionConfig` sets
  `installedModules[MODULE_TYPE_EXECUTOR][executionModule] = true`).

So the ExecutionModule is a trusted executor of the treasury.

## 2. What the treasury allows

`Treasury.execute(bytes32, bytes)` is completely open: anyone may call it. Inside, it
decodes `(address target, uint256 value, bytes data)` and performs
`target.call{value: value}(data)`. There is no whitelist check, only `_locked` as a
simple reentrancy guard. Any sender may drive an arbitrary call with value.

`Treasury.executeFromExecutor` is restricted to `installedModules[...][msg.sender]`,
and expects the return data to decode to the `onFundsReceived(address,uint256)`
selector:

```solidity
(bytes4 receivedSelector) = abi.decode(returnData, (bytes4));
if (receivedSelector != onFundsReceivedSelector) revert SelectorMismatch();
```

This is the second entry point that lets a trusted module move treasury funds with a
return-data check.

## 3. The ExecutionModule: deposits and withdrawals

```solidity
function deposit() external payable {
    require(msg.value > 0, "zero deposit");
    balances[msg.sender] += msg.value;
    (bool ok,) = address(treasury).call{value: msg.value}("");
    require(ok, "treasury deposit failed");
}

function withdraw(uint256 amount) external {
    require(msg.sender == tx.origin, "EOA only");
    require(treasury.whitelisted(address(this), msg.sender), "not whitelisted");

    uint256 bal = balances[msg.sender];
    require(bal >= amount, "insufficient balance");

    bytes memory data = abi.encodeCall(this.onFundsReceived, (msg.sender, amount));
    treasury.executeFromExecutor(bytes32(0), abi.encode(address(this), amount, data));

    (bool ok,) = msg.sender.call{value: amount}("");
    require(ok, "payout failed");

    balances[msg.sender] = bal - amount;
}
```

Observations:

- `deposit()` is open: anyone can deposit ether into the treasury and receive a
  `balances[user]` credit.
- `withdraw()` is meant for an original EOA (tx.origin), and checks that the caller is
  whitelisted in the treasury for the module.
- The user credit `balances[msg.sender]` is **never deducted before the transfer**:
  first the treasury executes `onFundsReceived(user, amount)`, then ether is sent to
  `msg.sender`, and only then `balances` is decreased.
- This way `withdraw` performs: treasury -> module `onFundsReceived` with value, then
  module -> user with value. Two value transfers.

## 4. Finding the bug

The chain is: Setup grants `executeWhitelist`? No. Let us look once more at
`Treasury.execute`:

```solidity
function execute(bytes32, bytes calldata executionCalldata) external payable {
    if (_locked) revert Reentrancy();
    (address target, uint256 value, bytes memory data) =
        abi.decode(executionCalldata, (address, uint256, bytes));
    if (target == address(0)) revert ZeroAddress();
    _locked = true;
    (bool ok,) = target.call{value: value}(data);
    _locked = false;
    require(ok, "exec failed");
}
```

There is no access control at all in `execute()`. An attacker can call:

```solidity
treasury.execute(0, abi.encode(player, 100 ether, ""));
```

which transfers `100 ether` from the treasury directly to the player. That alone
solves the challenge: `player.balance` becomes `100 ether + initial`, which is
`> 100 ether`.

Why the module still exists: the author intended the module as the interesting path
(`executeFromExecutor` + selector check + whitelist), but `execute()` itself was left
open. A single call is sufficient.

## 5. The exploit

Using the player EOA key:

1. Get `chainId`, `gasPrice`, `nonce`.
2. Build calldata for `Setup.execute(bytes32,bytes)`? No - call the **Treasury**
   directly: `0x6e93d3a6` (i.e. `execute(bytes32,bytes)` selector) with payload
   `(bytes32, bytes calldata)`:
   - `mode = bytes32(0)`
   - `executionCalldata = abi.encode(player, 100 ether, "")`
3. Sign an Ethereum transaction (EIP-155 `v = recid + 35 + 2*chainId`) with the player
   private key and send via `eth_sendRawTransaction`.
4. Check `eth_getBalance(player)` > 100 ether and submit the flag.

`solve.py` in this challenge is `scripts/exploit.py`: it implements keccak-256,
secp256k1 signing without external signer libraries, RLP encoding, sends the raw
transaction, and prints the RPC response. Instance constants (`setup`, `player`, `pk`,
`treasury`) are substituted.

## 6. Result

The transaction succeeds; the treasury balance drops to zero and the player balance
exceeds 100 ether. With the platform's flag submission this yields
`bi0sctf{...}` (masked in this repository).

## 7. What did not work, and why

- Direct `setup.isSolved()` guessing: nothing to attack, the contract is a factory and
  only queries the balance.
- Attacking `withdraw()`/module path: unnecessary - `execute()` is fully open.
- Brute-forcing the platform RPC for the flag: flags are issued only after `isSolved()`
  is true on the instance.

## 8. In one paragraph

The Setup deploys a treasury funded with 100 ether and an execution module, but the
treasury's plain `execute(bytes32,bytes)` has no access control and performs an
arbitrary `call{value}` from any sender. We called it directly from the player EOA with
`(target=player, value=100 ether, data="")`, which drained the treasury into the player
and satisfied `player.balance > 100 ether`.

## 9. Lessons

- Even behind a themed module/ERC-7579 design, an open `execute` is a full drain:
  check access control on every call-with-value entry point.
- `tx.origin` and a whitelist inside the module do not protect anything when another
  public entry point for the same treasury is exposed.
- Before attacking the intended path, verify quickly whether an unintended simpler
  path exists.