"""
Local config storage utility for Kiln addon.

Handles persistent storage of user credentials, provider config, settings and
chat history as JSON files under ~/.config/blender/kiln. NOTE: files are
plaintext on disk (the pre-Phase-4 name "SecureStorage" overstated this); the
config dir and files are created 0700/0600 to limit exposure to the user's
own account.
"""

import json
import os
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, Optional, List

from .logger import logger

# --- LLM provider config (plan Phase 3) ------------------------------------
# Local-first: openai_compat is the default provider type (Ollama speaks the
# OpenAI HTTP dialect out of the box); OpenRouter stays fully supported with
# its key flow in openrouter.json unchanged.
PROVIDER_OPENAI_COMPAT = "openai_compat"
PROVIDER_OPENROUTER = "openrouter"
AGENT_PERMISSIONS = ("Restricted", "Standard", "Unrestricted")
PROVIDER_TYPES = (PROVIDER_OPENAI_COMPAT, PROVIDER_OPENROUTER)

LOCAL_DEFAULT_BASE_URL = "http://localhost:8080/v1"  # Ollama
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

DEFAULT_PROVIDER_TIMEOUTS = {PROVIDER_OPENAI_COMPAT: 300, PROVIDER_OPENROUTER: 120}
DEFAULT_HISTORY_TOKEN_BUDGETS = {PROVIDER_OPENAI_COMPAT: 750, PROVIDER_OPENROUTER: 1500}


def normalize_provider_base_url(base_url: Optional[str]) -> Optional[str]:
    """Normalize an OpenAI-compatible server base URL.

    Rules (plan 3.1): require an http(s):// scheme, strip trailing slashes,
    block 0.0.0.0 (not a connectable client address).

    Returns:
        The normalized URL string, or None when the value is unusable.
    """
    url = (base_url or "").strip()
    url = url.rstrip("/")
    if not url or "://" not in url:
        return None
    from urllib.parse import urlsplit
    try:
        parsed = urlsplit(url)
        if (parsed.scheme not in ("http", "https") or parsed.username is not None
                or parsed.hostname in (None, "0.0.0.0", "::") or parsed.port == 0
                or parsed.query or parsed.fragment or any(c.isspace() for c in url)):
            return None
    except ValueError:
        return None
    return url


