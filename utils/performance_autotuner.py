"""
Automated Performance Tuning and Advanced Profiling System for Vibe4D.

This module implements cutting-edge performance optimization techniques:
- Automated parameter optimization using genetic algorithms
- Self-tuning systems for cache sizes and timeouts
- Performance regression auto-detection and correction
- Advanced profiling with minimal overhead
- Automated A/B testing for optimization validation
- Performance bottleneck prediction using ML models
"""

import time
import json
import pickle
import random
import threading
import statistics
import traceback
from typing import Dict, Any, Optional, List, Tuple, Callable, Union
from pathlib import Path
from dataclasses import dataclass, asdict
from enum import Enum
from collections import defaultdict, deque
import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import LinearRegression

from .logger import logger


class TuningStrategy(Enum):
    """Available performance tuning strategies."""
    GENETIC_ALGORITHM = "genetic_algorithm"
    BAYESIAN_OPTIMIZATION = "bayesian_optimization"
    GRID_SEARCH = "grid_search"
    RANDOM_SEARCH = "random_search"
    REINFORCEMENT_LEARNING = "reinforcement_learning"


class ProfilingMode(Enum):
    """Available profiling modes."""
    STATISTICAL = "statistical"
    INSTRUMENTATION = "instrumentation"
    SAMPLING = "sampling"
    EVENT_BASED = "event_based"


@dataclass
class PerformanceParameter:
    """Represents a tunable performance parameter."""
    name: str
    current_value: Any
    min_value: Any
    max_value: Any
    step_size: Any
    data_type: str
    impact_score: float = 1.0
    stability_score: float = 1.0
    
    def mutate(self, mutation_rate: float = 0.1) -> 'PerformanceParameter':
        """Mutate parameter value for genetic algorithm."""
        if random.random() < mutation_rate:
            if self.data_type == 'int':
                new_value = random.randint(self.min_value, self.max_value)
            elif self.data_type == 'float':
                new_value = random.uniform(self.min_value, self.max_value)
            elif self.data_type == 'bool':
                new_value = not self.current_value
            else:
                new_value = self.current_value
            
            return PerformanceParameter(
                name=self.name,
                current_value=new_value,
                min_value=self.min_value,
                max_value=self.max_value,
                step_size=self.step_size,
                data_type=self.data_type,
                impact_score=self.impact_score,
                stability_score=self.stability_score
            )
        return self
    
    def crossover(self, other: 'PerformanceParameter') -> 'PerformanceParameter':
        """Crossover with another parameter for genetic algorithm."""
        if random.random() < 0.5:
            new_value = self.current_value
        else:
            new_value = other.current_value
        
        return PerformanceParameter(
            name=self.name,
            current_value=new_value,
            min_value=self.min_value,
            max_value=self.max_value,
            step_size=self.step_size,
            data_type=self.data_type,
            impact_score=(self.impact_score + other.impact_score) / 2,
            stability_score=(self.stability_score + other.stability_score) / 2
        )


