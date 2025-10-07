"""
Full Light Client baseline implementation for comparison with PQ-ZKBridge.

Simulates IBC-style light client verification where:
1. Block headers are stored on-chain
2. Validator signatures are verified on-chain
3. No zero-knowledge proofs are used

This represents the traditional approach to cross-chain verification.
"""

import time
import hashlib
import numpy as np
from typing import List, Dict, Tuple
from dilithium_py.dilithium import Dilithium2


class LightClientVerifier:
    """
    Light client verifier simulating IBC-style cross-chain verification.
    
    Stores headers on-chain and verifies all validator signatures directly.
    """
    
    def __init__(self, num_validators: int, security_level: str = "classical"):
        self.num_validators = num_validators
        self.security_level = security_level
        
        # Storage for headers and validator set
        self.stored_headers = []
        self.validator_pubkeys = []
        
        # Gas cost parameters (EVM)
        self.storage_gas_per_byte = 200  # SSTORE cold access
        self.ecdsa_verify_gas = 3000     # ecrecover precompile
        self.dilithium_verify_gas = 45000  # Estimated for post-quantum
        
    def store_header(self, header: bytes) -> Dict[str, int]:
        """
        Store a block header on-chain.
        
        In light client bridges, headers must be stored to maintain
        the state of the source chain on the destination chain.
        
        Args:
            header: Block header to store
            
        Returns:
            Gas cost breakdown
        """
        costs = {}
        
        # Base transaction cost
        costs['base'] = 21000
        
        # Storage cost for header
        # Typical header: 500-1000 bytes
        header_size = len(header)
        costs['header_storage'] = header_size * self.storage_gas_per_byte
        
        # Store metadata (height, timestamp, hash)
        metadata_size = 32 * 3  # 3 words
        costs['metadata_storage'] = metadata_size * self.storage_gas_per_byte
        
        # Merkle proof verification (if using SPV)
        # Typical: 10-15 hashes for merkle path
        costs['merkle_verification'] = 15 * 30  # 15 SHA256 operations
        
        # Store header
        self.stored_headers.append({
            'header': header,
            'timestamp': time.time(),
            'hash': hashlib.sha256(header).digest()
        })
        
        costs['total'] = sum(costs.values())
        return costs
    
    def register_validators(self, validator_pubkeys: List[bytes]) -> Dict[str, int]:
        """
        Register validator public keys on-chain.
        
        Must be done during initialization or validator set updates.
        
        Args:
            validator_pubkeys: List of validator public keys
            
        Returns:
            Gas cost breakdown
        """
        costs = {}
        
        # Base transaction
        costs['base'] = 21000
        
        # Store each validator pubkey
        # ECDSA pubkey: 33 bytes (compressed) or 65 bytes (uncompressed)
        # Dilithium pubkey: ~1312 bytes (Level 2)
        if self.security_level == "classical":
            pubkey_size = 65  # Uncompressed ECDSA
        else:
            pubkey_size = 1312  # Dilithium2
        
        for pk in validator_pubkeys:
            costs['validator_storage'] = costs.get('validator_storage', 0) + \
                                        pubkey_size * self.storage_gas_per_byte
        
        # Store validator set metadata
        costs['validator_metadata'] = 32 * 5 * self.storage_gas_per_byte
        
        self.validator_pubkeys = validator_pubkeys
        
        costs['total'] = sum(costs.values())
        return costs
    
    def verify_signatures(self, block_header: bytes, 
                         signatures: List[Tuple[bytes, bytes]]) -> Tuple[Dict, float, float]:
        """
        Verify validator signatures on-chain.
        
        This is the main operation in light client verification.
        Each signature must be verified individually on-chain.
        
        Args:
            block_header: Block header being verified
            signatures: List of (signature, pubkey) tuples
            
        Returns:
            (gas_costs, wall_time, cpu_time)
        """
        wall_start = time.time()
        cpu_start = time.process_time()
        
        costs = {}
        
        # Base transaction
        costs['base'] = 21000
        
        # Verify each signature
        valid_count = 0
        
        if self.security_level == "classical":
            # Classical ECDSA verification
            # In real EVM: ecrecover precompile
            for sig, pk in signatures:
                # Simulate ECDSA verification cost
                # ecrecover: 3000 gas
                costs['signature_verifications'] = costs.get('signature_verifications', 0) + \
                                                   self.ecdsa_verify_gas
                
                # Simulate verification computation
                hash_val = hashlib.sha256(block_header + pk).digest()
                if len(sig) == 65 and len(pk) >= 33:
                    valid_count += 1
        else:
            # Post-quantum Dilithium verification
            # Much more expensive than ECDSA
            for sig, pk in signatures:
                # Dilithium verification on-chain would be very expensive
                # Estimated: 15x more than ECDSA
                costs['signature_verifications'] = costs.get('signature_verifications', 0) + \
                                                   self.dilithium_verify_gas
                
                # Actual Dilithium verification
                try:
                    is_valid = Dilithium2.verify(pk, block_header, sig)
                    if is_valid:
                        valid_count += 1
                except:
                    pass
        
        # BFT threshold check
        threshold = int(np.ceil(len(signatures) * 0.67))
        consensus_valid = valid_count >= threshold
        
        # Additional logic cost
        costs['threshold_check'] = 500
        costs['state_update'] = 5000  # Update latest verified header
        
        costs['total'] = sum(costs.values())
        
        wall_end = time.time()
        cpu_end = time.process_time()
        
        result = {
            'gas_costs': costs,
            'valid_count': valid_count,
            'threshold': threshold,
            'consensus_valid': consensus_valid,
            'total_signatures': len(signatures)
        }
        
        return result, wall_end - wall_start, cpu_end - cpu_start
    
    def estimate_total_cost(self, num_headers: int = 1, 
                           num_signatures: int = None) -> Dict[str, int]:
        """
        Estimate total cost for light client bridge operation.
        
        Includes:
        - Initial validator registration
        - Header storage (periodic)
        - Signature verification (per header)
        
        Args:
            num_headers: Number of headers to store
            num_signatures: Number of signatures to verify per header
            
        Returns:
            Total gas cost breakdown
        """
        if num_signatures is None:
            num_signatures = self.num_validators
        
        costs = {}
        
        # One-time validator registration
        mock_pubkeys = [b'pubkey' + bytes([i]) for i in range(self.num_validators)]
        reg_costs = self.register_validators(mock_pubkeys)
        costs['initial_registration'] = reg_costs['total']
        
        # Per-header costs
        mock_header = b'HEADER' + b'\x00' * 500
        header_costs = self.store_header(mock_header)
        costs['header_storage_per'] = header_costs['total']
        costs['header_storage_total'] = header_costs['total'] * num_headers
        
        # Signature verification costs
        if self.security_level == "classical":
            verify_cost_per = self.ecdsa_verify_gas * num_signatures
        else:
            verify_cost_per = self.dilithium_verify_gas * num_signatures
        
        costs['signature_verification_per'] = verify_cost_per + 21000 + 5500
        costs['signature_verification_total'] = costs['signature_verification_per'] * num_headers
        
        # Total operational cost (amortized over multiple verifications)
        # Registration is one-time
        # Headers and signatures are per-verification
        costs['per_verification'] = costs['header_storage_per'] + \
                                   costs['signature_verification_per']
        
        costs['total_first_verification'] = costs['initial_registration'] + \
                                           costs['per_verification']
        
        costs['total_subsequent'] = costs['per_verification']
        
        return costs


