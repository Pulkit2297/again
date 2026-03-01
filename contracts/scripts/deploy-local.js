const { ethers } = require("hardhat");

async function main() {
  const [deployer] = await ethers.getSigners();
  console.log("Deploying contracts with:", deployer.address);

  const VerificationContract = await ethers.getContractFactory("VerificationContract");
  const verificationContract = await VerificationContract.deploy(deployer.address);
  await verificationContract.waitForDeployment();

  console.log("VerificationContract:", await verificationContract.getAddress());
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
