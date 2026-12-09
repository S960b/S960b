// SPDX-License-Identifier: MIT
pragma solidity ^0.8.15;

interface ITreasury1 {
    function execute(bytes32 mode, bytes calldata executionCalldata) external payable;
    function executeFromExecutor(bytes32 mode, bytes calldata executionCalldata) external payable;
    function executeWhitelist(address target) external view returns (bool);
    function isModuleInstalled(uint256 moduleTypeId, address module) external view returns (bool);
    function whitelisted(address executor, address user) external view returns (bool);

}

contract ExecutionModule {
    ITreasury1 public immutable treasury;
    address public owner;

    mapping(address => uint256) public balances;

    event Deposited(address indexed user, uint256 amount);
    event FundsReceived(address indexed user, uint256 amount);
    event Withdrawn(address indexed user, uint256 amount);

    constructor(address _treasury) {
        treasury = ITreasury1(_treasury);
        owner = msg.sender;
    }

    function deposit() external payable {
        require(msg.value > 0, "ExecutionModule: zero deposit");
        balances[msg.sender] += msg.value;

        (bool ok, ) = address(treasury).call{value: msg.value}("");
        require(ok, "ExecutionModule: treasury deposit failed");

        emit Deposited(msg.sender, msg.value);
    }

    function withdraw(uint256 amount) external {
        require(msg.sender == tx.origin, "ExecutionModule: EOA only");
        require(treasury.whitelisted(address(this), msg.sender), "ExecutionModule: not whitelisted");

        uint256 bal = balances[msg.sender];
        require(bal >= amount, "ExecutionModule: insufficient balance");

        bytes memory data = abi.encodeCall(this.onFundsReceived, (msg.sender, amount));
        treasury.executeFromExecutor(bytes32(0), abi.encode(address(this), amount, data));

        (bool ok, ) = msg.sender.call{value: amount}("");
        require(ok, "ExecutionModule: payout failed");

        balances[msg.sender] = bal - amount;
        emit Withdrawn(msg.sender, amount);
    }
    
    function onFundsReceived(address user, uint256 amount) external payable returns (bytes4){
        require(msg.sender == address(treasury), "ExecutionModule: caller is not the treasury");
        require(msg.value == amount, "ExecutionModule: bad value");
        emit FundsReceived(user, amount);
        return this.onFundsReceived.selector;
    }

}