class LocalConfigStorage:
    """Plaintext-JSON config storage under the user's config directory."""

    def __init__(self):
        self.config_dir = self._get_config_dir()
        self.credentials_file = self.config_dir / "credentials.json"
        self.instructions_file = self.config_dir / "instructions.json"
        self.settings_file = self.config_dir / "settings.json"
        self.openrouter_file = self.config_dir / "openrouter.json"
        self.provider_file = self.config_dir / "provider.json"
        self.chat_history_file = self.config_dir / "chat_history.json"

        self._migrate_legacy_config_dir()
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self._harden_config_dir()

    def _harden_config_dir(self):
        """Restrict the config dir to the owner (0700).

        Files hold plaintext keys/settings (0600 via _atomic_write); the dir
        itself must not be world/group readable either. Best-effort — a
        failure here never blocks storage use.
        """
        try:
            os.chmod(self.config_dir, 0o700)
        except Exception as e:
            logger.debug(f"Could not tighten config dir permissions: {e}")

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
                    f"Migrated legacy config to {self.config_dir}: {', '.join(moved)}"
                )
        except Exception as e:
            logger.error(f"Legacy config migration failed (non-fatal): {e}")

    def _get_config_dir(self) -> Path:
        """Get the config directory, handling Flatpak sandboxing."""
        home = Path.home()

        # Check if running in Flatpak
        is_flatpak = os.path.exists("/.flatpak-info")

        if is_flatpak:
            # Flatpak: use the sandboxed config directory
            flatpak_config = (
                home
                / ".var"
                / "app"
                / "org.blender.Blender"
                / "config"
                / "blender"
                / "kiln"
            )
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
                    mode="w",
                    dir=file_path.parent,
                    prefix=f".{file_path.name}.",
                    suffix=".tmp",
                    delete=False,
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
                logger.warning(
                    f"Write attempt {attempt + 1} failed for {file_path}: {str(e)}"
                )

                if temp_file and os.path.exists(temp_file.name):
                    try:
                        os.unlink(temp_file.name)
                    except:
                        pass

                if attempt < max_retries - 1:

                    time.sleep(0.1 * (2**attempt))
                else:
                    logger.error(
                        f"Failed to write {file_path} after {max_retries} attempts"
                    )
                    return False

        return False

    def save_credentials(
        self, user_id: str, token: str, email: str = "", plan: str = ""
    ) -> bool:
        """Save user credentials to the config dir (plaintext JSON, 0600)."""
        try:
            credentials = {
                "user_id": user_id,
                "token": token,
                "email": email,
                "plan": plan,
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

            with open(self.credentials_file, "r") as f:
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
                logger.error(
                    f"Invalid instructions format: expected list, got {type(instructions)}"
                )
                return False

            validated_instructions = []
            for i, instruction in enumerate(instructions):
                if not isinstance(instruction, dict):
                    logger.error(
                        f"Invalid instruction at index {i}: expected dict, got {type(instruction)}"
                    )
                    return False

                if "text" not in instruction:
                    logger.error(
                        f"Invalid instruction at index {i}: missing 'text' field"
                    )
                    return False

                validated_instruction = {
                    "text": str(instruction.get("text", "")),
                    "enabled": bool(instruction.get("enabled", True)),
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
                logger.error(
                    f"Invalid instruction format: expected str, got {type(instruction_text)}"
                )
                return False

            instruction_data = {"instruction": instruction_text.strip()}

            success = self._atomic_write(self.instructions_file, instruction_data)

            if success:
                logger.info(
                    f"Saved custom instruction ({len(instruction_text)} characters)"
                )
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

            with open(self.instructions_file, "r") as f:
                data = json.load(f)

            if not isinstance(data, list):
                logger.error(
                    f"Invalid instructions file format: expected list, got {type(data)}"
                )
                return None

            validated_instructions = []
            for i, instruction in enumerate(data):
                if not isinstance(instruction, dict):
                    logger.warning(
                        f"Invalid instruction at index {i}: expected dict, got {type(instruction)}"
                    )
                    continue

                if "text" not in instruction:
                    logger.warning(
                        f"Invalid instruction at index {i}: missing 'text' field"
                    )
                    continue

                validated_instruction = {
                    "text": str(instruction.get("text", "")),
                    "enabled": bool(instruction.get("enabled", True)),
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

            with open(self.instructions_file, "r") as f:
                data = json.load(f)

            if isinstance(data, list):

                combined_instructions = []
                for instruction in data:
                    if isinstance(instruction, dict) and instruction.get(
                        "enabled", True
                    ):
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
                logger.error(
                    f"Invalid instruction file format: expected dict or list, got {type(data)}"
                )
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

        Plan Phase 4: settings.json holds a single canonical "model" key.
        (Legacy files may still contain agent_model/ask_model/mode copies —
        load_settings() falls back to them; provider type lives ONLY in
        provider.json, never duplicated here.)

        Args:
            settings_data: Dictionary containing settings data

        Returns:
            bool: True if successful, False otherwise
        """
        try:

            if not isinstance(settings_data, dict):
                logger.error(
                    f"Invalid settings format: expected dict, got {type(settings_data)}"
                )
                return False

            from ..llm.models import (
                DEFAULT_MODEL,  # local import: avoid utils<->llm package cycle
            )

            model = (
                settings_data.get("model")
                or settings_data.get("agent_model")
                or settings_data.get("ask_model")
                or DEFAULT_MODEL
            )

            normalized_settings = {"model": str(model)}

            success = self._atomic_write(self.settings_file, normalized_settings)

            if success:
                logger.info(f"Saved settings: model={normalized_settings['model']}")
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

            with open(self.settings_file, "r") as f:
                data = json.load(f)

            if not isinstance(data, dict):
                logger.error("Invalid settings file format: expected dict")
                return None

            from ..llm.models import (
                DEFAULT_MODEL,  # local import: avoid utils<->llm package cycle
            )

            model = (
                data.get("model")
                or data.get("agent_model")
                or data.get("ask_model")
                or DEFAULT_MODEL
            )

            return {"model": str(model)}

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

    # ==================== CHAT HISTORY ====================

    def save_chat_history(self, data: dict) -> bool:
        """Persist the chat history snapshot to chat_history.json.

        Args:
            data: {"messages": [...], "chats": [...], "current_chat_id": str}

        Returns:
            bool: success.
        """
        try:
            return self._atomic_write(self.chat_history_file, data)
        except Exception as e:
            logger.error(f"Failed to save chat history: {str(e)}")
            return False

    def load_chat_history(self) -> Optional[dict]:
        """Load the persisted chat history snapshot.

        Returns:
            Optional[dict]: the snapshot, or None when nothing is stored
            or the file is unreadable.
        """
        try:
            if not self.chat_history_file.exists():
                return None
            with open(self.chat_history_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and isinstance(data.get("messages"), list):
                return data
            logger.warning("chat_history.json has an unexpected shape; ignoring")
            return None
        except Exception as e:
            logger.error(f"Failed to load chat history: {str(e)}")
            return None

    def clear_chat_history(self) -> bool:
        """Delete the persisted chat history.

        Returns:
            bool: True if no history file remains afterwards.
        """
        try:
            if self.chat_history_file.exists():
                self.chat_history_file.unlink()
            return True
        except Exception as e:
            logger.error(f"Failed to clear chat history: {str(e)}")
            return False

    def save_openrouter_api_key(self, api_key: str) -> bool:
        """Save OpenRouter API key (plaintext JSON, 0600 — see class docstring)."""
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

    # ------------------------------------------------------------------
    # LLM provider config (provider.json) — plan Phase 3.1
    # ------------------------------------------------------------------

    @staticmethod
    def _sanitize_provider_config(raw: Any) -> Optional[Dict[str, Any]]:
        """Validate/normalize a raw provider config dict.

        Returns a clean dict with keys type, base_url, api_key, timeout,
        temperature, max_tokens, history_token_budget — or None when the
        config is unusable (unknown provider type).
        """
        if not isinstance(raw, dict):
            return None

        provider_type = str(raw.get("type") or "").strip().lower()
        if provider_type not in PROVIDER_TYPES:
            return None

        if provider_type == PROVIDER_OPENROUTER:
            base_url = OPENROUTER_BASE_URL
        else:
            base_url = (
                normalize_provider_base_url(raw.get("base_url"))
                or LOCAL_DEFAULT_BASE_URL
            )

        api_key = (str(raw.get("api_key") or "").strip()) or None

        def _pos_int(value: Any) -> Optional[int]:
            if value is None:
                return None
            try:
                ivalue = int(value)
            except (TypeError, ValueError):
                return None
            return ivalue if ivalue > 0 else None

        temperature = None
        if raw.get("temperature") is not None:
            try:
                tvalue = float(raw.get("temperature"))
                if 0.0 <= tvalue <= 2.0:
                    temperature = tvalue
            except (TypeError, ValueError):
                temperature = None

        return {
            "model": str(raw.get("model") or "").strip(),
            "manual_model": bool(raw.get("manual_model")),
            "render_review_target": (raw["render_review_target"] if provider_type == PROVIDER_OPENAI_COMPAT
                              and raw.get("model") and raw.get("render_review_target") == [base_url, raw["model"]]
                              else None),
            "vision_target": (raw["vision_target"] if provider_type == PROVIDER_OPENAI_COMPAT
                              and raw.get("model") and raw.get("vision_target") == [base_url, raw["model"]]
                              else None),
            "fast_response": provider_type == PROVIDER_OPENAI_COMPAT and raw.get("fast_response") is True,
            "quality": raw.get("quality") if raw.get("quality") in ("Draft","Standard","High","Ultra") else "Standard",
            "agent_permission": (raw.get("agent_permission")
                                 if raw.get("agent_permission") in AGENT_PERMISSIONS else "Standard"),
            "type": provider_type,
            "base_url": base_url,
            "api_key": api_key,
            "timeout": _pos_int(raw.get("timeout")),
            "temperature": temperature,
            "max_tokens": _pos_int(raw.get("max_tokens")),
            "history_token_budget": _pos_int(raw.get("history_token_budget")),
        }

    def _profiles(self):
        if not self.provider_file.exists():
            return {}
        try:
            raw = json.loads(self.provider_file.read_text(encoding="utf-8"))
            active = self._sanitize_provider_config(raw)
            profiles = raw.get("profiles", {})
            if active and isinstance(profiles, dict):
                profiles[active["type"]] = active
                return profiles
        except (ValueError, OSError, AttributeError):
            pass
        return {}

    def provider_profile(self, kind):
        """Construct a draft using only credentials belonging to this provider."""
        saved = self._profiles().get(kind, {})
        cfg = self._sanitize_provider_config(dict(saved, type=kind))
        if kind == PROVIDER_OPENROUTER:
            cfg["api_key"] = self.load_openrouter_api_key() or cfg["api_key"]
        elif cfg["base_url"] == OPENROUTER_BASE_URL:
            cfg = self._sanitize_provider_config({"type": kind})
        return cfg

    def save_provider_config(self, config: Dict[str, Any]) -> bool:
        """Persist the LLM provider config to provider.json (atomic write)."""
        try:
            clean = self._sanitize_provider_config(config)
            if clean is None:
                logger.error("Refusing to save invalid provider config")
                return False
            profiles = self._profiles()
            profiles.pop(clean["type"], None)
            clean["profiles"] = profiles
            if self._atomic_write(self.provider_file, clean):
                logger.info(
                    f"Provider config saved: type={clean['type']}, base_url={clean['base_url']}"
                )
                return True
            return False
        except Exception as e:
            logger.error(f"Failed to save provider config: {str(e)}")
            return False

    def load_provider_config(self) -> Dict[str, Any]:
        """Load the effective LLM provider config.

        When provider.json is absent (or corrupt) the effective config is
        local-first, except that users who already saved an OpenRouter key
        keep their existing key flow unchanged:
          1. saved provider.json  -> as configured
          2. openrouter.json key  -> openrouter provider
          3. otherwise            -> local default (Ollama at :8080)

        The returned dict always carries: type, base_url, api_key, timeout,
        temperature, max_tokens, history_token_budget, plus the derived keys
        'requires_api_key' and 'is_saved'.
        """
        config = None
        is_saved = False
        try:
            if self.provider_file.exists():
                with open(self.provider_file, "r") as f:
                    config = self._sanitize_provider_config(json.load(f))
                is_saved = config is not None
                if config is None:
                    logger.warning(
                        "Invalid provider.json content — falling back to provider defaults"
                    )
        except Exception as e:
            logger.error(f"Failed to load provider config: {str(e)}")

        if config is None:
            openrouter_key = self.load_openrouter_api_key()
            if openrouter_key:
                config = self._sanitize_provider_config(
                    {"type": PROVIDER_OPENROUTER, "api_key": openrouter_key}
                )
            else:
                config = self._sanitize_provider_config(
                    {"type": PROVIDER_OPENAI_COMPAT, "base_url": LOCAL_DEFAULT_BASE_URL}
                )

        # OpenRouter keeps trusting openrouter.json (settings view key section) first.
        if config["type"] == PROVIDER_OPENROUTER:
            openrouter_key = self.load_openrouter_api_key()
            if openrouter_key:
                config["api_key"] = openrouter_key

        if config["type"] == PROVIDER_OPENAI_COMPAT and config["base_url"] == OPENROUTER_BASE_URL:
            config = self._sanitize_provider_config({"type": PROVIDER_OPENAI_COMPAT})
            is_saved = False
        config["is_saved"] = is_saved
        config["requires_api_key"] = config["type"] == PROVIDER_OPENROUTER
        return config

    def clear_provider_config(self) -> bool:
        """Delete provider.json (falls back to effective defaults on next load)."""
        try:
            if self.provider_file.exists():
                self.provider_file.unlink()
                logger.info("Provider config cleared")
            return True
        except Exception as e:
            logger.error(f"Failed to clear provider config: {str(e)}")
            return False

    def has_credentials(self) -> bool:
        """True when the current provider can start chatting right away.

        OpenRouter needs a stored key; a local OpenAI-compatible server is
        usable once the user explicitly saved a provider config (no key
        required). Fresh installs without either land on the auth view.
        """
        try:
            config = self.load_provider_config()
            if config["type"] == PROVIDER_OPENROUTER:
                return bool((config.get("api_key") or "").strip())
            return bool(config.get("is_saved"))
        except Exception as e:
            logger.error(f"Failed to determine credentials state: {str(e)}")
            return False


config_storage = LocalConfigStorage()


def repair_storage(
    backup_path: Optional[str] = None, repair_level: str = "auto"
) -> bool:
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
    storage = config_storage
    files = [
        storage.credentials_file,
        storage.instructions_file,
        storage.settings_file,
        storage.openrouter_file,
        storage.provider_file,
    ]

    def _parses(path: Path) -> Optional[bool]:
        """True/False if parseable, None if the file does not exist."""
        if not path.exists():
            return None
        try:
            with open(path, "r", encoding="utf-8") as f:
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
                f"{file_path.name}.corrupt-{int(time.time())}"
            )
            file_path.rename(quarantined)
            logger.warning(
                f"Quarantined corrupt file to {quarantined.name}; "
                f"defaults will be regenerated"
            )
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
    key (openrouter.json) and the provider config (provider.json) are kept so
    the user does not have to re-authenticate or re-point the addon at a local
    model server.

    Returns:
        bool: True if all targeted files are gone afterwards.
    """
    storage = config_storage

    files = [
        storage.credentials_file,
        storage.instructions_file,
        storage.settings_file,
        storage.chat_history_file,
    ]
    if not preserve_config:
        files.append(storage.openrouter_file)
        files.append(storage.provider_file)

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
        f"success={all_cleared})"
    )
    return all_cleared
