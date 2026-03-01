// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "@openzeppelin/contracts/access/AccessControl.sol";
import "@openzeppelin/contracts/utils/cryptography/ECDSA.sol";
import "@openzeppelin/contracts/utils/cryptography/MessageHashUtils.sol";
import "@openzeppelin/contracts/utils/ReentrancyGuard.sol";

contract VerificationContract is AccessControl, ReentrancyGuard {
    using MessageHashUtils for bytes32;

    bytes32 public constant PROVER_ROLE = keccak256("PROVER_ROLE");

    struct VerificationResult {
        bytes32 claimHash;
        bytes32 resultHash;
        bytes32 commitment;
        uint16 truthScoreBps;
        address prover;
        uint256 timestamp;
    }

    mapping(bytes32 => VerificationResult) public resultsByClaimHash;

    event Verified(
        bytes32 indexed claimHash,
        bytes32 indexed resultHash,
        bytes32 indexed commitment,
        uint16 truthScoreBps,
        address prover
    );

    constructor(address admin) {
        _grantRole(DEFAULT_ADMIN_ROLE, admin);
    }

    function grantProver(address prover) external onlyRole(DEFAULT_ADMIN_ROLE) {
        _grantRole(PROVER_ROLE, prover);
    }

    function submitVerification(
        bytes32 claimHash,
        bytes32 resultHash,
        bytes32 commitment,
        uint16 truthScoreBps,
        bytes calldata signature
    )
        external
        nonReentrant
    {
        require(resultsByClaimHash[claimHash].timestamp == 0, "already exists");
        require(truthScoreBps <= 10000, "invalid score");
        require(resultHash != bytes32(0), "invalid result hash");

        bytes32 digest = keccak256(abi.encodePacked(commitment)).toEthSignedMessageHash();
        address recovered = ECDSA.recover(digest, signature);
        require(hasRole(PROVER_ROLE, recovered), "invalid prover");

        resultsByClaimHash[claimHash] = VerificationResult({
            claimHash: claimHash,
            resultHash: resultHash,
            commitment: commitment,
            truthScoreBps: truthScoreBps,
            prover: recovered,
            timestamp: block.timestamp
        });
        emit Verified(claimHash, resultHash, commitment, truthScoreBps, recovered);
    }
}