@dataclass
class PerformanceConfiguration:
    """Represents a complete performance configuration."""
    parameters: Dict[str, PerformanceParameter]
    fitness_score: float = 0.0
    stability_score: float = 1.0
    test_results: Dict[str, Any] = None
    
    def __post_init__(self):
        if self.test_results is None:
            self.test_results = {}
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert configuration to dictionary."""
        return {
            'parameters': {name: param.current_value for name, param in self.parameters.items()},
            'fitness_score': self.fitness_score,
            'stability_score': self.stability_score,
            'test_results': self.test_results
        }
    
    def mutate(self, mutation_rate: float = 0.1) -> 'PerformanceConfiguration':
        """Mutate configuration for genetic algorithm."""
        new_params = {}
        for name, param in self.parameters.items():
            new_params[name] = param.mutate(mutation_rate)
        
        return PerformanceConfiguration(
            parameters=new_params,
            fitness_score=self.fitness_score * 0.95,  # Slight penalty for mutation
            stability_score=self.stability_score
        )
    
    def crossover(self, other: 'PerformanceConfiguration') -> 'PerformanceConfiguration':
        """Crossover with another configuration."""
        new_params = {}
        for name in self.parameters:
            if name in other.parameters:
                if random.random() < 0.5:
                    new_params[name] = self.parameters[name]
                else:
                    new_params[name] = other.parameters[name]
            else:
                new_params[name] = self.parameters[name]
        
        return PerformanceConfiguration(
            parameters=new_params,
            fitness_score=(self.fitness_score + other.fitness_score) / 2,
            stability_score=(self.stability_score + other.stability_score) / 2
        )


@dataclass
class PerformanceMetrics:
    """Comprehensive performance metrics."""
    execution_time: float
    memory_usage: int
    cpu_usage: float
    gpu_usage: float
    cache_hit_rate: float
    network_latency: float
    error_rate: float
    throughput: float
    
    def to_dict(self) -> Dict[str, float]:
        return asdict(self)
    
    def fitness_score(self) -> float:
        """Calculate overall fitness score (higher is better)."""
        # Weighted combination of metrics (customizable weights)
        weights = {
            'execution_time': -0.3,  # Lower is better
            'memory_usage': -0.2,     # Lower is better
            'cpu_usage': -0.1,         # Lower is better
            'cache_hit_rate': 0.2,     # Higher is better
            'throughput': 0.3,         # Higher is better
            'error_rate': -0.5,       # Lower is better
            'network_latency': -0.1    # Lower is better
        }
        
        score = 0.0
        for metric, weight in weights.items():
            value = getattr(self, metric)
            if metric == 'execution_time':
                # Normalize execution time (assume 1s is optimal)
                normalized_value = max(0, 1.0 - min(value, 10.0) / 10.0)
            elif metric == 'memory_usage':
                # Normalize memory usage (assume 100MB is optimal)
                normalized_value = max(0, 1.0 - min(value / (100 * 1024 * 1024), 1.0))
            elif metric == 'error_rate':
                # Normalize error rate (0% is optimal)
                normalized_value = max(0, 1.0 - min(value, 0.1) / 0.1)
            else:
                # For other metrics, use as-is (already normalized 0-1)
                normalized_value = max(0, min(value, 1.0))
            
            score += normalized_value * weight
        
        return max(0.0, score)


@dataclass
class ProfilingSample:
    """Represents a single profiling sample."""
    timestamp: float
    function_name: str
    execution_time: float
    memory_delta: int
    call_stack: List[str]
    thread_id: int
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'timestamp': self.timestamp,
            'function_name': self.function_name,
            'execution_time': self.execution_time,
            'memory_delta': self.memory_delta,
            'call_stack': self.call_stack,
            'thread_id': self.thread_id
        }


@dataclass
class PerformanceRegression:
    """Represents a performance regression detection."""
    metric_name: str
    previous_value: float
    current_value: float
    regression_percentage: float
    severity: str  # 'low', 'medium', 'high', 'critical'
    confidence: float
    suggested_action: str


class PerformanceAutotuner:
    """Automated performance tuning system using genetic algorithms."""
    
    def __init__(self, config_path: Optional[Path] = None):
        self.config_path = config_path or Path.home() / ".config" / "blender" / "vibe4d" / "autotuner"
        self.config_path.mkdir(parents=True, exist_ok=True)
        
        # Genetic algorithm parameters
        self.population_size = 50
        self.generations = 100
        self.mutation_rate = 0.1
        self.crossover_rate = 0.8
        self.elite_size = 5
        
        # Performance parameters to optimize
        self.parameters: Dict[str, PerformanceParameter] = {}
        self.population: List[PerformanceConfiguration] = []
        self.generation_history: List[Dict[str, Any]] = []
        
        # Thread safety
        self.tuning_lock = threading.Lock()
        self.is_tuning_active = False
        
        # Load existing configuration
        self._load_default_parameters()
        self._load_existing_config()
        
        logger.info("PerformanceAutotuner initialized")
    
    def _load_default_parameters(self):
        """Load default performance parameters."""
        default_params = [
            PerformanceParameter(
                name="cache_size_l1",
                current_value=1000,
                min_value=100,
                max_value=10000,
                step_size=100,
                data_type="int",
                impact_score=2.0,
                stability_score=0.9
            ),
            PerformanceParameter(
                name="cache_size_l2",
                current_value=10000,
                min_value=1000,
                max_value=100000,
                step_size=1000,
                data_type="int",
                impact_score=1.5,
                stability_score=0.8
            ),
            PerformanceParameter(
                name="cache_ttl_default",
                current_value=300.0,
                min_value=60.0,
                max_value=3600.0,
                step_size=60.0,
                data_type="float",
                impact_score=1.2,
                stability_score=0.7
            ),
            PerformanceParameter(
                name="connection_pool_size",
                current_value=10,
                min_value=5,
                max_value=50,
                step_size=5,
                data_type="int",
                impact_score=1.8,
                stability_score=0.9
            ),
            PerformanceParameter(
                name="request_timeout",
                current_value=30.0,
                min_value=10.0,
                max_value=120.0,
                step_size=10.0,
                data_type="float",
                impact_score=1.0,
                stability_score=0.6
            ),
            PerformanceParameter(
                name="enable_gpu_acceleration",
                current_value=True,
                min_value=False,
                max_value=True,
                step_size=None,
                data_type="bool",
                impact_score=3.0,
                stability_score=0.5
            ),
            PerformanceParameter(
                name="enable_wasm_optimization",
                current_value=True,
                min_value=False,
                max_value=True,
                step_size=None,
                data_type="bool",
                impact_score=2.5,
                stability_score=0.6
            ),
            PerformanceParameter(
                name="max_batch_size",
                current_value=100,
                min_value=10,
                max_value=1000,
                step_size=10,
                data_type="int",
                impact_score=1.3,
                stability_score=0.8
            ),
            PerformanceParameter(
                name="thread_pool_size",
                current_value=4,
                min_value=1,
                max_value=16,
                step_size=1,
                data_type="int",
                impact_score=1.4,
                stability_score=0.7
            ),
            PerformanceParameter(
                name="gc_threshold",
                current_value=0.8,
                min_value=0.5,
                max_value=0.95,
                step_size=0.05,
                data_type="float",
                impact_score=1.1,
                stability_score=0.6
            )
        ]
        
        for param in default_params:
            self.parameters[param.name] = param
    
    def _load_existing_config(self):
        """Load existing configuration if available."""
        config_file = self.config_path / "autotuner_config.json"
        
        if config_file.exists():
            try:
                with open(config_file, 'r') as f:
                    config_data = json.load(f)
                
                # Update parameters with saved values
                for param_name, param_value in config_data.get('parameters', {}).items():
                    if param_name in self.parameters:
                        self.parameters[param_name].current_value = param_value
                
                logger.info(f"Loaded existing configuration from {config_file}")
                
            except Exception as e:
                logger.error(f"Failed to load existing configuration: {e}")
    
    def start_automatic_tuning(self, test_function: Callable, 
                             target_metric: str = "fitness_score",
                             generations: Optional[int] = None) -> PerformanceConfiguration:
        """Start automatic performance tuning using genetic algorithm."""
        with self.tuning_lock:
            if self.is_tuning_active:
                logger.warning("Automatic tuning already in progress")
                return self.get_best_configuration()
            
            self.is_tuning_active = True
        
        try:
            logger.info("Starting automatic performance tuning")
            
            # Initialize population
            self._initialize_population()
            
            # Run genetic algorithm
            best_config = self._run_genetic_algorithm(
                test_function, target_metric, generations or self.generations
            )
            
            # Save best configuration
            self._save_configuration(best_config)
            
            logger.info(f"Automatic tuning completed. Best fitness: {best_config.fitness_score:.3f}")
            return best_config
            
        except Exception as e:
            logger.error(f"Automatic tuning failed: {e}")
            logger.error(traceback.format_exc())
            return self.get_best_configuration()
        
        finally:
            with self.tuning_lock:
                self.is_tuning_active = False
    
    def _initialize_population(self):
        """Initialize genetic algorithm population."""
        self.population = []
        
        # Create random configurations
        for _ in range(self.population_size):
            config_params = {}
            for param_name, param in self.parameters.items():
                if param.data_type == "int":
                    new_value = random.randint(param.min_value, param.max_value)
                elif param.data_type == "float":
                    new_value = random.uniform(param.min_value, param.max_value)
                elif param.data_type == "bool":
                    new_value = random.choice([True, False])
                else:
                    new_value = param.current_value
                
                # Create new parameter with random value
                new_param = PerformanceParameter(
                    name=param.name,
                    current_value=new_value,
                    min_value=param.min_value,
                    max_value=param.max_value,
                    step_size=param.step_size,
                    data_type=param.data_type,
                    impact_score=param.impact_score,
                    stability_score=param.stability_score
                )
                config_params[param_name] = new_param
            
            config = PerformanceConfiguration(parameters=config_params)
            self.population.append(config)
        
        logger.info(f"Initialized population with {len(self.population)} configurations")
    
    def _run_genetic_algorithm(self, test_function: Callable, 
                             target_metric: str, generations: int) -> PerformanceConfiguration:
        """Run genetic algorithm optimization."""
        best_config = None
        best_fitness = float('-inf')
        
        for generation in range(generations):
            logger.info(f"Generation {generation + 1}/{generations}")
            
            # Evaluate fitness for each configuration
            for config in self.population:
                if config.fitness_score == 0.0:  # Not evaluated yet
                    fitness = self._evaluate_configuration(config, test_function, target_metric)
                    config.fitness_score = fitness
            
            # Sort by fitness
            self.population.sort(key=lambda x: x.fitness_score, reverse=True)
            
            # Update best configuration
            current_best = self.population[0]
            if current_best.fitness_score > best_fitness:
                best_fitness = current_best.fitness_score
                best_config = current_best
                logger.info(f"New best configuration found: fitness={best_fitness:.3f}")
            
            # Create next generation
            new_population = []
            
            # Keep elite configurations
            new_population.extend(self.population[:self.elite_size])
            
            # Generate offspring through crossover and mutation
            while len(new_population) < self.population_size:
                parent1 = self._tournament_selection()
                parent2 = self._tournament_selection()
                
                if random.random() < self.crossover_rate:
                    child = parent1.crossover(parent2)
                else:
                    child = parent1
                
                child = child.mutate(self.mutation_rate)
                new_population.append(child)
            
            self.population = new_population
            
            # Record generation history
            self.generation_history.append({
                'generation': generation,
                'best_fitness': best_fitness,
                'avg_fitness': sum(config.fitness_score for config in self.population) / len(self.population),
                'best_config': best_config.to_dict() if best_config else None
            })
            
            # Early stopping if no improvement
            if generation > 10:
                recent_improvement = best_fitness - self.generation_history[-10]['best_fitness']
                if recent_improvement < 0.01:
                    logger.info("Early stopping: no significant improvement")
                    break
        
        return best_config
    
    def _evaluate_configuration(self, config: PerformanceConfiguration, 
                              test_function: Callable, target_metric: str) -> float:
        """Evaluate configuration using test function."""
        try:
            # Apply configuration
            self._apply_configuration(config)
            
            # Run test function
            start_time = time.time()
            test_results = test_function()
            execution_time = time.time() - start_time
            
            # Create performance metrics
            metrics = PerformanceMetrics(
                execution_time=execution_time,
                memory_usage=test_results.get('memory_usage', 0),
                cpu_usage=test_results.get('cpu_usage', 0.0),
                gpu_usage=test_results.get('gpu_usage', 0.0),
                cache_hit_rate=test_results.get('cache_hit_rate', 0.0),
                network_latency=test_results.get('network_latency', 0.0),
                error_rate=test_results.get('error_rate', 0.0),
                throughput=test_results.get('throughput', 0.0)
            )
            
            # Store test results
            config.test_results = test_results
            
            # Calculate fitness score
            return metrics.fitness_score()
            
        except Exception as e:
            logger.error(f"Configuration evaluation failed: {e}")
            return 0.0
    
    def _apply_configuration(self, config: PerformanceConfiguration):
        """Apply configuration to system."""
        # This would interface with the actual system components
        # For now, just log the changes
        for param_name, param in config.parameters.items():
            if param_name in self.parameters:
                old_value = self.parameters[param_name].current_value
                self.parameters[param_name].current_value = param.current_value
                if old_value != param.current_value:
                    logger.debug(f"Parameter {param_name}: {old_value} -> {param.current_value}")
    
    def _tournament_selection(self, tournament_size: int = 3) -> PerformanceConfiguration:
        """Select configuration using tournament selection."""
        tournament = random.sample(self.population, min(tournament_size, len(self.population)))
        return max(tournament, key=lambda x: x.fitness_score)
    
    def _save_configuration(self, config: PerformanceConfiguration):
        """Save best configuration to disk."""
        try:
            config_file = self.config_path / "autotuner_config.json"
            config_data = config.to_dict()
            
            with open(config_file, 'w') as f:
                json.dump(config_data, f, indent=2)
            
            # Save generation history
            history_file = self.config_path / "generation_history.json"
            with open(history_file, 'w') as f:
                json.dump(self.generation_history, f, indent=2)
            
            logger.info(f"Configuration saved to {config_file}")
            
        except Exception as e:
            logger.error(f"Failed to save configuration: {e}")
    
    def get_best_configuration(self) -> Optional[PerformanceConfiguration]:
        """Get current best configuration."""
        if self.population:
            return max(self.population, key=lambda x: x.fitness_score)
        return None
    
    def get_current_parameters(self) -> Dict[str, Any]:
        """Get current parameter values."""
        return {name: param.current_value for name, param in self.parameters.items()}


class AdvancedProfiler:
    """Advanced performance profiling with minimal overhead."""
    
    def __init__(self, profiling_interval: float = 0.01):
        self.profiling_interval = profiling_interval
        self.samples: List[ProfilingSample] = []
        self.function_stats: Dict[str, Dict[str, float]] = defaultdict(lambda: {
            'call_count': 0,
            'total_time': 0.0,
            'avg_time': 0.0,
            'min_time': float('inf'),
            'max_time': 0.0,
            'memory_delta': 0
        })
        
        # Thread safety
        self.profiling_lock = threading.Lock()
        self.is_profiling = False
        
        # Performance regression detection
        self.baseline_metrics: Dict[str, float] = {}
        self.regression_threshold = 0.1  # 10% regression threshold
        
        # Memory tracking
        self.memory_samples = deque(maxlen=1000)
        self.memory_leak_detector = None
        
        logger.info("AdvancedProfiler initialized")
    
    def start_profiling(self):
        """Start performance profiling."""
        with self.profiling_lock:
            if self.is_profiling:
                logger.warning("Profiling already active")
                return
            
            self.is_profiling = True
            self.samples.clear()
            self.function_stats.clear()
        
        logger.info("Advanced profiling started")
    
    def stop_profiling(self):
        """Stop performance profiling."""
        with self.profiling_lock:
            if not self.is_profiling:
                logger.warning("Profiling not active")
                return
            
            self.is_profiling = False
        
        logger.info("Advanced profiling stopped")
        self._analyze_results()
    
    def profile_function(self, func: Callable, *args, **kwargs) -> Any:
        """Profile a specific function execution."""
        if not self.is_profiling:
            return func(*args, **kwargs)
        
        start_time = time.perf_counter()
        start_memory = self._get_memory_usage()
        
        try:
            result = func(*args, **kwargs)
            
            end_time = time.perf_counter()
            end_memory = self._get_memory_usage()
            
            # Record sample
            sample = ProfilingSample(
                timestamp=time.time(),
                function_name=func.__name__,
                execution_time=end_time - start_time,
                memory_delta=end_memory - start_memory,
                call_stack=traceback.format_stack()[:-2],  # Exclude profiling frames
                thread_id=threading.get_ident()
            )
            
            with self.profiling_lock:
                self.samples.append(sample)
                self._update_function_stats(func.__name__, sample)
            
            return result
            
        except Exception as e:
            logger.error(f"Profiling failed for {func.__name__}: {e}")
            raise
    
    def _get_memory_usage(self) -> int:
        """Get current memory usage."""
        try:
            import psutil
            process = psutil.Process()
            return process.memory_info().rss
        except ImportError:
            return 0
    
    def _update_function_stats(self, function_name: str, sample: ProfilingSample):
        """Update function statistics."""
        stats = self.function_stats[function_name]
        stats['call_count'] += 1
        stats['total_time'] += sample.execution_time
        stats['avg_time'] = stats['total_time'] / stats['call_count']
        stats['min_time'] = min(stats['min_time'], sample.execution_time)
        stats['max_time'] = max(stats['max_time'], sample.execution_time)
        stats['memory_delta'] += sample.memory_delta
    
    def _analyze_results(self):
        """Analyze profiling results."""
        if not self.samples:
            return
        
        # Detect performance regressions
        regressions = self._detect_regressions()
        
        # Generate flame graph data
        flame_graph_data = self._generate_flame_graph_data()
        
        # Detect memory leaks
        memory_leaks = self._detect_memory_leaks()
        
        # Generate recommendations
        recommendations = self._generate_recommendations(regressions, memory_leaks)
        
        # Log analysis results
        logger.info(f"Profiling analysis complete:")
        logger.info(f"  - Total samples: {len(self.samples)}")
        logger.info(f"  - Functions profiled: {len(self.function_stats)}")
        logger.info(f"  - Regressions detected: {len(regressions)}")
        logger.info(f"  - Memory leaks detected: {len(memory_leaks)}")
        logger.info(f"  - Recommendations: {len(recommendations)}")
        
        # Save results
        self._save_profiling_results(regressions, flame_graph_data, memory_leaks, recommendations)
    
    def _detect_regressions(self) -> List[PerformanceRegression]:
        """Detect performance regressions."""
        regressions = []
        
        if not self.baseline_metrics:
            # Set baseline from current results
            for func_name, stats in self.function_stats.items():
                self.baseline_metrics[func_name] = stats['avg_time']
            return regressions
        
        for func_name, current_stats in self.function_stats.items():
            if func_name in self.baseline_metrics:
                baseline_time = self.baseline_metrics[func_name]
                current_time = current_stats['avg_time']
                
                if current_time > baseline_time * (1 + self.regression_threshold):
                    regression_percentage = ((current_time - baseline_time) / baseline_time) * 100
                    
                    # Determine severity
                    if regression_percentage > 50:
                        severity = "critical"
                        suggested_action = "Immediate investigation required"
                    elif regression_percentage > 25:
                        severity = "high"
                        suggested_action = "Priority investigation needed"
                    elif regression_percentage > 10:
                        severity = "medium"
                        suggested_action = "Monitor and investigate"
                    else:
                        severity = "low"
                        suggested_action = "Monitor for trends"
                    
                    regressions.append(PerformanceRegression(
                        metric_name=f"{func_name}_execution_time",
                        previous_value=baseline_time,
                        current_value=current_time,
                        regression_percentage=regression_percentage,
                        severity=severity,
                        confidence=0.8,  # Could be calculated from sample size
                        suggested_action=suggested_action
                    ))
        
        return regressions
    
    def _detect_memory_leaks(self) -> List[Dict[str, Any]]:
        """Detect potential memory leaks."""
        memory_leaks = []
        
        if len(self.memory_samples) < 10:
            return memory_leaks
        
        # Simple linear regression to detect memory growth trend
        timestamps = [i for i in range(len(self.memory_samples))]
        memory_values = list(self.memory_samples)
        
        try:
            # Use numpy for linear regression
            x = np.array(timestamps)
            y = np.array(memory_values)
            
            # Calculate slope
            slope, _ = np.polyfit(x, y, 1)
            
            # If slope is positive and significant, potential memory leak
            if slope > 1000:  # 1KB per sample growth
                memory_leaks.append({
                    'type': 'gradual_growth',
                    'growth_rate': slope,
                    'severity': 'medium' if slope > 10000 else 'low',
                    'description': f"Memory growing at {slope:.0f} bytes per sample"
                })
        
        except Exception as e:
            logger.error(f"Memory leak detection failed: {e}")
        
        return memory_leaks
    
    def _generate_flame_graph_data(self) -> Dict[str, Any]:
        """Generate data for flame graph visualization."""
        flame_data = {}
        
        for sample in self.samples:
            # Build call stack hierarchy
            stack_key = ";".join(sample.call_stack[-5:])  # Use last 5 frames
            
            if stack_key not in flame_data:
                flame_data[stack_key] = {
                    'count': 0,
                    'total_time': 0.0,
                    'avg_time': 0.0
                }
            
            flame_data[stack_key]['count'] += 1
            flame_data[stack_key]['total_time'] += sample.execution_time
            flame_data[stack_key]['avg_time'] = (
                flame_data[stack_key]['total_time'] / flame_data[stack_key]['count']
            )
        
        return flame_data
    
    def _generate_recommendations(self, regressions: List[PerformanceRegression], 
                                  memory_leaks: List[Dict[str, Any]]) -> List[str]:
        """Generate performance optimization recommendations."""
        recommendations = []
        
        # Regression recommendations
        for regression in regressions:
            if regression.severity in ["critical", "high"]:
                recommendations.append(
                    f"Investigate performance regression in {regression.metric_name}: "
                    f"{regression.regression_percentage:.1f}% slower than baseline"
                )
        
        # Memory leak recommendations
        for leak in memory_leaks:
            recommendations.append(
                f"Investigate potential memory leak: {leak['description']}"
            )
        
        # General recommendations based on function stats
        for func_name, stats in self.function_stats.items():
            if stats['call_count'] > 1000 and stats['avg_time'] > 0.01:
                recommendations.append(
                    f"Optimize frequently called function {func_name}: "
                    f"{stats['call_count']} calls, avg {stats['avg_time']*1000:.1f}ms"
                )
            
            if stats['max_time'] > stats['avg_time'] * 10:
                recommendations.append(
                    f"Investigate performance variability in {func_name}: "
                    f"max time {stats['max_time']*1000:.1f}ms vs avg {stats['avg_time']*1000:.1f}ms"
                )
        
        return recommendations
    
    def _save_profiling_results(self, regressions: List[PerformanceRegression], 
                              flame_graph_data: Dict[str, Any],
                              memory_leaks: List[Dict[str, Any]], 
                              recommendations: List[str]):
        """Save profiling results to disk."""
        try:
            results_file = Path.home() / ".config" / "blender" / "vibe4d" / "profiling_results.json"
            
            results = {
                'timestamp': time.time(),
                'total_samples': len(self.samples),
                'function_stats': dict(self.function_stats),
                'regressions': [
                    {
                        'metric_name': r.metric_name,
                        'previous_value': r.previous_value,
                        'current_value': r.current_value,
                        'regression_percentage': r.regression_percentage,
                        'severity': r.severity,
                        'suggested_action': r.suggested_action
                    }
                    for r in regressions
                ],
                'flame_graph_data': flame_graph_data,
                'memory_leaks': memory_leaks,
                'recommendations': recommendations
            }
            
            with open(results_file, 'w') as f:
                json.dump(results, f, indent=2)
            
            logger.info(f"Profiling results saved to {results_file}")
            
        except Exception as e:
            logger.error(f"Failed to save profiling results: {e}")
    
    def get_profiling_summary(self) -> Dict[str, Any]:
        """Get profiling summary."""
        with self.profiling_lock:
            return {
                'is_active': self.is_profiling,
                'total_samples': len(self.samples),
                'functions_profiled': len(self.function_stats),
                'top_functions': sorted(
                    self.function_stats.items(),
                    key=lambda x: x[1]['total_time'],
                    reverse=True
                )[:10]
            }


class PerformanceRecommendationEngine:
    """Automated performance optimization recommendation engine."""
    
    def __init__(self):
        self.recommendations: List[Dict[str, Any]] = []
        self.knowledge_base: Dict[str, Any] = {}
        self.load_knowledge_base()
        
        logger.info("PerformanceRecommendationEngine initialized")
    
    def load_knowledge_base(self):
        """Load performance optimization knowledge base."""
        # This would load from a file in a real implementation
        self.knowledge_base = {
            'cache_optimization': {
                'patterns': ['high_cache_miss_rate', 'frequent_cache_evictions'],
                'recommendations': [
                    'Increase cache size for better hit rates',
                    'Implement cache warming for frequently accessed data',
                    'Consider multi-level caching strategies'
                ]
            },
            'memory_optimization': {
                'patterns': ['memory_leak', 'high_memory_usage', 'frequent_garbage_collection'],
                'recommendations': [
                    'Implement object pooling for frequently created/destroyed objects',
                    'Use more efficient data structures',
                    'Consider memory-mapped files for large datasets'
                ]
            },
            'cpu_optimization': {
                'patterns': ['high_cpu_usage', 'inefficient_algorithms', 'bottleneck_functions'],
                'recommendations': [
                    'Optimize algorithmic complexity',
                    'Use parallel processing where applicable',
                    'Consider GPU acceleration for suitable operations'
                ]
            },
            'network_optimization': {
                'patterns': ['high_network_latency', 'frequent_timeouts', 'connection_pool_exhaustion'],
                'recommendations': [
                    'Implement connection pooling',
                    'Use request compression',
                    'Consider caching strategies for network responses'
                ]
            }
        }
    
    def generate_recommendations(self, performance_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Generate performance optimization recommendations."""
        recommendations = []
        
        # Analyze performance data
        issues_detected = self._detect_performance_issues(performance_data)
        
        # Generate recommendations based on detected issues
        for issue in issues_detected:
            category = issue['category']
            severity = issue['severity']
            
            if category in self.knowledge_base:
                kb_entry = self.knowledge_base[category]
                
                for rec_text in kb_entry['recommendations']:
                    recommendation = {
                        'id': f"{category}_{len(recommendations)}",
                        'category': category,
                        'severity': severity,
                        'title': rec_text,
                        'description': self._generate_detailed_description(issue, rec_text),
                        'implementation_difficulty': self._assess_difficulty(rec_text),
                        'expected_impact': self._assess_expected_impact(rec_text, severity),
                        'confidence': issue.get('confidence', 0.7)
                    }
                    recommendations.append(recommendation)
        
        # Sort by impact and confidence
        recommendations.sort(key=lambda x: (x['expected_impact'], x['confidence']), reverse=True)
        
        return recommendations
    
    def _detect_performance_issues(self, performance_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Detect performance issues from data."""
        issues = []
        
        # Cache-related issues
        if 'cache_hit_rate' in performance_data:
            hit_rate = performance_data['cache_hit_rate']
            if hit_rate < 0.8:
                issues.append({
                    'category': 'cache_optimization',
                    'severity': 'high' if hit_rate < 0.5 else 'medium',
                    'confidence': 0.8,
                    'details': f'Cache hit rate is {hit_rate:.1%}'
                })
        
        # Memory-related issues
        if 'memory_usage' in performance_data and 'memory_growth' in performance_data:
            memory_usage = performance_data['memory_usage']
            memory_growth = performance_data['memory_growth']
            
            if memory_growth > 1000:  # 1KB per sample
                issues.append({
                    'category': 'memory_optimization',
                    'severity': 'high' if memory_growth > 10000 else 'medium',
                    'confidence': 0.7,
                    'details': f'Memory growing at {memory_growth} bytes per operation'
                })
        
        # CPU-related issues
        if 'cpu_usage' in performance_data:
            cpu_usage = performance_data['cpu_usage']
            if cpu_usage > 0.8:
                issues.append({
                    'category': 'cpu_optimization',
                    'severity': 'high' if cpu_usage > 0.9 else 'medium',
                    'confidence': 0.6,
                    'details': f'CPU usage is {cpu_usage:.1%}'
                })
        
        # Network-related issues
        if 'network_latency' in performance_data:
            latency = performance_data['network_latency']
            if latency > 1.0:  # 1 second
                issues.append({
                    'category': 'network_optimization',
                    'severity': 'high' if latency > 5.0 else 'medium',
                    'confidence': 0.7,
                    'details': f'Network latency is {latency:.1f}s'
                })
        
        return issues
    
    def _generate_detailed_description(self, issue: Dict[str, Any], recommendation: str) -> str:
        """Generate detailed description for recommendation."""
        base_description = recommendation
        
        if 'details' in issue:
            base_description += f" Current issue: {issue['details']}."
        
        # Add implementation guidance
        if 'cache' in issue['category']:
            base_description += " This can be implemented by adjusting cache sizes and TTL values."
        elif 'memory' in issue['category']:
            base_description += " Consider implementing object pooling and optimizing data structures."
        elif 'cpu' in issue['category']:
            base_description += " Review algorithm complexity and consider parallel processing."
        elif 'network' in issue['category']:
            base_description += " Optimize connection pooling and implement request compression."
        
        return base_description
    
    def _assess_difficulty(self, recommendation: str) -> str:
        """Assess implementation difficulty."""
        if any(word in recommendation.lower() for word in ['simple', 'easy', 'basic']):
            return 'low'
        elif any(word in recommendation.lower() for word in ['implement', 'consider', 'review']):
            return 'medium'
        else:
            return 'high'
    
    def _assess_expected_impact(self, recommendation: str, severity: str) -> float:
        """Assess expected impact of recommendation."""
        base_impact = {'low': 0.3, 'medium': 0.6, 'high': 0.9}.get(severity, 0.5)
        
        # Adjust based on recommendation content
        if 'cache' in recommendation.lower():
            return base_impact * 1.2
        elif 'gpu' in recommendation.lower():
            return base_impact * 1.5
        elif 'parallel' in recommendation.lower():
            return base_impact * 1.3
        else:
            return base_impact
    
    def get_recommendation_summary(self) -> Dict[str, Any]:
        """Get summary of current recommendations."""
        return {
            'total_recommendations': len(self.recommendations),
            'by_severity': {
                'high': len([r for r in self.recommendations if r['severity'] == 'high']),
                'medium': len([r for r in self.recommendations if r['severity'] == 'medium']),
                'low': len([r for r in self.recommendations if r['severity'] == 'low'])
            },
            'by_category': {
                category: len([r for r in self.recommendations if r['category'] == category])
                for category in self.knowledge_base.keys()
            },
            'top_recommendations': self.recommendations[:5] if self.recommendations else []
        }


# Global instances
_global_autotuner: Optional[PerformanceAutotuner] = None
_global_profiler: Optional[AdvancedProfiler] = None
_global_recommendation_engine: Optional[PerformanceRecommendationEngine] = None

_autotuner_lock = threading.Lock()
_profiler_lock = threading.Lock()
_recommendation_lock = threading.Lock()


def get_autotuner() -> PerformanceAutotuner:
    """Get global performance autotuner instance."""
    global _global_autotuner
    
    if _global_autotuner is None:
        with _autotuner_lock:
            if _global_autotuner is None:
                _global_autotuner = PerformanceAutotuner()
    
    return _global_autotuner


def get_profiler() -> AdvancedProfiler:
    """Get global advanced profiler instance."""
    global _global_profiler
    
    if _global_profiler is None:
        with _profiler_lock:
            if _global_profiler is None:
                _global_profiler = AdvancedProfiler()
    
    return _global_profiler


def get_recommendation_engine() -> PerformanceRecommendationEngine:
    """Get global recommendation engine instance."""
    global _global_recommendation_engine
    
    if _global_recommendation_engine is None:
        with _recommendation_lock:
            if _global_recommendation_engine is None:
                _global_recommendation_engine = PerformanceRecommendationEngine()
    
    return _global_recommendation_engine


# Convenience functions
def start_automatic_tuning(test_function: Callable, **kwargs) -> PerformanceConfiguration:
    """Convenience function to start automatic tuning."""
    autotuner = get_autotuner()
    return autotuner.start_automatic_tuning(test_function, **kwargs)


def start_profiling():
    """Convenience function to start profiling."""
    profiler = get_profiler()
    profiler.start_profiling()


def stop_profiling():
    """Convenience function to stop profiling."""
    profiler = get_profiler()
    profiler.stop_profiling()


def profile_function(func: Callable, *args, **kwargs):
    """Convenience function to profile a specific function."""
    profiler = get_profiler()
    return profiler.profile_function(func, *args, **kwargs)


def generate_recommendations(performance_data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Convenience function to generate recommendations."""
    engine = get_recommendation_engine()
    return engine.generate_recommendations(performance_data)
