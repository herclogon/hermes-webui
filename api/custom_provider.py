"""Local WebUI extension: create named OpenAI-compatible providers."""
import re
from urllib.parse import urlsplit


def validate_provider(body):
    if not isinstance(body, dict):
        raise ValueError("Expected a JSON object")
    for field in ("name", "base_url", "api_key", "models", "api_mode"):
        if field in body and not isinstance(body[field], str):
            raise ValueError(f"{field} must be text")
    name = body.get("name", "").strip()
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9 ._-]{0,63}", name):
        raise ValueError("Name must start with a letter and contain at most 64 letters, numbers, spaces, dots, underscores or hyphens")
    url = body.get("base_url", "").strip().rstrip("/")
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError:
        raise ValueError("Invalid base URL") from None
    if (len(url) > 2048 or parsed.scheme not in {"http", "https"} or not parsed.hostname
            or parsed.username is not None or parsed.password is not None
            or parsed.query or parsed.fragment or any(c.isspace() or ord(c) < 32 for c in url)
            or port == 0):
        raise ValueError("Use an HTTP(S) base URL without credentials, query or fragment")
    key = body.get("api_key", "").strip()
    if not key or len(key) > 8192 or any(ord(c) < 32 for c in key):
        raise ValueError("A valid client API key is required")
    mode = body.get("api_mode", "chat_completions")
    if mode not in {"chat_completions", "responses"}:
        raise ValueError("Unsupported API mode")
    raw_models = body.get("models", "")
    if len(raw_models) > 16384:
        raise ValueError("Model list is too long")
    models = list(dict.fromkeys(m.strip() for m in re.split(r"[,\n]", raw_models) if m.strip()))
    if len(models) > 100 or any(len(m) > 256 or any(ord(c) < 32 for c in m) for m in models):
        raise ValueError("Use at most 100 model IDs, each at most 256 characters")
    entry = {"name": name, "base_url": url, "api_key": key, "api_mode": mode}
    if models:
        entry["models"] = models
    return entry


def create_custom_provider(body):
    from api import config, yaml_compat
    from api.providers import invalidate_providers_cache

    entry = validate_provider(body)
    provider_id = config._custom_provider_slug_from_name(entry["name"])
    # Use the request's active profile, not a global/default home directory.
    path = config._get_config_path()
    with config._cfg_lock:
        cfg = yaml_compat.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}
        if cfg is None:
            cfg = {}
        if not isinstance(cfg, dict):
            raise ValueError("The existing configuration must be a mapping")
        entries = cfg.get("custom_providers", [])
        if not isinstance(entries, list):
            raise ValueError("The existing custom_providers setting must be a list")
        if any(config._custom_provider_slug_from_name(e.get("name")) == provider_id
               for e in config._custom_provider_entries(cfg) if isinstance(e, dict)):
            raise ValueError("A provider with this name already exists; choose another name")
        cfg["custom_providers"] = [*entries, entry]
        # Existing atomic writer also invalidates the parsed YAML cache.
        config._save_yaml_config_file(path, cfg)
        path.chmod(0o600)
    config.reload_config()
    config.invalidate_models_cache()
    invalidate_providers_cache()
    # Never return credentials, endpoint error bodies, or the full config.
    return {"ok": True, "provider": provider_id, "display_name": entry["name"]}
