"""
Secure storage utility for Kiln addon.

Handles persistent storage of user credentials and custom instructions.
"""

import json
import os
import shutil
import tempfile
import time
from pathlib import Path
from typing import Dict, Optional, List

from .logger import logger


class SecureStorage:
    """Secure storage for user credentials and settings."""

    def __init__(self):
        self.config_dir = self._get_config_dir()
        self.credentials_file = self.config_dir / "credentials.json"
        self.instructions_file = self.config_dir / "instructions.json"
        self.settings_file = self.config_dir / "settings.json"
        self.openrouter_file = self.config_dir / "openrouter.json"

        self._migrate_legacy_config_dir()
        self.config_dir.mkdir(parents=True, exist_ok=True)

    def _migrate_legacy_config_dir(self):
        """One-time move of data from the pre-rename 'vibe4d' config directory.

        The project was renamed to Kiln; carry over user data (openrouter.json
        holds the API key, plus settings/instructions/snapshots) into the new
        directory. Existing files in the new location are never overwritten.
        """
        legacy_dir = self.config_dir.parent / "vibe4d"
        try:
            if legacy_dir == self.config_dir or not legacy_dir.is_dir():
                return
            self.config_dir.mkdir(parents=True, exist_ok=True)
            moved = []
            for item in legacy_dir.iterdir():
                target = self.config_dir / item.name
                if target.exists():
                    continue
                shutil.move(str(item), str(target))
                moved.append(item.name)
            if not any(legacy_dir.iterdir()):
                legacy_dir.rmdir()
            if moved:
                logger.info(
                    f"Migrated legacy config to {self.config_dir}: {', '.join(moved)}")
        except Exception as e:
            logger.error(f"Legacy config migration failed (non-fatal): {e}")
    
    def _get_config_dir(self) -> Path:
        """Get the config directory, handling Flatpak sandboxing."""
        home = Path.home()
        
        # Check if running in Flatpak
        is_flatpak = os.path.exists("/.flatpak-info")
        
        if is_flatpak:
            # Flatpak: use the sandboxed config directory
            flatpak_config = home / ".var" / "app" / "org.blender.Blender" / "config" / "blender" / "kiln"
            return flatpak_config
        else:
            # Standard location
            return home / ".config" / "blender" / "kiln"

    def _atomic_write(self, file_path: Path, data: dict, max_retries: int = 3) -> bool:
        """
        Atomic write operation with retry logic.
        
        Args:
            file_path: Path to the target file
            data: Data to write
            max_retries: Maximum number of retry attempts
            
        Returns:
            bool: True if successful, False otherwise
        """
        for attempt in range(max_retries):
            try:
                file_path.parent.mkdir(parents=True, exist_ok=True)

                temp_file = None
                with tempfile.NamedTemporaryFile(
                        mode='w',
                        dir=file_path.parent,
                        prefix=f".{file_path.name}.",
                        suffix=".tmp",
                        delete=False
                ) as temp_file:

                    json.dump(data, temp_file, indent=2, ensure_ascii=False)
                    temp_file.flush()
                    os.fsync(temp_file.fileno())
                    temp_file_path = temp_file.name

                os.chmod(temp_file_path, 0o600)

                shutil.move(temp_file_path, file_path)

                logger.debug(f"Successfully wrote {file_path} on attempt {attempt + 1}")
                return True

            except Exception as e:
                logger.warning(f"Write attempt {attempt + 1} failed for {file_path}: {str(e)}")

                if temp_file and os.path.exists(temp_file.name):
                    try:
                        os.unlink(temp_file.name)
                    except:
                        pass

                if attempt < max_retries - 1:

                    time.sleep(0.1 * (2 ** attempt))
                else:
                    logger.error(f"Failed to write {file_path} after {max_retries} attempts")
                    return False

        return False

    def save_credentials(self, user_id: str, token: str, email: str = "", plan: str = "") -> bool:
        """Save user credentials securely."""
        try:
            credentials = {
                "user_id": user_id,
                "token": token,
                "email": email,
                "plan": plan
            }

            success = self._atomic_write(self.credentials_file, credentials)

            if success:
                pass
            else:
                logger.error("Failed to save credentials")

            return success

        except Exception as e:
            logger.error(f"Failed to save credentials: {str(e)}")
            return False

    def load_credentials(self) -> Optional[Dict[str, str]]:
        """Load saved user credentials."""
        try:
            if not self.credentials_file.exists():
                logger.debug("No saved credentials found")
                return None

            with open(self.credentials_file, 'r') as f:
                credentials = json.load(f)

            if not credentials.get("user_id") or not credentials.get("token"):
                logger.warning("Invalid credentials file - missing required fields")
                return None

            return credentials

        except json.JSONDecodeError as e:
            logger.error(f"Invalid credentials file format: {str(e)}")
            return None
        except Exception as e:
            logger.error(f"Failed to load credentials: {str(e)}")
            return None

    def clear_credentials(self) -> bool:
        """Clear saved user credentials."""
        try:
            if self.credentials_file.exists():
                self.credentials_file.unlink()

            return True

        except Exception as e:
            logger.error(f"Failed to clear credentials: {str(e)}")
            return False

    def save_custom_instructions(self, instructions: List[Dict[str, any]]) -> bool:
        """
        Save custom instructions to persistent storage.
        
        Args:
            instructions: List of instruction dictionaries with 'text' and 'enabled' keys
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:

            if not isinstance(instructions, list):
                logger.error(f"Invalid instructions format: expected list, got {type(instructions)}")
                return False

            validated_instructions = []
            for i, instruction in enumerate(instructions):
                if not isinstance(instruction, dict):
                    logger.error(f"Invalid instruction at index {i}: expected dict, got {type(instruction)}")
                    return False

                if "text" not in instruction:
                    logger.error(f"Invalid instruction at index {i}: missing 'text' field")
                    return False

                validated_instruction = {
                    "text": str(instruction.get("text", "")),
                    "enabled": bool(instruction.get("enabled", True))
                }
                validated_instructions.append(validated_instruction)

            success = self._atomic_write(self.instructions_file, validated_instructions)

            if success:
                logger.info(f"Saved {len(validated_instructions)} custom instructions")
            else:
                logger.error("Failed to save custom instructions")

            return success

        except Exception as e:
            logger.error(f"Failed to save custom instructions: {str(e)}")
            return False

    def save_custom_instruction(self, instruction_text: str) -> bool:
        """
        Save single custom instruction to persistent storage.
        
        Args:
            instruction_text: Single instruction text string
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:

            if not isinstance(instruction_text, str):
                logger.error(f"Invalid instruction format: expected str, got {type(instruction_text)}")
                return False

            instruction_data = {
                "instruction": instruction_text.strip()
            }

            success = self._atomic_write(self.instructions_file, instruction_data)

            if success:
                logger.info(f"Saved custom instruction ({len(instruction_text)} characters)")
            else:
                logger.error("Failed to save custom instruction")

            return success

        except Exception as e:
            logger.error(f"Failed to save custom instruction: {str(e)}")
            return False

    def load_custom_instructions(self) -> Optional[List[Dict[str, any]]]:
        """
        Load saved custom instructions.
        
        Returns:
            List of instruction dictionaries or None if no instructions found
        """
        try:
            if not self.instructions_file.exists():
                logger.debug("No saved custom instructions found")
                return None

            with open(self.instructions_file, 'r') as f:
                data = json.load(f)

            if not isinstance(data, list):
                logger.error(f"Invalid instructions file format: expected list, got {type(data)}")
                return None

            validated_instructions = []
            for i, instruction in enumerate(data):
                if not isinstance(instruction, dict):
                    logger.warning(f"Invalid instruction at index {i}: expected dict, got {type(instruction)}")
                    continue

                if "text" not in instruction:
                    logger.warning(f"Invalid instruction at index {i}: missing 'text' field")
                    continue

                validated_instruction = {
                    "text": str(instruction.get("text", "")),
                    "enabled": bool(instruction.get("enabled", True))
                }
                validated_instructions.append(validated_instruction)

            logger.info(f"Loaded {len(validated_instructions)} custom instructions")
            return validated_instructions

        except json.JSONDecodeError as e:
            logger.error(f"Invalid instructions file format: {str(e)}")
            return None
        except Exception as e:
            logger.error(f"Failed to load custom instructions: {str(e)}")
            return None

    def load_custom_instruction(self) -> Optional[str]:
        """
        Load saved single custom instruction.
        
        Returns:
            Instruction text string or None if no instruction found
        """
        try:
            if not self.instructions_file.exists():
                return None

            with open(self.instructions_file, 'r') as f:
                data = json.load(f)

            if isinstance(data, list):

                combined_instructions = []
                for instruction in data:
                    if isinstance(instruction, dict) and instruction.get("enabled", True):
                        text = instruction.get("text", "").strip()
                        if text:
                            combined_instructions.append(text)

                if combined_instructions:

                    combined_text = "\n\n".join(combined_instructions)

                    self.save_custom_instruction(combined_text)

                    return combined_text
                else:
                    return None

            elif isinstance(data, dict):

                instruction_text = data.get("instruction", "")
                if instruction_text:
                    return instruction_text
                else:
                    return None
            else:
                logger.error(f"Invalid instruction file format: expected dict or list, got {type(data)}")
                return None

        except json.JSONDecodeError as e:
            logger.error(f"Invalid instruction file format: {str(e)}")
            return None
        except Exception as e:
            logger.error(f"Failed to load custom instruction: {str(e)}")
            return None

    def clear_custom_instructions(self) -> bool:
        """Clear saved custom instructions."""
        try:
            if self.instructions_file.exists():
                self.instructions_file.unlink()
                logger.info("Custom instructions cleared")
            return True

        except Exception as e:
            logger.error(f"Failed to clear custom instructions: {str(e)}")
            return False

    def clear_custom_instruction(self) -> bool:
        """Clear saved single custom instruction."""
        try:
            if self.instructions_file.exists():
                self.instructions_file.unlink()
                logger.info("Custom instruction cleared")
            return True

        except Exception as e:
            logger.error(f"Failed to clear custom instruction: {str(e)}")
            return False

    def save_settings(self, settings_data: Dict[str, str]) -> bool:
        """
        Save global settings.
        
        Args:
            settings_data: Dictionary containing settings data
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:

            if not isinstance(settings_data, dict):
                logger.error(f"Invalid settings format: expected dict, got {type(settings_data)}")
                return False

            normalized_settings = {
                "agent_model": str(settings_data.get("agent_model", "openai/gpt-4o-mini")),
                "ask_model": str(settings_data.get("ask_model", "openai/gpt-4o-mini")),
                "model": str(settings_data.get("model", "openai/gpt-4o-mini")),
                "mode": str(settings_data.get("mode", "agent"))
            }

            success = self._atomic_write(self.settings_file, normalized_settings)

            if success:
                logger.info(
                    f"Saved settings: agent_model={normalized_settings['agent_model']}, ask_model={normalized_settings['ask_model']}, mode={normalized_settings['mode']}")
            else:
                logger.error("Failed to save settings")

            return success

        except Exception as e:
            logger.error(f"Failed to save settings: {str(e)}")
            return False

    def load_settings(self) -> Optional[Dict[str, str]]:
        """
        Load saved global settings.
        
        Returns:
            Dictionary containing settings or None if no settings found
        """
        try:
            if not self.settings_file.exists():
                logger.debug("No saved settings found, using defaults")
                return None

            with open(self.settings_file, 'r') as f:
                data = json.load(f)

            if not isinstance(data, dict):
                logger.error("Invalid settings file format: expected dict")
                return None

            settings = {
                "agent_model": str(data.get("agent_model", "openai/gpt-4o-mini")),
                "ask_model": str(data.get("ask_model", "openai/gpt-4o-mini")),
                "model": str(data.get("model", "openai/gpt-4o-mini")),
                "mode": str(data.get("mode", "agent"))
            }

            return settings

        except json.JSONDecodeError as e:
            logger.error(f"Invalid settings file format: {str(e)}")
            return None
        except Exception as e:
            logger.error(f"Failed to load settings: {str(e)}")
            return None

    def clear_settings(self) -> bool:
        """Clear saved global settings."""
        try:
            if self.settings_file.exists():
                self.settings_file.unlink()
                logger.info("Global settings cleared")
            return True

        except Exception as e:
            logger.error(f"Failed to clear settings: {str(e)}")
            return False

    def save_openrouter_api_key(self, api_key: str) -> bool:
        """Save OpenRouter API key securely."""
        try:
            api_key = (api_key or "").strip()
            if not api_key:
                logger.error("Refusing to save empty OpenRouter API key")
                return False

            data = {"openrouter_api_key": api_key}
            return self._atomic_write(self.openrouter_file, data)
        except Exception as e:
            logger.error(f"Failed to save OpenRouter API key: {str(e)}")
            return False

    def load_openrouter_api_key(self) -> Optional[str]:
        """Load saved OpenRouter API key."""
        try:
            if not self.openrouter_file.exists():
                return None

            with open(self.openrouter_file, "r") as f:
                data = json.load(f)

            if not isinstance(data, dict):
                return None

            api_key = (data.get("openrouter_api_key") or "").strip()
            return api_key or None
        except Exception as e:
            logger.error(f"Failed to load OpenRouter API key: {str(e)}")
            return None

    def clear_openrouter_api_key(self) -> bool:
        """Clear saved OpenRouter API key."""
        try:
            if self.openrouter_file.exists():
                self.openrouter_file.unlink()
            return True
        except Exception as e:
            logger.error(f"Failed to clear OpenRouter API key: {str(e)}")
            return False


secure_storage = SecureStorage()


def repair_storage(backup_path: Optional[str] = None, repair_level: str = "auto") -> bool:
    """Attempt to repair the config storage after corruption.

    Checks every known JSON file. A file that fails to parse is moved aside
    to ``<name>.corrupt-<timestamp>`` (preserving it for post-mortem) so the
    application can regenerate a clean default on next use. When ``backup_path``
    is given, each corrupt file is first restored from a same-named file inside
    that directory if one parses cleanly.

    Args:
        backup_path: Optional directory containing replacement copies of the
            JSON files (e.g. a pre-failure backup of the config dir).
        repair_level: "auto" (default) quarantines/restores as needed;
            "check" only validates and reports without modifying anything.

    Returns:
        bool: True if all storage files are readable (or fixed) afterwards.
    """
    storage = secure_storage
    files = [
        storage.credentials_file,
        storage.instructions_file,
        storage.settings_file,
        storage.openrouter_file,
    ]

    def _parses(path: Path) -> Optional[bool]:
        """True/False if parseable, None if the file does not exist."""
        if not path.exists():
            return None
        try:
            with open(path, 'r', encoding='utf-8') as f:
                json.load(f)
            return True
        except Exception:
            return False

    def _restore_from_backup(path: Path) -> bool:
        if not backup_path:
            return False
        try:
            candidate = Path(backup_path) / path.name
            if _parses(candidate):
                shutil.copyfile(candidate, path)
                logger.info(f"Repaired {path.name} from backup: {candidate}")
                return True
        except Exception as e:
            logger.warning(f"Backup restore failed for {path.name}: {e}")
        return False

    healthy = True
    repaired = 0

    for file_path in files:
        status = _parses(file_path)
        if status is not False:
            continue  # missing or healthy

        healthy = False
        logger.error(f"Corrupt storage file detected: {file_path}")

        if repair_level == "check":
            continue

        if _restore_from_backup(file_path):
            repaired += 1
            continue

        # Quarantine the corrupt file so defaults can take over.
        try:
            quarantined = file_path.with_name(
                f"{file_path.name}.corrupt-{int(time.time())}")
            file_path.rename(quarantined)
            logger.warning(
                f"Quarantined corrupt file to {quarantined.name}; "
                f"defaults will be regenerated")
            repaired += 1
        except Exception as e:
            logger.error(f"Failed to quarantine {file_path.name}: {e}")

    if healthy:
        logger.info("Storage integrity check passed - nothing to repair")
    else:
        logger.info(f"Storage repair finished: {repaired} file(s) fixed")

    # Re-verify after repair attempts.
    return all(_parses(f) is not False for f in files)


def reset_storage(preserve_config: bool = True) -> bool:
    """Reset storage to a clean state.

    Deletes the credentials, settings and instructions files so the addon
    starts from defaults. When ``preserve_config`` is True the OpenRouter API
    key (openrouter.json) is kept so the user does not have to re-authenticate.

    Returns:
        bool: True if all targeted files are gone afterwards.
    """
    storage = secure_storage

    files = [
        storage.credentials_file,
        storage.instructions_file,
        storage.settings_file,
    ]
    if not preserve_config:
        files.append(storage.openrouter_file)

    all_cleared = True
    for file_path in files:
        try:
            if file_path.exists():
                file_path.unlink()
                logger.info(f"Reset removed {file_path.name}")
        except Exception as e:
            logger.error(f"Failed to remove {file_path.name} during reset: {e}")
            all_cleared = False

    # Drop any quarantine leftovers from previous repairs too.
    try:
        for leftover in storage.config_dir.glob("*.corrupt-*"):
            leftover.unlink()
            logger.info(f"Removed quarantine file {leftover.name}")
    except Exception as e:
        logger.debug(f"Could not clean quarantine files: {e}")

    logger.info(
        f"Storage reset complete (preserve_config={preserve_config}, "
        f"success={all_cleared})")
    return all_cleared
