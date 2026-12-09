//SPDX-License-Identifier:MIT
pragma solidity ^0.8.20;

import {Script,console} from "forge-std/Script.sol";
import {Setup} from "src/Setup.sol";

contract Deploy is Script{
    function run()public{
        
        vm.startBroadcast();
        address player=0xBe5d0c3F17c5D309DA5bf41426cdeB3f05dD699C;
        bytes32 playerPK=0xf7fa5c6001bc12c88be4c9ac4667ceee04ce2b4030e7b766b9c31a5981db74f9;

        Setup _setup=new Setup{value: 100 ether}(player);
        vm.stopBroadcast();
    }

}