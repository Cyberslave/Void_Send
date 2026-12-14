// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/// VoidSend registry: privacy-friendly mapping from a keyed hash of (email, coin) to a wallet address string.
/// A creation of Nux of the Void.
contract VoidSendRegistry {
    address public owner;
    mapping(bytes32 => string) private wallets;
    event Registered(bytes32 indexed key, string wallet);

    modifier onlyOwner() { require(msg.sender == owner, "not owner"); _; }

    constructor() { owner = msg.sender; }

    function setWallet(bytes32 key, string calldata wallet) external onlyOwner {
        wallets[key] = wallet;
        emit Registered(key, wallet);
    }

    function resolve(bytes32 key) external view returns (string memory) {
        return wallets[key];
    }
}
