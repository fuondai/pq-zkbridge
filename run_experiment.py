#!/usr/bin/env python3
"""
Main experiment runner for PQ-ZKBridge benchmarks.

Measures:
- proof_generation_time (s)
- proof_size (bytes)
- onchain_verification_gas_estimate (gas units)
- prover_cost_cpu_seconds (CPU seconds)
"""

import argparse
import yaml
import json
import time
import os
import sys
from pathlib import Path
from datetime import datetime
from typing import Dict, List

import numpy as np

from src.lattice_crypto import LatticeParams, benchmark_lattice_ops
from src.zkp_production import ProductionZKPCircuit, generate_validators_and_signatures
from src.gas_estimator import GasEstimator


def load_config(config_path: str) -> dict:
    """Load experiment configuration from YAML file."""
    with open(config_path, 'r') as f:
        config = yaml.safe_load(f)
    return config


def setup_output_directory(experiment_name: str) -> Path:
    """Create output directory for experiment results."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = Path("results") / f"{experiment_name}_{timestamp}"
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Create subdirectories
    (output_dir / "plots").mkdir(exist_ok=True)
    
    return output_dir


def run_micro_benchmarks(lattice_params: LatticeParams, output_dir: Path) -> dict:
    """
    Run micro-benchmarks of lattice operations.
    
    Documents performance of core primitives.
    """
    print("\n=== Running Micro-Benchmarks ===")
    
    micro_results = benchmark_lattice_ops(lattice_params, num_iterations=100)
    
    print("\nMicro-benchmark Results:")
    for op, time_ms in micro_results.items():
        print(f"  {op}: {time_ms:.3f} ms")
    
    # Save micro-benchmark results
    with open(output_dir / "micro_benchmarks.json", 'w') as f:
        json.dump(micro_results, f, indent=2)
    
    return micro_results


def run_single_proof_generation(circuit: ProductionZKPCircuit, block_header: bytes,
                                validators: List, output_dir: Path,
                                save_proof: bool = False) -> Dict:
    """
    Run a single proof generation and measure metrics.
    
    Returns:
        Dictionary with measured metrics
    """
    # Generate proof (REAL Dilithium2 batch proof)
    proof_bytes, wall_time, cpu_time = circuit.prove(block_header, validators)
    
    # Measure proof size
    proof_size = len(proof_bytes)
    
    # Save proof if requested
    if save_proof:
        proof_path = output_dir / "sample_proof.bin"
        with open(proof_path, 'wb') as f:
            f.write(proof_bytes)
    
    return {
        'proof_generation_time': wall_time,
        'proof_size': proof_size,
        'prover_cost_cpu_seconds': cpu_time,
        'valid_sig_count': len(validators)
    }


def run_main_experiment(config: dict, output_dir: Path) -> Dict:
    """
    Run the main PQ-ZKBridge experiment.
    
    Returns:
        Dictionary with all measured metrics
    """
    print("\n=== PQ-ZKBridge Experimental Benchmark ===")
    print(f"Configuration: {config['experiment']['name']}")
    print(f"Description: {config['experiment']['description']}\n")
    
    # Initialize components
    lattice_params = LatticeParams(config['lattice_params'])
    circuit = ProductionZKPCircuit(lattice_params, config['zkp_circuit'])
    gas_estimator = GasEstimator(config['verification'])
    
    # Print configuration summary
    print("Lattice Parameters:")
    print(f"  n (ring dimension): {lattice_params.n}")
    print(f"  q (modulus): {lattice_params.q}")
    print(f"  k x l (module rank): {lattice_params.k} x {lattice_params.l}")
    print(f"\nConsensus Parameters:")
    print(f"  Validators: {config['consensus']['num_validators']}")
    print(f"  Signatures to verify: {config['zkp_circuit']['num_signatures']}")
    print(f"  BFT threshold: {config['consensus']['bft_threshold']}")
    print(f"\nProver Configuration:")
    print(f"  Benchmark rounds: {config['prover']['num_rounds']}")
    print(f"  Warmup rounds: {config['prover']['warmup_rounds']}")
    
    # Run micro-benchmarks
    micro_results = run_micro_benchmarks(lattice_params, output_dir)
    
    # Generate validators with REAL Dilithium2
    print("\n=== Generating Validators (REAL Dilithium2) ===")
    num_validators = config['zkp_circuit']['num_signatures']
    block_header = b"BLOCK_HEADER_" + os.urandom(32)
    
    # Generate REAL signatures
    validators, validator_pubkeys = generate_validators_and_signatures(
        num_validators, block_header, lattice_params
    )
    print(f"Generated {len(validators)} REAL Dilithium2 signatures")
    
    # Warmup rounds
    print(f"\n=== Warmup ({config['prover']['warmup_rounds']} rounds) ===")
    for i in range(config['prover']['warmup_rounds']):
        _ = run_single_proof_generation(circuit, block_header, validators, 
                                       output_dir, save_proof=False)
        print(f"Warmup round {i+1} complete")
    
    # Benchmark rounds
    print(f"\n=== Benchmark Rounds ({config['prover']['num_rounds']} rounds) ===")
    measurements = []
    
    for i in range(config['prover']['num_rounds']):
        print(f"\nRound {i+1}/{config['prover']['num_rounds']}:")
        
        # Run proof generation
        save_proof = (i == 0) and config['output']['save_proof']
        metrics = run_single_proof_generation(circuit, block_header, validators,
                                             output_dir, save_proof=save_proof)
        
        measurements.append(metrics)
        
        # Print round results
        print(f"  Proof generation time: {metrics['proof_generation_time']:.3f} s")
        print(f"  Proof size: {metrics['proof_size']:,} bytes ({metrics['proof_size']/1024:.2f} KB)")
        print(f"  CPU time: {metrics['prover_cost_cpu_seconds']:.3f} s")
        print(f"  Valid signatures: {metrics['valid_sig_count']}/{num_validators}")
    
    # Compute statistics
    print("\n=== Computing Statistics ===")
    
    stats = {
        'proof_generation_time': {
            'mean': np.mean([m['proof_generation_time'] for m in measurements]),
            'std': np.std([m['proof_generation_time'] for m in measurements]),
            'min': np.min([m['proof_generation_time'] for m in measurements]),
            'max': np.max([m['proof_generation_time'] for m in measurements]),
            'median': np.median([m['proof_generation_time'] for m in measurements])
        },
        'proof_size': {
            'mean': np.mean([m['proof_size'] for m in measurements]),
            'std': np.std([m['proof_size'] for m in measurements]),
            'min': int(np.min([m['proof_size'] for m in measurements])),
            'max': int(np.max([m['proof_size'] for m in measurements])),
            'median': int(np.median([m['proof_size'] for m in measurements]))
        },
        'prover_cost_cpu_seconds': {
            'mean': np.mean([m['prover_cost_cpu_seconds'] for m in measurements]),
            'std': np.std([m['prover_cost_cpu_seconds'] for m in measurements]),
            'min': np.min([m['prover_cost_cpu_seconds'] for m in measurements]),
            'max': np.max([m['prover_cost_cpu_seconds'] for m in measurements]),
            'median': np.median([m['prover_cost_cpu_seconds'] for m in measurements])
        }
    }
    
    # Estimate gas costs
    print("\n=== Estimating On-Chain Verification Gas ===")
    
    gas_breakdown = gas_estimator.estimate_zkp_verification_gas(
        config['lattice_params'], config['zkp_circuit'])
    
    print("\nGas Cost Breakdown:")
    for component, gas in gas_breakdown.items():
        if component != 'total':
            print(f"  {component}: {gas:,} gas")
    print(f"\n  TOTAL: {gas_breakdown['total']:,} gas")
    
    # Estimate USD cost (assuming $2000 ETH, 30 gwei gas price)
    eth_price = 2000
    gas_price_gwei = 30
    eth_cost = (gas_breakdown['total'] * gas_price_gwei) / 1e9
    usd_cost = eth_cost * eth_price
    print(f"\n  Estimated cost: {eth_cost:.6f} ETH (${usd_cost:.2f} @ ${eth_price} ETH, {gas_price_gwei} gwei)")
    
    # Compare with alternatives
    print("\n=== Comparison with Alternative Approaches ===")
    comparison = gas_estimator.compare_with_alternatives(
        gas_breakdown['total'], 
        {**config['lattice_params'], 'num_validators': config['consensus']['num_validators']})
    
    for approach, gas in comparison.items():
        eth_cost = (gas * gas_price_gwei) / 1e9
        usd_cost = eth_cost * eth_price
        print(f"  {approach}: {gas:,} gas (${usd_cost:.2f})")
    
    # Compile final results
    results = {
        'experiment': config['experiment'],
        'configuration': {
            'lattice_params': config['lattice_params'],
            'consensus': config['consensus'],
            'zkp_circuit': config['zkp_circuit']
        },
        'micro_benchmarks': micro_results,
        'measurements': {
            'raw': measurements,
            'statistics': stats
        },
        'gas_estimation': {
            'breakdown': gas_breakdown,
            'comparison': comparison
        },
        'summary': {
            'proof_generation_time_mean_s': stats['proof_generation_time']['mean'],
            'proof_size_mean_bytes': int(stats['proof_size']['mean']),
            'onchain_verification_gas_estimate': gas_breakdown['total'],
            'prover_cost_cpu_seconds_mean': stats['prover_cost_cpu_seconds']['mean']
        }
    }
    
    return results


def save_results(results: Dict, output_dir: Path):
    """Save experiment results to files."""
    
    # Save complete results as JSON
    with open(output_dir / "metrics.json", 'w') as f:
        json.dump(results, f, indent=2)
    
    # Generate human-readable summary
    with open(output_dir / "summary.txt", 'w') as f:
        f.write("PQ-ZKBridge Experimental Results\n")
        f.write("=" * 50 + "\n\n")
        
        f.write(f"Experiment: {results['experiment']['name']}\n")
        f.write(f"Description: {results['experiment']['description']}\n\n")
        
        f.write("Configuration:\n")
        f.write(f"  Ring dimension (n): {results['configuration']['lattice_params']['n']}\n")
        f.write(f"  Module rank (kxl): {results['configuration']['lattice_params']['k']}x{results['configuration']['lattice_params']['l']}\n")
        f.write(f"  Validators: {results['configuration']['consensus']['num_validators']}\n")
        f.write(f"  Signatures verified: {results['configuration']['zkp_circuit']['num_signatures']}\n\n")
        
        f.write("Core Metrics (Mean ± Std):\n")
        stats = results['measurements']['statistics']
        f.write(f"  Proof Generation Time: {stats['proof_generation_time']['mean']:.3f} ± {stats['proof_generation_time']['std']:.3f} s\n")
        f.write(f"  Proof Size: {stats['proof_size']['mean']:.0f} ± {stats['proof_size']['std']:.0f} bytes ({stats['proof_size']['mean']/1024:.2f} KB)\n")
        f.write(f"  Prover CPU Cost: {stats['prover_cost_cpu_seconds']['mean']:.3f} ± {stats['prover_cost_cpu_seconds']['std']:.3f} s\n")
        f.write(f"  On-Chain Gas Estimate: {results['gas_estimation']['breakdown']['total']:,} gas\n\n")
        
        f.write("Micro-Benchmarks:\n")
        for op, time_ms in results['micro_benchmarks'].items():
            f.write(f"  {op}: {time_ms:.3f} ms\n")
        
        f.write("\nGas Cost Breakdown:\n")
        for component, gas in results['gas_estimation']['breakdown'].items():
            if component != 'total':
                f.write(f"  {component}: {gas:,} gas\n")
        f.write(f"  TOTAL: {results['gas_estimation']['breakdown']['total']:,} gas\n")
    
    print(f"\nResults saved to {output_dir}")
    print(f"  - metrics.json: Complete measurements")
    print(f"  - summary.txt: Human-readable summary")
    if (output_dir / "sample_proof.bin").exists():
        proof_size = (output_dir / "sample_proof.bin").stat().st_size
        print(f"  - sample_proof.bin: Sample proof ({proof_size:,} bytes)")


def generate_plots(results: Dict, output_dir: Path):
    """Generate visualization plots."""
    try:
        import matplotlib.pyplot as plt
        
        plots_dir = output_dir / "plots"
        
        # Plot 1: Proof generation time distribution
        measurements = results['measurements']['raw']
        times = [m['proof_generation_time'] for m in measurements]
        
        plt.figure(figsize=(10, 6))
        plt.hist(times, bins=min(20, len(times)), edgecolor='black', alpha=0.7)
        plt.axvline(np.mean(times), color='r', linestyle='--', 
                   label=f'Mean: {np.mean(times):.3f}s')
        plt.xlabel('Proof Generation Time (s)')
        plt.ylabel('Frequency')
        plt.title('Distribution of Proof Generation Time')
        plt.legend()
        plt.grid(alpha=0.3)
        plt.savefig(plots_dir / "proof_time_distribution.png", dpi=300, bbox_inches='tight')
        plt.close()
        
        # Plot 2: Gas cost comparison
        comparison = results['gas_estimation']['comparison']
        
        plt.figure(figsize=(12, 6))
        approaches = list(comparison.keys())
        gases = list(comparison.values())
        colors = ['red' if 'pq_zkp' in k else 'blue' for k in approaches]
        
        plt.bar(approaches, gases, color=colors, alpha=0.7, edgecolor='black')
        plt.ylabel('Gas Cost')
        plt.title('Gas Cost Comparison: PQ-ZKP vs Alternatives')
        plt.xticks(rotation=45, ha='right')
        plt.grid(axis='y', alpha=0.3)
        plt.tight_layout()
        plt.savefig(plots_dir / "gas_comparison.png", dpi=300, bbox_inches='tight')
        plt.close()
        
        # Plot 3: Metrics summary
        fig, axes = plt.subplots(2, 2, figsize=(14, 10))
        
        # Proof generation time
        ax = axes[0, 0]
        ax.bar(['Mean', 'Min', 'Max'], 
               [results['summary']['proof_generation_time_mean_s'],
                results['measurements']['statistics']['proof_generation_time']['min'],
                results['measurements']['statistics']['proof_generation_time']['max']],
               color=['blue', 'green', 'red'], alpha=0.7, edgecolor='black')
        ax.set_ylabel('Time (s)')
        ax.set_title('Proof Generation Time')
        ax.grid(axis='y', alpha=0.3)
        
        # Proof size
        ax = axes[0, 1]
        proof_size_kb = results['summary']['proof_size_mean_bytes'] / 1024
        ax.bar(['Proof Size'], [proof_size_kb], color='purple', alpha=0.7, edgecolor='black')
        ax.set_ylabel('Size (KB)')
        ax.set_title(f'Proof Size: {proof_size_kb:.2f} KB')
        ax.grid(axis='y', alpha=0.3)
        
        # CPU cost
        ax = axes[1, 0]
        ax.bar(['CPU Cost'], [results['summary']['prover_cost_cpu_seconds_mean']], 
               color='orange', alpha=0.7, edgecolor='black')
        ax.set_ylabel('CPU Time (s)')
        ax.set_title('Prover CPU Cost')
        ax.grid(axis='y', alpha=0.3)
        
        # Gas cost
        ax = axes[1, 1]
        gas_cost_k = results['summary']['onchain_verification_gas_estimate'] / 1000
        ax.bar(['Gas Cost'], [gas_cost_k], color='brown', alpha=0.7, edgecolor='black')
        ax.set_ylabel('Gas (thousands)')
        ax.set_title(f'Verification Gas: {gas_cost_k:.0f}k')
        ax.grid(axis='y', alpha=0.3)
        
        plt.tight_layout()
        plt.savefig(plots_dir / "metrics_summary.png", dpi=300, bbox_inches='tight')
        plt.close()
        
        print(f"  - plots/: Visualization charts generated")
        
    except ImportError:
        print("  (matplotlib not available, skipping plots)")
    except Exception as e:
        print(f"  Error generating plots: {e}")


def main():
    parser = argparse.ArgumentParser(
        description="PQ-ZKBridge Experimental Framework")
    parser.add_argument('--config', type=str, required=True,
                       help='Path to experiment configuration (YAML)')
    parser.add_argument('--output', type=str, default=None,
                       help='Custom output directory (default: auto-generated)')
    
    args = parser.parse_args()
    
    # Load configuration
    print(f"Loading configuration from {args.config}")
    config = load_config(args.config)
    
    # Setup output directory
    if args.output:
        output_dir = Path(args.output)
        output_dir.mkdir(parents=True, exist_ok=True)
    else:
        output_dir = setup_output_directory(config['experiment']['name'])
    
    print(f"Output directory: {output_dir}")
    
    # Save configuration
    with open(output_dir / "config.yaml", 'w') as f:
        yaml.dump(config, f, default_flow_style=False)
    
    # Run experiment
    try:
        results = run_main_experiment(config, output_dir)
        
        # Save results
        save_results(results, output_dir)
        
        # Generate plots
        if config['output']['generate_plots']:
            generate_plots(results, output_dir)
        
        # Print final summary
        print("\n" + "=" * 60)
        print("EXPERIMENT COMPLETE")
        print("=" * 60)
        print("\nCore Metrics Summary:")
        print(f"  Proof Generation Time: {results['summary']['proof_generation_time_mean_s']:.3f} s")
        print(f"  Proof Size: {results['summary']['proof_size_mean_bytes']:,} bytes ({results['summary']['proof_size_mean_bytes']/1024:.2f} KB)")
        print(f"  On-Chain Gas Estimate: {results['summary']['onchain_verification_gas_estimate']:,} gas")
        print(f"  Prover CPU Cost: {results['summary']['prover_cost_cpu_seconds_mean']:.3f} s")
        print(f"\nResults directory: {output_dir}")
        print("=" * 60 + "\n")
        
        return 0
        
    except Exception as e:
        print(f"\nError during experiment: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())