def benchmark_light_client(num_validators: int, 
                          security_level: str = "classical",
                          num_rounds: int = 10) -> Dict:
    """
    Comprehensive benchmark of Light Client verification.
    
    Args:
        num_validators: Number of validators
        security_level: "classical" (ECDSA) or "post_quantum" (Dilithium)
        num_rounds: Number of benchmark rounds
        
    Returns:
        Dictionary with benchmark results
    """
    print(f"\n{'='*60}")
    print(f"Light Client Baseline Benchmark")
    print(f"Validators: {num_validators}")
    print(f"Security: {security_level}")
    print(f"{'='*60}\n")
    
    # Initialize verifier
    verifier = LightClientVerifier(num_validators, security_level)
    
    # Generate mock validator keys
    print("Generating validator keys...")
    if security_level == "classical":
        # Simulate ECDSA keys
        validator_keys = []
        for i in range(num_validators):
            pk = b'ECDSA_PK_' + bytes([i]) + np.random.bytes(56)  # 65 bytes total
            validator_keys.append(pk)
    else:
        # Real Dilithium keys
        validator_keys = []
        for i in range(num_validators):
            pk, sk = Dilithium2.keygen()
            validator_keys.append((pk, sk))
        print(f"Generated {num_validators} Dilithium2 key pairs")
    
    # Register validators (one-time cost)
    print("\nRegistering validators...")
    if security_level == "classical":
        reg_costs = verifier.register_validators(validator_keys)
    else:
        pubkeys = [pk for pk, sk in validator_keys]
        reg_costs = verifier.register_validators(pubkeys)
    print(f"Registration cost: {reg_costs['total']:,} gas")
    
    # Generate mock block header
    block_header = b"BLOCK_HEADER_" + np.random.bytes(32)
    
    # Generate signatures
    print("\nGenerating signatures...")
    signatures = []
    if security_level == "classical":
        # Simulate ECDSA signatures
        for pk in validator_keys:
            sig = np.random.bytes(65)  # r(32) + s(32) + v(1)
            signatures.append((sig, pk))
    else:
        # Real Dilithium signatures
        for pk, sk in validator_keys:
            sig = Dilithium2.sign(sk, block_header)
            signatures.append((sig, pk))
        print(f"Generated {num_validators} Dilithium2 signatures")
    
    # Store header (per-verification cost)
    print("\nStoring header...")
    header_costs = verifier.store_header(block_header)
    print(f"Header storage cost: {header_costs['total']:,} gas")
    
    # Warmup
    print("\nWarmup...")
    _, _, _ = verifier.verify_signatures(block_header, signatures)
    
    # Benchmark verification
    print(f"\nBenchmarking verification ({num_rounds} rounds)...")
    verify_times_wall = []
    verify_times_cpu = []
    gas_costs = []
    
    for i in range(num_rounds):
        result, wall_time, cpu_time = verifier.verify_signatures(block_header, signatures)
        
        verify_times_wall.append(wall_time)
        verify_times_cpu.append(cpu_time)
        gas_costs.append(result['gas_costs']['total'])
        
        print(f"  Round {i+1}: {wall_time:.3f}s, {result['gas_costs']['total']:,} gas, "
              f"valid={result['consensus_valid']} ({result['valid_count']}/{result['total_signatures']})")
    
    # Estimate total costs
    total_costs = verifier.estimate_total_cost(num_headers=1, num_signatures=num_validators)
    
    # Compile results
    results = {
        'num_validators': num_validators,
        'security_level': security_level,
        
        'registration': {
            'gas_cost': reg_costs['total'],
            'one_time': True
        },
        
        'header_storage': {
            'gas_cost': header_costs['total'],
            'per_verification': True
        },
        
        'verification': {
            'wall_time': {
                'mean': np.mean(verify_times_wall),
                'std': np.std(verify_times_wall),
                'min': np.min(verify_times_wall),
                'max': np.max(verify_times_wall),
                'median': np.median(verify_times_wall)
            },
            'cpu_time': {
                'mean': np.mean(verify_times_cpu),
                'std': np.std(verify_times_cpu),
                'min': np.min(verify_times_cpu),
                'max': np.max(verify_times_cpu),
                'median': np.median(verify_times_cpu)
            },
            'gas_cost': {
                'mean': int(np.mean(gas_costs)),
                'std': int(np.std(gas_costs)),
                'min': int(np.min(gas_costs)),
                'max': int(np.max(gas_costs))
            }
        },
        
        'total_costs': total_costs
    }
    
    # Print summary
    print(f"\n{'='*60}")
    print("SUMMARY")
    print(f"{'='*60}")
    print(f"Validators: {num_validators}")
    print(f"Security: {security_level}")
    print(f"\nOne-time Registration: {reg_costs['total']:,} gas")
    print(f"Header Storage (per verification): {header_costs['total']:,} gas")
    print(f"Signature Verification (per verification): {results['verification']['gas_cost']['mean']:,} gas")
    print(f"\nTotal per verification: {total_costs['per_verification']:,} gas")
    print(f"First verification (including registration): {total_costs['total_first_verification']:,} gas")
    print(f"\nVerification Time: {results['verification']['wall_time']['mean']:.3f} ± "
          f"{results['verification']['wall_time']['std']:.3f}s")
    print(f"CPU Time: {results['verification']['cpu_time']['mean']:.3f} ± "
          f"{results['verification']['cpu_time']['std']:.3f}s")
    print(f"{'='*60}\n")
    
    return results


