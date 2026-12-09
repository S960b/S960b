// SPDX-License-Identifier: MIT
pragma solidity ^0.8.15;

import "./interfaces/IERC7579.sol";

contract Treasury is IERC7579Execution, IERC7579ModuleConfig, IERC1271 {
    uint256 internal constant MODULE_TYPE_VALIDATOR = 1;
    uint256 internal constant MODULE_TYPE_EXECUTOR  = 2;

    address public owner;

    mapping(uint256 => mapping(address => bool)) public installedModules;
    mapping(uint256 => uint256) public requestNonces;
    mapping(address => bool) public executeWhitelist;

    mapping(address => mapping(address => bool)) public whitelisted;

    bytes32 public permissionConfigHash;
    bool public permissionConfigApplied;
    bool public _locked;

    address public pendingTarget;

    struct Request {
        address payable to;
        uint256 amount;
        bool exists;
    }
    mapping(uint256 => Request) public requests;

    event PermissionConfigSet(bytes32 indexed configHash, uint256[] usersCountArray);
    event PermissionConfigApplied(address[] executors, uint256[] usersCountArray);

    error NotOwner();
    error NotExecutor();
    error BadConfig();
    error AlreadyApplied();
    error AlreadyUsed();
    error NoRequest();
    error RequestExists();
    error TargetNotAllowed();
    error ZeroAddress();
    error Reentrancy();
    error InavlidReturnData();
    error SelectorMismatch();
    constructor() {
        owner = msg.sender;
    }

    receive() external payable {}

    function transferOwnership(address newOwner)public{
        if (msg.sender != owner) revert NotOwner();
        owner=newOwner;
    }

    function installModule(uint256 moduleTypeId, address module, bytes calldata) external {
        if (msg.sender != owner) revert NotOwner();
        if (module == address(0)) revert ZeroAddress();
        installedModules[moduleTypeId][module] = true;
    }

    function uninstallModule(uint256 moduleTypeId, address module, bytes calldata) external {
        if (msg.sender != owner) revert NotOwner();
        if (module == address(0)) revert ZeroAddress();
        installedModules[moduleTypeId][module] = false;
    }

    function isModuleInstalled(uint256 moduleTypeId, address module) external view returns (bool) {
        return installedModules[moduleTypeId][module];
    }

    function execute(bytes32, bytes calldata executionCalldata) external payable{
        if (_locked) revert Reentrancy();

        (address target, uint256 value, bytes memory data) =
            abi.decode(executionCalldata, (address, uint256, bytes));

         if (target == address(0)) revert ZeroAddress();

         _locked = true;
        (bool ok, ) = target.call{value: value}(data);
        _locked = false;
        require(ok, "exec failed");


    }

    function executeFromExecutor(bytes32, bytes calldata executionCalldata) external payable {
        if (_locked) revert Reentrancy();
        if (!installedModules[MODULE_TYPE_EXECUTOR][msg.sender]) revert NotExecutor();

        (address target, uint256 value, bytes memory data) =
            abi.decode(executionCalldata, (address, uint256, bytes));

        if (target == address(0)) revert ZeroAddress();

        _locked = true;
        (bool ok, bytes memory returnData) = target.call{value: value}(data);
        if(returnData.length>=4){
            bytes4 onFundsReceivedSelector=0x2eb63445; //bytes4(keccak256("onFundsReceived(address,uint256)"));
            bytes4 receivedSelector=abi.decode(returnData,(bytes4));
            if(receivedSelector!=onFundsReceivedSelector){
                revert SelectorMismatch();
            }
        }else{
            revert InavlidReturnData();
        }
        _locked = false;
        require(ok, "exec failed");
    }

    function setExecuteTarget(address target, bool allowed) external {
        if (msg.sender != owner) revert NotOwner();
        if (target == address(0)) revert ZeroAddress();
        executeWhitelist[target] = allowed;
    }

    function isValidSignature(bytes32 hash, bytes memory signature) external view returns (bytes4) {
        if (signature.length != 65) return 0xffffffff;

        bytes32 r;
        bytes32 s;
        uint8 v;
        assembly {
            r := mload(add(signature, 32))
            s := mload(add(signature, 64))
            v := byte(0, mload(add(signature, 96)))
        }
        if (v < 27) v += 27;

        if (uint256(s) > 0x7FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF5D576E7357A4501DDFE92F46681B20A0) {
            return 0xffffffff;
        }

        address recovered = ecrecover(hash, v, r, s);
        if (recovered != address(0) && recovered == owner) {
            return 0x1626ba7e;
        }
        return 0xffffffff;
    }

    function setPermissionConfig(
        address[] calldata executors,
        address[] calldata users,
        uint256[] calldata usersCountArray
    ) external {
        if (msg.sender != owner) revert NotOwner();
        bytes32 h = keccak256(abi.encodePacked(executors, users));
        permissionConfigHash = h;
        emit PermissionConfigSet(h, usersCountArray);
    }

    function applyPermissionConfig(
        address[] calldata executors,
        address[] calldata users,
        uint256[] calldata usersCountArray
    ) external {
        if (permissionConfigApplied) revert AlreadyApplied();

        bytes32 h = keccak256(abi.encodePacked(executors, users));
        if (h != permissionConfigHash) revert BadConfig();

        uint256 idx;
        for (uint256 i = 0; i < executors.length; i++) {
            installedModules[MODULE_TYPE_EXECUTOR][executors[i]] = true;

            uint256 end = idx + usersCountArray[i];
            if (end > users.length) revert BadConfig();
            for (; idx < end; idx++) {
                whitelisted[executors[i]][users[idx]] = true;
            }
        }
        if (idx != users.length) revert BadConfig();

        permissionConfigApplied = true;
        emit PermissionConfigApplied(executors, usersCountArray);
    }

    function addRequest(uint256 requestId, address payable to, uint256 amount) external {
        if (msg.sender != owner) revert NotOwner();
        if (to == address(0)) revert ZeroAddress();
        if (requests[requestId].exists || requestNonces[requestId] != 0) revert RequestExists();
        requests[requestId] = Request(to, amount, true);
    }

    function withdrawFromRequest(uint256 requestId, address candidateTarget) external {
        if (!installedModules[MODULE_TYPE_EXECUTOR][msg.sender]) revert NotExecutor();
        if (requestNonces[requestId] != 0) revert AlreadyUsed();

        Request storage req = requests[requestId];
        if (!req.exists) revert NoRequest();

        require(!_locked, "ReentrancyGuard");

        uint256 amount = req.amount;
        bool wasAlreadyWhitelisted = executeWhitelist[candidateTarget];

        requestNonces[requestId] = 2;
        _locked = true;
        pendingTarget = candidateTarget;
        executeWhitelist[candidateTarget] = true;

        (bool success, ) = req.to.call{value: amount}("");
        require(success, "Transfer failed");

        if (!wasAlreadyWhitelisted) {
            executeWhitelist[candidateTarget] = false;
        }
        pendingTarget = address(0);
        _locked = false;
    }

}
