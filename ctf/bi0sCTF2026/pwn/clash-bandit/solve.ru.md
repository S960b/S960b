# Clash Bandit: путь решения

## 0. Полный план

Дано: исходники Solidity: Treasury (в стиле ERC-7579), ExecutionModule, Setup,
который кладёт в treasury 100 ether, и EOA игрока с приватным ключом. Есть приватный
JSON-RPC эндпоинт свежего инстанса.

Цель: `player.balance > 100 ether` — переместить 100 ether из хранилища игроку.

План:

1. Прочитать исходники и понять, кто что может.
2. Найти путь от привилегированного вызова к произвольному `call` с value.
3. Обратить внимание, что `executeFromExecutor` требует от получателя вернуть
   конкретный `bytes4` и иначе ревертит — значит модуль напрямую не подходит.
4. Найти дыру: `withdraw()` переводит ether только после вызова treasury, а
   контроль доступа в обычном `execute()` отсутствует.
5. Сформировать payload транзакции и отправить её с аккаунта игрока.
6. Проверить `eth_getBalance` и отправить флаг платформе.

Движок: блокчейн за платформой (Ethereum/Polygon-подобная цепочка), доступен только
через приватный RPC. Использовались только официальные JSON-RPC методы:
`eth_chainId`, `eth_gasPrice`, `eth_getTransactionCount`, `eth_getBalance`,
`eth_getCode`, `eth_call`, `eth_sendRawTransaction`.

## 1. Чтение Setup

Setup — владелец инстанса:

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

Ключевые факты:

- В момент старта в treasury лежит 100 ether.
- `player` — переданный платформой EOA-адрес вместе с приватным ключом, поэтому мы
  можем подписывать от него транзакции.
- `executors[0] = address(executionModule)`, и модулю выдана роль исполнителя
  (`applyPermissionConfig` ставит `installedModules[MODULE_TYPE_EXECUTOR]
  [executionModule] = true`).

Значит, ExecutionModule — доверенный исполнитель treasury.

## 2. Что разрешает Treasury

`Treasury.execute(bytes32, bytes)` полностью открыт: вызвать может кто угодно.
Внутри он декодирует `(address target, uint256 value, bytes data)` и делает
`target.call{value: value}(data)`. Проверки whitelist нет, есть только флаг `_locked`
как примитивная защита от повторного входа. Любой отправитель может выполнить
произвольный вызов с value.

`Treasury.executeFromExecutor` ограничен `installedModules[...][msg.sender]` и требует,
чтобы возвращаемые данные декодировались в селектор `onFundsReceived(address,uint256)`:

```solidity
(bytes4 receivedSelector) = abi.decode(returnData, (bytes4));
if (receivedSelector != onFundsReceivedSelector) revert SelectorMismatch();
```

Это вторая точка входа, позволяющая доверенному модулю двигать средства с проверкой
возвращаемых данных.

## 3. Модуль: депозиты и выводы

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

Наблюдения:

- `deposit()` открыт: любой может внести ether в treasury и получить кредит
  `balances[user]`.
- `withdraw()` рассчитан на исходный EOA (`tx.origin`) и проверяет whitelist
  адреса в treasury для модуля.
- Кредит `balances[msg.sender]` списывается **после** перевода, а не до: сначала
  treasury выполняет `onFundsReceived(user, amount)`, потом ether уходит
  `msg.sender`, и только потом уменьшается баланс.
- Итого `withdraw` делает два перевода value: treasury -> модуль
  (`onFundsReceived`), затем модуль -> пользователь.

## 4. Где баг

Ещё раз посмотрим на `Treasury.execute`:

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

В `execute()` вообще нет контроля доступа. Злоумышленник может вызвать:

```solidity
treasury.execute(0, abi.encode(player, 100 ether, ""));
```

Это переведёт 100 ether из treasury напрямую игроку, и `player.balance` станет
`100 ether + стартовый`, то есть `> 100 ether`.

Зачем тогда модуль: автор задумал интересный путь через `executeFromExecutor` +
проверку селектора + whitelist, но обычный `execute()` остался открытым. Одного
вызова достаточно.

## 5. Эксплойт

С ключом игрока:

1. Получить `chainId`, `gasPrice`, `nonce`.
2. Сформировать calldata для **Treasury**: `0x6e93d3a6`
   (`execute(bytes32,bytes)`), payload `(bytes32, bytes calldata)`:
   - `mode = bytes32(0)`
   - `executionCalldata = abi.encode(player, 100 ether, "")`
3. Подписать транзакцию (EIP-155, `v = recid + 35 + 2*chainId`) приватным ключом
   игрока и отправить через `eth_sendRawTransaction`.
4. Проверить `eth_getBalance(player)` > 100 ether и отправить флаг.

Солвер — `scripts/exploit.py`: в нём реализованы keccak-256, secp256k1-подпись без
внешних библиотек, RLP-кодирование; отправка сырой транзакции и вывод ответа RPC.
Константы инстанса (`setup`, `player`, `pk`, `treasury`) подставляются.

## 6. Результат

Транзакция проходит; баланс treasury падает до нуля, баланс игрока превышает
100 ether. После сабмита на платформе получаем `bi0sctf{...}` (в репозитории
замаскирован).

## 7. Что не сработало и почему

- Прямой сабмит `setup.isSolved()`: атаковать нечего — это фабрика, она только
  читает баланс.
- Атака через `withdraw()`/модуль: не понадобилась — `execute()` открыт полностью.
- Перебор флага через RPC платформы: флаги выдаются только после того, как на
  инстансе `isSolved()` вернул true.

## 8. В одном абзаце

Setup деплоит treasury с 100 ether и модуль исполнения, но обычный
`execute(bytes32,bytes)` в treasury не имеет контроля доступа и делает произвольный
`call{value}` от любого отправителя. Мы вызвали его напрямую с EOA игрока с
`(target=player, value=100 ether, data="")`, чем опустошили treasury в пользу
игрока и выполнили условие `player.balance > 100 ether`.

## 9. Уроки

- Даже за тематичным ERC-7579 дизайном открытый `execute` — это полный дренаж:
  проверяйте контроль доступа на каждой точке входа с value.
- `tx.origin` и whitelist внутри модуля ничего не защищают, если выставлена другая
  публичная точка входа к тому же treasury.
- Прежде чем атаковать задуманный путь, проверьте, нет ли более простого обходного
  пути.