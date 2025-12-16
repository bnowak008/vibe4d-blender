"""
Error learning system for Vibe4D addon.

Captures execution errors and their patterns to improve future code generation.
"""

import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Any
from datetime import datetime

from .logger import logger


class ErrorLearningManager:
    """Manages persistent storage and retrieval of error patterns."""

    MAX_ERRORS = 50
    
    def __init__(self):
        self.config_dir = Path.home() / ".config" / "blender" / "vibe4d"
        self.errors_file = self.config_dir / "learned_errors.json"
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self._errors_cache: Optional[List[Dict[str, Any]]] = None

    def _load_errors(self) -> List[Dict[str, Any]]:
        """Load errors from persistent storage."""
        if self._errors_cache is not None:
            return self._errors_cache
            
        try:
            if not self.errors_file.exists():
                self._errors_cache = []
                return []
                
            with open(self.errors_file, 'r') as f:
                data = json.load(f)
                
            if isinstance(data, list):
                self._errors_cache = data
                return data
            return []
        except Exception as e:
            logger.error(f"Failed to load learned errors: {e}")
            return []

    def _save_errors(self, errors: List[Dict[str, Any]]) -> bool:
        """Save errors to persistent storage."""
        try:
            errors = errors[-self.MAX_ERRORS:]
            
            with open(self.errors_file, 'w') as f:
                json.dump(errors, f, indent=2)
            
            self._errors_cache = errors
            return True
        except Exception as e:
            logger.error(f"Failed to save learned errors: {e}")
            return False

    def record_error(self, error_msg: str, code_snippet: str = "", fix_hint: str = "") -> bool:
        """
        Record an error pattern for future reference.
        
        Args:
            error_msg: The error message
            code_snippet: Optional code that caused the error
            fix_hint: Optional hint for how to fix this error
        """
        try:
            pattern = self._extract_error_pattern(error_msg)
            if not pattern:
                return False
            
            errors = self._load_errors()
            
            for existing in errors:
                if existing.get("pattern") == pattern:
                    existing["count"] = existing.get("count", 1) + 1
                    existing["last_seen"] = datetime.now().isoformat()
                    if fix_hint and not existing.get("fix_hint"):
                        existing["fix_hint"] = fix_hint
                    self._save_errors(errors)
                    return True
            
            new_error = {
                "pattern": pattern,
                "original_error": error_msg[:500],
                "code_snippet": code_snippet[:200] if code_snippet else "",
                "fix_hint": fix_hint,
                "count": 1,
                "first_seen": datetime.now().isoformat(),
                "last_seen": datetime.now().isoformat()
            }
            
            errors.append(new_error)
            self._save_errors(errors)
            
            logger.debug(f"Recorded new error pattern: {pattern}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to record error: {e}")
            return False

    def _extract_error_pattern(self, error_msg: str) -> Optional[str]:
        """Extract a generalizable pattern from an error message."""
        patterns = [
            (r"'(\w+)' object has no attribute '(\w+)'", 
             lambda m: f"'{m.group(1)}' has no attribute '{m.group(2)}'"),
            (r"keyword \"(\w+)\" unrecognized",
             lambda m: f"Unrecognized operator keyword: {m.group(1)}"),
            (r"enum \"(\w+)\" not found in \(([^)]+)\)",
             lambda m: f"Invalid enum '{m.group(1)}', valid: {m.group(2)}"),
            (r"key \"([^\"]+)\" not found",
             lambda m: f"Key not found: {m.group(1)}"),
            (r"name '(\w+)' is not defined",
             lambda m: f"Undefined variable: {m.group(1)}"),
            (r"attribute \"(\w+)\" not found",
             lambda m: f"Attribute not found: {m.group(1)}"),
            (r"Operator (\S+)\.poll\(\) failed",
             lambda m: f"Operator needs context: {m.group(1)}"),
            (r"index (\d+) out of range, size (\d+)",
             lambda m: f"Index out of range (accessed {m.group(1)}, size {m.group(2)})"),
        ]
        
        for regex, formatter in patterns:
            match = re.search(regex, error_msg)
            if match:
                return formatter(match)
        
        if len(error_msg) < 200:
            return error_msg.strip()
            
        return None

    def get_relevant_errors(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Get most relevant errors sorted by frequency."""
        errors = self._load_errors()
        sorted_errors = sorted(errors, key=lambda x: x.get("count", 0), reverse=True)
        return sorted_errors[:limit]

    def get_error_summary_for_prompt(self, max_chars: int = 1500) -> str:
        """Generate a summary of common errors for inclusion in system prompt."""
        errors = self.get_relevant_errors(limit=15)
        
        if not errors:
            return ""
        
        lines = ["\nCOMMON ERRORS TO AVOID (learned from previous failures):"]
        
        char_count = len(lines[0])
        for error in errors:
            pattern = error.get("pattern", "")
            fix = error.get("fix_hint", "")
            count = error.get("count", 1)
            
            if fix:
                line = f"- {pattern} -> Fix: {fix}"
            else:
                line = f"- {pattern} (occurred {count}x)"
            
            if char_count + len(line) + 1 > max_chars:
                break
                
            lines.append(line)
            char_count += len(line) + 1
        
        return "\n".join(lines)

    def add_fix_hint(self, pattern: str, fix_hint: str) -> bool:
        """Add a fix hint to an existing error pattern."""
        try:
            errors = self._load_errors()
            
            for error in errors:
                if error.get("pattern") == pattern:
                    error["fix_hint"] = fix_hint
                    self._save_errors(errors)
                    return True
            return False
        except Exception as e:
            logger.error(f"Failed to add fix hint: {e}")
            return False

    def clear_errors(self) -> bool:
        """Clear all learned errors."""
        try:
            if self.errors_file.exists():
                self.errors_file.unlink()
            self._errors_cache = None
            return True
        except Exception as e:
            logger.error(f"Failed to clear errors: {e}")
            return False


error_learning = ErrorLearningManager()

