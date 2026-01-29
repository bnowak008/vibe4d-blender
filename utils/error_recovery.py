"""
Comprehensive error handling and recovery system with context preservation.

Provides structured error management, automatic recovery mechanisms,
and health monitoring for robust system operation.
"""

import traceback
import json
import time
import threading
import logging
from typing import Any, Dict, Optional, Callable, List, Union, Type
from dataclasses import dataclass, asdict
from enum import Enum
from collections import defaultdict, deque
import weakref

from .logger import get_logger

logger = get_logger(__name__)


class ErrorSeverity(Enum):
    """Error severity levels."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ErrorCategory(Enum):
    """Error categories for classification."""
    NETWORK = "network"
    API = "api"
    UI = "ui"
    STORAGE = "storage"
    TOOL_EXECUTION = "tool_execution"
    SYSTEM = "system"
    UNKNOWN = "unknown"


@dataclass
class ErrorContext:
    """Structured error context information."""
    error_id: str
    timestamp: float
    severity: ErrorSeverity
    category: ErrorCategory
    component: str
    operation: str
    error_type: str
    error_message: str
    stack_trace: str
    system_state: Dict[str, Any]
    user_context: Dict[str, Any]
    recovery_attempts: int = 0
    correlation_id: Optional[str] = None
    parent_error_id: Optional[str] = None


@dataclass
class RecoveryAction:
    """Recovery action configuration."""
    action_type: str
    parameters: Dict[str, Any]
    success_criteria: Dict[str, Any]
    max_attempts: int = 3
    timeout: float = 30.0
    fallback_action: Optional[str] = None


@dataclass
class HealthStatus:
    """System health status information."""
    component: str
    status: str  # 'healthy', 'degraded', 'unhealthy', 'failed'
    last_check: float
    error_rate: float
    recovery_rate: float
    performance_score: float
    details: Dict[str, Any]


class ErrorRecoveryManager:
    """Manages error handling and recovery for the entire system."""
    
    def __init__(self):
        self._error_history: deque = deque(maxlen=1000)
        self._active_errors: Dict[str, ErrorContext] = {}
        self._recovery_strategies: Dict[str, List[RecoveryAction]] = {}
        self._health_status: Dict[str, HealthStatus] = {}
        self._error_callbacks: Dict[str, List[Callable]] = defaultdict(list)
        self._recovery_callbacks: Dict[str, List[Callable]] = defaultdict(list)
        self._health_callbacks: Dict[str, List[Callable]] = defaultdict(list)
        
        # Error statistics
        self._error_stats = defaultdict(lambda: defaultdict(int))
        self._recovery_stats = defaultdict(lambda: defaultdict(int))
        
        # Thread safety
        self._lock = threading.RLock()
        
        # Recovery execution
        self._recovery_executor = None
        self._recovery_in_progress: Dict[str, asyncio.Task] = {}
        
        # Health monitoring
        self._health_check_interval = 60.0  # 1 minute
        self._last_health_check = 0.0
        self._health_check_task = None
        
        # Initialize default recovery strategies
        self._init_default_strategies()
        
        logger.info("ErrorRecoveryManager initialized")
    
    def _init_default_strategies(self):
        """Initialize default recovery strategies for common error types."""
        
        # Network errors
        self._recovery_strategies['network_timeout'] = [
            RecoveryAction(
                action_type="retry_with_backoff",
                parameters={"base_delay": 1.0, "max_delay": 30.0, "max_attempts": 3},
                success_criteria={"response_code": [200, 201, 202]},
                fallback_action="circuit_breaker"
            ),
            RecoveryAction(
                action_type="circuit_breaker",
                parameters={"timeout": 60.0, "failure_threshold": 5},
                success_criteria={"healthy": True},
                fallback_action="fallback_endpoint"
            )
        ]
        
        # API errors
        self._recovery_strategies['api_rate_limit'] = [
            RecoveryAction(
                action_type="rate_limit_wait",
                parameters={"wait_time": 60.0},
                success_criteria={"response_code": [200, 201, 202]},
                fallback_action="alternative_model"
            )
        ]
        
        # UI errors
        self._recovery_strategies['ui_render_error'] = [
            RecoveryAction(
                action_type="ui_reset",
                parameters={"component_id": None, "reset_level": "soft"},
                success_criteria={"render_success": True},
                fallback_action="ui_recreate"
            ),
            RecoveryAction(
                action_type="ui_recreate",
                parameters={"component_id": None, "preserve_state": True},
                success_criteria={"render_success": True},
                fallback_action=None
            )
        ]
        
        # Storage errors
        self._recovery_strategies['storage_corruption'] = [
            RecoveryAction(
                action_type="storage_repair",
                parameters={"backup_path": None, "repair_level": "auto"},
                success_criteria={"integrity_check": True},
                fallback_action="storage_reset"
            ),
            RecoveryAction(
                action_type="storage_reset",
                parameters={"preserve_config": True},
                success_criteria={"access_success": True},
                fallback_action=None
            )
        ]
        
        # Tool execution errors
        self._recovery_strategies['tool_execution_error'] = [
            RecoveryAction(
                action_type="tool_retry",
                parameters={"max_attempts": 2, "context_reset": True},
                success_criteria={"execution_success": True},
                fallback_action="alternative_tool"
            ),
            RecoveryAction(
                action_type="alternative_tool",
                parameters={"tool_category": None},
                success_criteria={"execution_success": True},
                fallback_action=None
            )
        ]
    
    def handle_error(self, error: Exception, context: Optional[Dict[str, Any]] = None,
                    severity: ErrorSeverity = ErrorSeverity.MEDIUM,
                    category: ErrorCategory = ErrorCategory.UNKNOWN) -> str:
        """
        Handle error with comprehensive context and recovery.
        
        Args:
            error: The exception that occurred
            context: Additional context information
            severity: Error severity level
            category: Error category
            
        Returns:
            Error ID for tracking
        """
        
        error_id = f"err_{int(time.time() * 1000)}_{threading.current_thread().ident}"
        
        # Create error context
        error_context = ErrorContext(
            error_id=error_id,
            timestamp=time.time(),
            severity=severity,
            category=category,
            component=context.get('component', 'unknown') if context else 'unknown',
            operation=context.get('operation', 'unknown') if context else 'unknown',
            error_type=type(error).__name__,
            error_message=str(error),
            stack_trace=traceback.format_exc(),
            system_state=self._capture_system_state(),
            user_context=context.get('user_context', {}) if context else {}
        )
        
        with self._lock:
            # Store error
            self._error_history.append(error_context)
            self._active_errors[error_id] = error_context
            
            # Update statistics
            self._error_stats[category.value]['total'] += 1
            self._error_stats[category.value][severity.value] += 1
            
            # Notify error callbacks
            self._notify_callbacks('error', error_context)
        
        logger.error(f"Error {error_id}: {error} (severity: {severity.value}, category: {category.value})")
        
        # Attempt recovery
        self._attempt_recovery(error_context)
        
        return error_id
    
    def _capture_system_state(self) -> Dict[str, Any]:
        """Capture current system state for error context."""
        state = {
            'timestamp': time.time(),
            'thread_id': threading.current_thread().ident,
            'thread_name': threading.current_thread().name,
            'active_threads': threading.active_count(),
            'memory_usage': self._get_memory_usage(),
            'blender_version': None,
            'addon_version': None
        }
        
        try:
            import bpy
            state['blender_version'] = bpy.app.version_string
            state['scene_objects'] = len(bpy.context.scene.objects) if hasattr(bpy.context, 'scene') else 0
        except:
            pass
        
        try:
            from .. import bl_info
            state['addon_version'] = bl_info.get('version', None)
        except:
            pass
        
        return state
    
    def _get_memory_usage(self) -> Dict[str, Any]:
        """Get memory usage information."""
        try:
            import psutil
            process = psutil.Process()
            return {
                'rss': process.memory_info().rss,
                'vms': process.memory_info().vms,
                'percent': process.memory_percent()
            }
        except:
            return {'rss': 0, 'vms': 0, 'percent': 0.0}
    
    def _attempt_recovery(self, error_context: ErrorContext):
        """Attempt automatic recovery for error."""
        
        # Find appropriate recovery strategy
        strategy_key = self._get_recovery_strategy_key(error_context)
        strategies = self._recovery_strategies.get(strategy_key, [])
        
        if not strategies:
            logger.warning(f"No recovery strategy found for {strategy_key}")
            return
        
        # Execute recovery strategies
        for strategy in strategies:
            if error_context.recovery_attempts >= strategy.max_attempts:
                continue
            
            logger.info(f"Attempting recovery: {strategy.action_type} for error {error_context.error_id}")
            
            # Execute recovery action
            success = self._execute_recovery_action(strategy, error_context)
            
            if success:
                logger.info(f"Recovery successful: {strategy.action_type}")
                
                # Update error context
                error_context.recovery_attempts += 1
                
                # Update statistics
                with self._lock:
                    self._recovery_stats[strategy.action_type]['success'] += 1
                
                # Notify recovery callbacks
                self._notify_callbacks('recovery', {
                    'error_context': error_context,
                    'strategy': strategy,
                    'success': True
                })
                
                return
            else:
                logger.warning(f"Recovery failed: {strategy.action_type}")
                error_context.recovery_attempts += 1
                
                with self._lock:
                    self._recovery_stats[strategy.action_type]['failure'] += 1
        
        # All recovery strategies failed
        logger.error(f"All recovery attempts failed for error {error_context.error_id}")
        
        # Notify failure
        self._notify_callbacks('recovery', {
            'error_context': error_context,
            'strategies': strategies,
            'success': False
        })
    
    def _get_recovery_strategy_key(self, error_context: ErrorContext) -> str:
        """Determine recovery strategy key based on error context."""
        
        # Check for specific error patterns
        error_msg = error_context.error_message.lower()
        error_type = error_context.error_type.lower()
        
        # Network errors
        if error_context.category == ErrorCategory.NETWORK:
            if 'timeout' in error_msg or 'timed out' in error_msg:
                return 'network_timeout'
            elif 'connection' in error_msg:
                return 'network_connection'
        
        # API errors
        elif error_context.category == ErrorCategory.API:
            if 'rate limit' in error_msg or 'too many requests' in error_msg:
                return 'api_rate_limit'
            elif 'authentication' in error_msg or 'unauthorized' in error_msg:
                return 'api_auth'
            elif 'quota' in error_msg:
                return 'api_quota'
        
        # UI errors
        elif error_context.category == ErrorCategory.UI:
            if 'render' in error_msg or 'draw' in error_msg:
                return 'ui_render_error'
            elif 'context' in error_msg:
                return 'ui_context_error'
        
        # Storage errors
        elif error_context.category == ErrorCategory.STORAGE:
            if 'corrupt' in error_msg or 'integrity' in error_msg:
                return 'storage_corruption'
            elif 'permission' in error_msg:
                return 'storage_permission'
        
        # Tool execution errors
        elif error_context.category == ErrorCategory.TOOL_EXECUTION:
            if 'execution' in error_msg or 'runtime' in error_msg:
                return 'tool_execution_error'
            elif 'syntax' in error_msg or 'parse' in error_msg:
                return 'tool_syntax_error'
        
        # System errors
        elif error_context.category == ErrorCategory.SYSTEM:
            if 'memory' in error_msg:
                return 'system_memory'
            elif 'thread' in error_msg:
                return 'system_thread'
        
        # Default to error type
        return error_type
    
    def _execute_recovery_action(self, action: RecoveryAction, 
                               error_context: ErrorContext) -> bool:
        """Execute specific recovery action."""
        
        try:
            if action.action_type == "retry_with_backoff":
                return self._retry_with_backoff(action, error_context)
            
            elif action.action_type == "circuit_breaker":
                return self._circuit_breaker(action, error_context)
            
            elif action.action_type == "rate_limit_wait":
                return self._rate_limit_wait(action, error_context)
            
            elif action.action_type == "ui_reset":
                return self._ui_reset(action, error_context)
            
            elif action.action_type == "ui_recreate":
                return self._ui_recreate(action, error_context)
            
            elif action.action_type == "storage_repair":
                return self._storage_repair(action, error_context)
            
            elif action.action_type == "storage_reset":
                return self._storage_reset(action, error_context)
            
            elif action.action_type == "tool_retry":
                return self._tool_retry(action, error_context)
            
            elif action.action_type == "alternative_tool":
                return self._alternative_tool(action, error_context)
            
            else:
                logger.warning(f"Unknown recovery action: {action.action_type}")
                return False
        
        except Exception as e:
            logger.error(f"Recovery action failed: {action.action_type} - {e}")
            return False
    
    def _retry_with_backoff(self, action: RecoveryAction, 
                           error_context: ErrorContext) -> bool:
        """Retry with exponential backoff."""
        params = action.parameters
        base_delay = params.get('base_delay', 1.0)
        max_delay = params.get('max_delay', 30.0)
        max_attempts = params.get('max_attempts', 3)
        
        attempt = error_context.recovery_attempts
        delay = min(base_delay * (2 ** attempt), max_delay)
        
        logger.info(f"Retrying with backoff: {delay:.1f}s (attempt {attempt + 1})")
        time.sleep(delay)
        
        # Retry success is determined by the operation that follows
        return True  # Action executed successfully
    
    def _circuit_breaker(self, action: RecoveryAction, 
                        error_context: ErrorContext) -> bool:
        """Circuit breaker recovery action."""
        params = action.parameters
        timeout = params.get('timeout', 60.0)
        failure_threshold = params.get('failure_threshold', 5)
        
        # Check if circuit should be opened
        component_errors = self._get_component_errors(error_context.component, 
                                                     time.time() - timeout)
        
        if len(component_errors) >= failure_threshold:
            logger.warning(f"Circuit breaker opened for {error_context.component}")
            return False  # Circuit is open
        
        return True  # Circuit is closed
    
    def _rate_limit_wait(self, action: RecoveryAction, 
                        error_context: ErrorContext) -> bool:
        """Wait for rate limit to reset."""
        wait_time = action.parameters.get('wait_time', 60.0)
        logger.info(f"Waiting for rate limit reset: {wait_time:.1f}s")
        time.sleep(wait_time)
        return True
    
    def _ui_reset(self, action: RecoveryAction, 
                 error_context: ErrorContext) -> bool:
        """Reset UI component."""
        try:
            # Import here to avoid circular dependencies
            from ..ui.advanced.thread_safe_ui import ui_updater
            
            component_id = action.parameters.get('component_id')
            reset_level = action.parameters.get('reset_level', 'soft')
            
            if component_id:
                # Reset specific component
                ui_updater.queue_component_update(
                    component_id, 'reset', {'level': reset_level}
                )
            else:
                # Reset all UI components
                ui_updater.clear_queue()
            
            return True
        except Exception as e:
            logger.error(f"UI reset failed: {e}")
            return False
    
    def _ui_recreate(self, action: RecoveryAction, 
                    error_context: ErrorContext) -> bool:
        """Recreate UI component."""
        try:
            from ..ui.advanced.thread_safe_ui import ui_updater
            
            component_id = action.parameters.get('component_id')
            preserve_state = action.parameters.get('preserve_state', True)
            
            if component_id:
                # Recreate specific component
                ui_updater.queue_component_update(
                    component_id, 'recreate', {'preserve_state': preserve_state}
                )
            
            return True
        except Exception as e:
            logger.error(f"UI recreate failed: {e}")
            return False
    
    def _storage_repair(self, action: RecoveryAction, 
                       error_context: ErrorContext) -> bool:
        """Attempt to repair storage."""
        try:
            from ..utils.storage import repair_storage
            
            backup_path = action.parameters.get('backup_path')
            repair_level = action.parameters.get('repair_level', 'auto')
            
            return repair_storage(backup_path, repair_level)
        except Exception as e:
            logger.error(f"Storage repair failed: {e}")
            return False
    
    def _storage_reset(self, action: RecoveryAction, 
                      error_context: ErrorContext) -> bool:
        """Reset storage to clean state."""
        try:
            from ..utils.storage import reset_storage
            
            preserve_config = action.parameters.get('preserve_config', True)
            
            return reset_storage(preserve_config)
        except Exception as e:
            logger.error(f"Storage reset failed: {e}")
            return False
    
    def _tool_retry(self, action: RecoveryAction, 
                   error_context: ErrorContext) -> bool:
        """Retry tool execution."""
        params = action.parameters
        max_attempts = params.get('max_attempts', 2)
        context_reset = params.get('context_reset', True)
        
        attempt = error_context.recovery_attempts
        
        if attempt >= max_attempts:
            return False
        
        logger.info(f"Retrying tool execution (attempt {attempt + 1})")
        
        # Context reset is handled by the tool execution system
        return True
    
    def _alternative_tool(self, action: RecoveryAction, 
                         error_context: ErrorContext) -> bool:
        """Use alternative tool."""
        tool_category = action.parameters.get('tool_category')
        
        logger.info(f"Using alternative tool for category: {tool_category}")
        
        # Alternative tool selection is handled by the tool system
        return True
    
    def _get_component_errors(self, component: str, 
                             time_window: float) -> List[ErrorContext]:
        """Get errors for component within time window."""
        cutoff_time = time.time() - time_window
        
        with self._lock:
            return [
                error for error in self._error_history
                if error.component == component and error.timestamp > cutoff_time
            ]
    
    def add_error_callback(self, callback: Callable, error_type: Optional[str] = None):
        """Add callback for error events."""
        key = error_type or 'all'
        self._error_callbacks[key].append(callback)
    
    def add_recovery_callback(self, callback: Callable, recovery_type: Optional[str] = None):
        """Add callback for recovery events."""
        key = recovery_type or 'all'
        self._recovery_callbacks[key].append(callback)
    
    def add_health_callback(self, callback: Callable, component: Optional[str] = None):
        """Add callback for health status changes."""
        key = component or 'all'
        self._health_callbacks[key].append(callback)
    
    def _notify_callbacks(self, callback_type: str, data: Any):
        """Notify registered callbacks."""
        if callback_type == 'error':
            callbacks = self._error_callbacks['all'] + self._error_callbacks.get(data.category.value, [])
        elif callback_type == 'recovery':
            callbacks = self._recovery_callbacks['all']
        elif callback_type == 'health':
            callbacks = self._health_callbacks['all'] + self._health_callbacks.get(data.component, [])
        else:
            return
        
        for callback in callbacks:
            try:
                callback(data)
            except Exception as e:
                logger.error(f"Callback notification failed: {e}")
    
    def get_error_stats(self, category: Optional[ErrorCategory] = None) -> Dict[str, Any]:
        """Get error statistics."""
        with self._lock:
            if category:
                return dict(self._error_stats[category.value])
            else:
                return {cat: dict(stats) for cat, stats in self._error_stats.items()}
    
    def get_recovery_stats(self) -> Dict[str, Any]:
        """Get recovery statistics."""
        with self._lock:
            return dict(self._recovery_stats)
    
    def get_health_status(self, component: Optional[str] = None) -> Union[HealthStatus, Dict[str, HealthStatus]]:
        """Get health status for component(s)."""
        with self._lock:
            if component:
                return self._health_status.get(component)
            else:
                return dict(self._health_status)
    
    def update_health_status(self, component: str, status: str, details: Optional[Dict[str, Any]] = None):
        """Update health status for component."""
        with self._lock:
            health_status = HealthStatus(
                component=component,
                status=status,
                last_check=time.time(),
                error_rate=self._calculate_error_rate(component),
                recovery_rate=self._calculate_recovery_rate(component),
                performance_score=self._calculate_performance_score(component),
                details=details or {}
            )
            
            self._health_status[component] = health_status
            
            # Notify health callbacks
            self._notify_callbacks('health', health_status)
    
    def _calculate_error_rate(self, component: str) -> float:
        """Calculate error rate for component."""
        recent_errors = self._get_component_errors(component, 3600)  # 1 hour window
        total_operations = max(1, len(recent_errors))  # Simplified calculation
        
        return len(recent_errors) / total_operations if total_operations > 0 else 0.0
    
    def _calculate_recovery_rate(self, component: str) -> float:
        """Calculate recovery rate for component."""
        recent_errors = self._get_component_errors(component, 3600)
        recovered_errors = [e for e in recent_errors if e.recovery_attempts > 0]
        
        return len(recovered_errors) / len(recent_errors) if recent_errors else 0.0
    
    def _calculate_performance_score(self, component: str) -> float:
        """Calculate performance score for component."""
        # Simplified calculation based on error and recovery rates
        error_rate = self._calculate_error_rate(component)
        recovery_rate = self._calculate_recovery_rate(component)
        
        # Score from 0-100 (higher is better)
        score = 100.0 - (error_rate * 100) + (recovery_rate * 50)
        return max(0.0, min(100.0, score))
    
    def start_health_monitoring(self):
        """Start health monitoring."""
        if self._health_check_task is None:
            self._health_check_task = threading.Thread(
                target=self._health_monitoring_loop,
                daemon=True,
                name="error_recovery_health_monitor"
            )
            self._health_check_task.start()
            logger.info("Health monitoring started")
    
    def _health_monitoring_loop(self):
        """Health monitoring loop."""
        while True:
            try:
                time.sleep(self._health_check_interval)
                self._perform_health_checks()
            except Exception as e:
                logger.error(f"Health monitoring error: {e}")
    
    def _perform_health_checks(self):
        """Perform health checks for all components."""
        components = ['api', 'ui', 'storage', 'tools', 'system']
        
        for component in components:
            try:
                status = self._check_component_health(component)
                self.update_health_status(component, status['status'], status.get('details', {}))
            except Exception as e:
                logger.error(f"Health check failed for {component}: {e}")
                self.update_health_status(component, 'failed', {'error': str(e)})
    
    def _check_component_health(self, component: str) -> Dict[str, Any]:
        """Check health of specific component."""
        # This is a simplified implementation
        # In practice, each component would have specific health checks
        
        error_rate = self._calculate_error_rate(component)
        
        if error_rate < 0.01:  # < 1% error rate
            status = 'healthy'
        elif error_rate < 0.05:  # < 5% error rate
            status = 'degraded'
        elif error_rate < 0.1:  # < 10% error rate
            status = 'unhealthy'
        else:
            status = 'failed'
        
        return {
            'status': status,
            'details': {
                'error_rate': error_rate,
                'recent_errors': len(self._get_component_errors(component, 3600))
            }
        }
    
    def cleanup(self):
        """Cleanup resources."""
        # Cancel all recovery tasks
        for task in self._recovery_in_progress.values():
            if not task.done():
                task.cancel()
        
        # Clear all data structures
        self._error_history.clear()
        self._active_errors.clear()
        self._error_callbacks.clear()
        self._recovery_callbacks.clear()
        self._health_callbacks.clear()
        
        logger.info("ErrorRecoveryManager cleaned up")


# Global error recovery manager instance
error_recovery = ErrorRecoveryManager()


# Convenience functions
def handle_error(error: Exception, context: Optional[Dict[str, Any]] = None,
                severity: ErrorSeverity = ErrorSeverity.MEDIUM,
                category: ErrorCategory = ErrorCategory.UNKNOWN) -> str:
    """Handle error with recovery system."""
    return error_recovery.handle_error(error, context, severity, category)


def add_error_callback(callback: Callable, error_type: Optional[str] = None):
    """Add error callback."""
    error_recovery.add_error_callback(callback, error_type)


def add_recovery_callback(callback: Callable, recovery_type: Optional[str] = None):
    """Add recovery callback."""
    error_recovery.add_recovery_callback(callback, recovery_type)


def get_system_health() -> Dict[str, Any]:
    """Get overall system health status."""
    health_status = error_recovery.get_health_status()
    error_stats = error_recovery.get_error_stats()
    recovery_stats = error_recovery.get_recovery_stats()
    
    return {
        'components': {comp: asdict(status) for comp, status in health_status.items()},
        'error_stats': error_stats,
        'recovery_stats': recovery_stats,
        'overall_health': _calculate_overall_health(health_status.values())
    }


def _calculate_overall_health(health_statuses) -> str:
    """Calculate overall system health."""
    if not health_statuses:
        return 'unknown'
    
    status_counts = defaultdict(int)
    for status in health_statuses:
        status_counts[status.status] += 1
    
    # Determine overall health based on worst status
    if 'failed' in status_counts:
        return 'failed'
    elif 'unhealthy' in status_counts:
        return 'unhealthy'
    elif 'degraded' in status_counts:
        return 'degraded'
    else:
        return 'healthy'


def start_health_monitoring():
    """Start system health monitoring."""
    error_recovery.start_health_monitoring()


def cleanup_error_recovery():
    """Cleanup error recovery system."""
    error_recovery.cleanup()
