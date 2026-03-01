const { expect } = require("chai");
const { ethers } = require("hardhat");

describe("VerificationContract", function () {
  it("verifies proof signature and stores claim/result hashes", async function () {
    const [admin, prover] = await ethers.getSigners();

    const Verification = await ethers.getContractFactory("VerificationContract");
    const verification = await Verification.deploy(admin.address);
    await verification.waitForDeployment();
    await verification.grantProver(prover.address);

    const claimHash = ethers.keccak256(ethers.toUtf8Bytes("claim-hash"));
    const resultHash = ethers.keccak256(ethers.toUtf8Bytes("result-hash"));
    const commitment = ethers.keccak256(ethers.toUtf8Bytes("commitment"));
    const message = ethers.keccak256(ethers.solidityPacked(["bytes32"], [commitment]));
    const sig = await prover.signMessage(ethers.getBytes(message));

    await verification.submitVerification(claimHash, resultHash, commitment, 8420, sig);
    const stored = await verification.resultsByClaimHash(claimHash);

    expect(stored.claimHash).to.equal(claimHash);
    expect(stored.resultHash).to.equal(resultHash);
    expect(stored.truthScoreBps).to.equal(8420);
    expect(stored.prover).to.equal(prover.address);
  });
});
