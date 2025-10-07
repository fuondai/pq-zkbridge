"""
On-chain verification gas cost estimation for PQ-ZKBridge.

Estimates gas costs for verifying lattice-based ZKP on EVM-compatible chains.
"""

from typing import Dict


class GasEstimator:
    """
    Estimates gas cost for on-chain ZKP verification.
    
    Model based on:
    - Field operations
    - Hash operations  
    - Signature verification
    - Polynomial operations
    - Pairing-equivalent operations
    """
    
    def __init__(self, config: dict):
        self.base_gas = config['base_gas']
        self.field_op_gas = config['field_op_gas']
        self.hash_gas = config['hash_gas']
        self.sig_verify_gas = config['signature_verify_gas']
        self.pairing_equiv_gas = config['pairing_equiv_gas']
    
    def estimate_zkp_verification_gas(self, lattice_params: dict, 
                                      circuit_config: dict) -> Dict[str, int]:
        """
        Estimate gas cost for verifying a lattice-based ZKP.
        
        Returns breakdown of gas costs by operation type.
        """
        n = lattice_params['n']
        k = lattice_params['k']
        l = lattice_params['l']
        q = lattice_params['q']
        num_sigs = circuit_config['num_signatures']
        
        costs = {}
        
        # Base transaction cost
        costs['base'] = self.base_gas
        
        # Deserialize proof (memory operations)
        # Cost scales with proof size
        proof_size_words = ((k + 1 + l) * n * 8) // 32  # 32 bytes per word
        costs['deserialization'] = proof_size_words * 3  # ~3 gas per word
        
        # Challenge recomputation (hashing)
        # Hash block header + commitment
        hash_operations = 2  # SHA256 twice
        costs['challenge_hash'] = hash_operations * self.hash_gas
        
        # Challenge expansion (SHAKE256)
        # Approximate cost of SHAKE expansion
        costs['challenge_expand'] = 100 * self.field_op_gas
        
        # Response verification (polynomial operations)
        # Check bounds on l response polynomials
        # Each polynomial has n coefficients
        # Bound check: load coefficient, compare, branch
        bound_checks = l * n
        costs['bound_checks'] = bound_checks * self.field_op_gas
        
        # Commitment verification
        # In a real system, this involves:
        # - Pairing check (for pairing-based SNARKs), or
        # - Polynomial evaluation + hash (for lattice-based)
        # We estimate as equivalent to multiple field operations
        commitment_ops = k * l * n
        costs['commitment_verify'] = commitment_ops * self.field_op_gas // 10  # Amortized
        
        # Signature count verification
        # Check that valid_sig_count >= threshold
        costs['consensus_check'] = 100  # Simple comparison
        
        # Pairing-equivalent operation
        # Lattice-based verification typically requires less than a pairing,
        # but we include a fraction for the main verification equation
        costs['main_verification'] = self.pairing_equiv_gas // 2
        
        # Total gas cost
        costs['total'] = sum(costs.values())
        
        return costs
    
    def estimate_batch_verification_gas(self, lattice_params: dict,
                                       circuit_config: dict,
                                       batch_size: int) -> Dict[str, int]:
        """
        Estimate gas cost for batch verification of multiple proofs.
        
        Batch verification can amortize some costs.
        """
        single_cost = self.estimate_zkp_verification_gas(lattice_params, circuit_config)
        
        # Costs that scale linearly with batch size
        linear_costs = [
            'deserialization',
            'challenge_hash',
            'challenge_expand',
            'bound_checks'
        ]
        
        # Costs that can be partially amortized
        amortized_costs = [
            'commitment_verify',
            'main_verification'
        ]
        
        batch_costs = {'base': self.base_gas}
        
        for cost_type in linear_costs:
            batch_costs[cost_type] = single_cost[cost_type] * batch_size
        
        for cost_type in amortized_costs:
            # Amortization factor: batch verification is typically ~70% of individual
            amortization = 0.7
            batch_costs[cost_type] = int(single_cost[cost_type] * batch_size * amortization)
        
        batch_costs['consensus_check'] = single_cost['consensus_check']
        batch_costs['total'] = sum(batch_costs.values())
        
        return batch_costs
    
    def estimate_signature_verification_gas(self, num_signatures: int) -> int:
        """
        Estimate gas for on-chain signature verification.
        
        This would be needed if signatures are verified on-chain directly
        rather than inside the ZKP.
        """
        # Dilithium signature verification on-chain would be very expensive
        # Each verification involves:
        # - NTT transforms (n log n operations)
        # - Matrix-vector multiplication (k * l * n operations)
        # - Polynomial operations
        
        # Rough estimate: 10-20x more expensive than ECDSA
        ecdsa_gas = 3000
        dilithium_gas = ecdsa_gas * 15
        
        return num_signatures * dilithium_gas
    
    def compare_with_alternatives(self, our_gas: int, lattice_params: dict) -> Dict[str, int]:
        """
        Compare gas costs with alternative bridge designs.
        
        Returns gas cost estimates for different approaches.
        """
        comparison = {}
        
        # Our PQ-ZKP approach
        comparison['pq_zkp'] = our_gas
        
        # Classical ZKP (Groth16)
        # Groth16 verification: 2 pairings + some field ops
        comparison['groth16_zkp'] = 2 * self.pairing_equiv_gas + 10000
        
        # Light client approach (IBC-style)
        # Store headers + verify signatures on-chain
        num_validators = lattice_params.get('num_validators', 100)
        header_storage = 500 * 32  # ~500 bytes per header
        sig_verification = self.estimate_signature_verification_gas(num_validators)
        comparison['light_client'] = self.base_gas + header_storage + sig_verification
        
        # Optimistic bridge with fraud proofs
        # Cheap happy path, but expensive fraud proofs
        comparison['optimistic_happy'] = self.base_gas + 50000
        comparison['optimistic_fraud'] = self.base_gas + sig_verification
        
        return comparison


