# Source inventory / Исходные материалы

The revised archive contains six source files. This public review includes the original toolchain configuration and interface declarations. The bootstrap contract, treasury, execution module and deployment script are retained in the original archive, not copied into the public edition.

В исправленном архиве шесть исходных файлов. Здесь сохранены исходная конфигурация инструментов и объявления интерфейсов. Контракты инициализации, хранилища, модуля исполнения и скрипт деплоя остались в оригинальном архиве.

| Original path | Public edition |
| --- | --- |
| foundry.toml | Included |
| script/Deploy.s.sol | Not included; masked literals are invalid Solidity |
| src/Setup.sol | Original archive |
| src/ExecutionModule.sol | Original archive |
| src/Treasury.sol | Original archive |
| src/interfaces/IERC7579.sol | Included |

The revised archive does not contain the original handout ZIP. The configuration is preserved as supplied, not asserted to build the complete project.