def compare_security_levels(num_validators: int, num_rounds: int = 5) -> Dict:
    """
    Compare classical ECDSA vs post-quantum Dilithium light client.
    
    Args:
        num_validators: Number of validators
        num_rounds: Number of benchmark rounds
        
    Returns:
        Comparison results
    """
    print(f"\n{'='*70}")
    print(f"LIGHT CLIENT COMPARISON: Classical vs Post-Quantum")
    print(f"{'='*70}")
    
    # Benchmark classical
    print("\n### CLASSICAL (ECDSA) ###")
    classical_results = benchmark_light_client(
        num_validators, 
        security_level="classical",
        num_rounds=num_rounds
    )
    
    # Benchmark post-quantum
    print("\n### POST-QUANTUM (Dilithium2) ###")
    pq_results = benchmark_light_client(
        num_validators,
        security_level="post_quantum", 
        num_rounds=num_rounds
    )
    
    # Comparison
    comparison = {
        'classical': classical_results,
        'post_quantum': pq_results,
        'ratio': {
            'gas_cost': pq_results['total_costs']['per_verification'] / \
                       classical_results['total_costs']['per_verification'],
            'verification_time': pq_results['verification']['wall_time']['mean'] / \
                               classical_results['verification']['wall_time']['mean']
        }
    }
    
    print(f"\n{'='*70}")
    print("COMPARISON SUMMARY")
    print(f"{'='*70}")
    print(f"Gas Cost Ratio (PQ/Classical): {comparison['ratio']['gas_cost']:.2f}x")
    print(f"Time Ratio (PQ/Classical): {comparison['ratio']['verification_time']:.2f}x")
    print(f"\nClassical: {classical_results['total_costs']['per_verification']:,} gas")
    print(f"Post-Quantum: {pq_results['total_costs']['per_verification']:,} gas")
    print(f"{'='*70}\n")
    
    return comparison


