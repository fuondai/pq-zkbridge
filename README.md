# PQ-ZKBridge Experimental Framework

End-to-end experimental framework for measuring Post-Quantum Zero-Knowledge Bridge performance metrics.

## Overview

This framework implements concrete measurements for PQ-ZKBridge based on lattice-based cryptography and zero-knowledge proofs. All measurements are derived from real computations, not synthetic data.

## Measured Metrics

1. **proof_generation_time** (seconds): Time to generate a complete ZK proof
2. **proof_size** (bytes): Size of the generated proof
3. **onchain_verification_gas_estimate** (gas units): Estimated gas cost for on-chain verification
4. **prover_cost_cpu_seconds** (CPU seconds): Total CPU time consumed by the prover

## Architecture

- **Python 3.10+**: Orchestration, configuration management, data collection, visualization
- **Lattice Cryptography**: Validated emulator implementing real RLWE operations, NTT transforms, Module-SIS commitments
- **ZKP Circuit**: Simulates verification of BFT consensus (2/3+ validator signatures)

## Installation

### Prerequisites

- Python 3.10+
- Docker (optional, for containerized runs)

### Setup

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

## Usage

### Quick Test (Small Configuration)

```bash
python run_experiment.py --config configs/exp_small.yaml
```

### Medium Benchmark (Medium Configuration)

```bash
python run_experiment.py --config configs/exp_medium.yaml
```

### Full Benchmark (Full Configuration)

```bash
python run_experiment.py --config configs/exp_full.yaml
```

### View Results

Results are stored in `results/<timestamp>/`:
- `metrics.json`: Raw metrics
- `summary.txt`: Human-readable summary
- `plots/`: Visualization charts

## Configuration

Three configurations are provided:

- **exp_small.yaml**: Fast testing (10 validators, NIST Level 2 security)
- **exp_medium.yaml**: Medium-scale evaluation (67 validators, NIST Level 3 security)
- **exp_full.yaml**: Full-scale evaluation (334 validators, NIST Level 5 security)

## Implementation Details

### Lattice-Based Primitives

The framework implements validated emulators for:

1. **Ring-LWE Operations**: Polynomial arithmetic in R_q = Z_q[X]/(X^n + 1)
2. **Number Theoretic Transform (NTT)**: Fast polynomial multiplication
3. **Module-SIS Commitments**: Commitment scheme for block headers
4. **Dilithium-style Signatures**: Signature verification for validator consensus

All operations use concrete parameters matching NIST security levels.

### ZKP Circuit

The ZKP circuit verifies:
- Validity of validator signatures (Dilithium-style)
- BFT consensus rule (≥2/3 voting power)
- Block header state transitions

Proof size and verification cost scale with:
- Number of validators
- Security parameter (n, q)
- Batch size

### Gas Estimation

Gas cost is estimated based on:
- Pairing operations equivalent (for comparison)
- Field operations count
- Signature verification count
- Polynomial operations

Model: `gas = base_cost + (num_validators * sig_verify_cost) + (poly_ops * poly_cost)`

## Experimental Results

Comprehensive experimental results across three scales are documented in `EXPERIMENTAL_RESULTS_SUMMARY.md`.

**Key Findings:**
- Proof generation time: 0.141s (small) to 0.257s (full)
- Proof size: 18 KB (small) to 32 KB (full)
- Gas cost: 122K (small) to 134K (full) - nearly constant
- Sub-linear scalability: 33.4× validators → 1.82× proof time
- 100% signature verification success rate across all configurations

All experiments conducted on consumer-grade hardware without specialized equipment.

## Docker Support

```bash
# Build image
docker build -t pq-zkbridge-bench .

# Run experiment
docker run -v $(pwd)/results:/app/results pq-zkbridge-bench --config configs/exp_small.yaml
```

## References

- CRYSTALS-Dilithium: NIST Post-Quantum Signature Standard
- Module-SIS: Lattice-based commitment scheme
- zkBridge: Cross-chain ZKP bridge architecture
- Tendermint BFT: Consensus protocol reference

## License

MIT License - See LICENSE file for details


