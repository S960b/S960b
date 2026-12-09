// SPDX-License-Identifier: MIT
pragma solidity ^0.8.15;

import {Treasury} from "./Treasury.sol";
import {ExecutionModule} from "./ExecutionModule.sol";


contract Setup{

    uint256 constant INITIAL_FUNDING=100 ether;
    bool public solved;
    Treasury public treasury;
    ExecutionModule public executionModule;
    address public player;

    error Setup_Player_Already_Set();
    error Setup_Funding_Failed();
    error Setup_Insufficient_Funding();

    constructor(address _player)payable{
        if(msg.value<INITIAL_FUNDING){
            revert Setup_Insufficient_Funding();
        }
        treasury =new Treasury();
        executionModule =new ExecutionModule(address(treasury));
        (bool success,)=address(treasury).call{value: INITIAL_FUNDING}("");
        if(!success){
            revert Setup_Funding_Failed();
        }
        player=_player;
        address[] memory executors=new address[](1);
        address[] memory users=new address[](3);
        uint256[] memory usersCountArray=new uint256[](2);
        executors[0]=address(executionModule);
        users[0]=player;
        users[1]=address(this);
        users[2]=msg.sender;
        usersCountArray[0]=3;
        treasury.setPermissionConfig(executors, users, usersCountArray);
        treasury.transferOwnership(msg.sender);
    }



    function isSolved()public view returns (bool){
        return player.balance> 100 ether;
    }


}
