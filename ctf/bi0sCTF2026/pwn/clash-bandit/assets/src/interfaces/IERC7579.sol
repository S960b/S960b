// SPDX-License-Identifier: MIT
pragma solidity ^0.8.14;

interface IERC7579Execution {
    function execute(bytes32 mode, bytes calldata executionCalldata) external payable;
}

interface IERC7579ModuleConfig {
    function installModule(uint256 moduleTypeId, address module, bytes calldata initData) external;
    function uninstallModule(uint256 moduleTypeId, address module, bytes calldata deInitData) external;
    function isModuleInstalled(uint256 moduleTypeId, address module) external view returns (bool);
}

interface IERC1271 {
    function isValidSignature(bytes32 hash, bytes memory signature) external view returns (bytes4);
}
