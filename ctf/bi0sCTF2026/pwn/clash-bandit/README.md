# Clash Bandit (pwn / smart contract)

The service is a smart-contract exploit. You are given the Solidity sources of a
DeFi-style setup (a module treasury) and a private Ethereum JSON-RPC endpoint for a
fresh instance. Your goal is to make `player.balance > 100 ether`.

What is given:

- `assets/foundry.toml` - Solidity toolchain config shipped with the task
- `assets/script/Deploy.s.sol` - deployment script (contains an example player key)
- `assets/src/Setup.sol` - bootstrap contract: creates the Treasury, funds it with
  100 ether, sets up permissions, owns the instance
- `assets/src/Treasury.sol` - an ERC-7579 style module treasury (execute / executor
  modules / requests)
- `assets/src/ExecutionModule.sol` - a module that handles deposits and withdrawals
- `assets/src/interfaces/IERC7579.sol` - interfaces
- a fresh RPC instance; the platform prints an EOA address and its private key that
  acts as `player`

Flag format: `bi0sctf{...}` (masked in this repository). Instance hosts are masked
as `<host>`, ports as `<port>`.

Goal: make `player.balance > 100 ether`, i.e. drain the treasury into the player.

The full solving path is in `solve.md`.