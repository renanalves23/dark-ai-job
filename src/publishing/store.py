from __future__ import annotations

import base64
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import stat
import threading
import time
from typing import Any, Literal
import uuid

from src.publishing.models import (
    ChannelDefaults,
    ConnectedAccountPublic,
    ConnectedAccountRecord,
    OAuthAppConfigPublic,
    PlatformName,
    PublishJobPublic,
    QuotaSummary,
)

DEFAULT_REDIRECT_URI = "http://localhost:8000/api/publishing/youtube/oauth/callback"
DAILY_QUOTA_LIMIT = 10000
QUOTA_VIDEO_UPLOAD = 1600
QUOTA_THUMBNAIL_SET = 50
QUOTA_CAPTION_INSERT = 400


def _read_env_file(env_path: Path | None) -> dict[str, str]:
    """Parse a lightweight .env file without mutating os.environ."""
    if env_path is None or not env_path.is_file():
        return {}
    parsed: dict[str, str] = {}
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            continue
        if len(value) >= 2 and (
            (value.startswith('"') and value.endswith('"'))
            or (value.startswith("'") and value.endswith("'"))
        ):
            value = value[1:-1]
        parsed[key] = value
    return parsed


def _mask_client_id(client_id: str) -> str:
    cleaned = client_id.strip()
    if not cleaned:
        return ""
    if len(cleaned) <= 10:
        return f"{cleaned[:2]}***{cleaned[-2:]}" if len(cleaned) > 4 else "***"
    return f"{cleaned[:6]}...{cleaned[-6:]}"


def _derive_keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    if length == 0:
        return b""
    chunks: list[bytes] = []
    counter = 0
    remaining = length
    while remaining > 0:
        block = hashlib.sha256(enc_key + nonce + counter.to_bytes(4, "big")).digest()
        chunks.append(block[:remaining])
        remaining -= len(block)
        counter += 1
    return b"".join(chunks)


class TokenCipher:
    """Stdlib-only authenticated encryption (SHA-256 CTR + HMAC-SHA256)."""

    def __init__(self, secret_key: bytes | str) -> None:
        if isinstance(secret_key, str):
            master_key = hashlib.sha256(secret_key.encode("utf-8")).digest()
        elif len(secret_key) == 32:
            master_key = secret_key
        else:
            master_key = hashlib.sha256(secret_key).digest()
        self._enc_key = hmac.new(master_key, b"token-cipher-v1-enc", hashlib.sha256).digest()
        self._mac_key = hmac.new(master_key, b"token-cipher-v1-mac", hashlib.sha256).digest()

    def encrypt(self, plaintext: str) -> str:
        nonce = secrets.token_bytes(16)
        raw = plaintext.encode("utf-8")
        keystream = _derive_keystream(self._enc_key, nonce, len(raw))
        ciphertext = bytes(a ^ b for a, b in zip(raw, keystream))
        mac = hmac.new(self._mac_key, b"v1:" + nonce + ciphertext, hashlib.sha256).digest()
        return ":".join(
            [
                "v1",
                base64.b64encode(nonce).decode("ascii"),
                base64.b64encode(ciphertext).decode("ascii"),
                base64.b64encode(mac).decode("ascii"),
            ]
        )

    def decrypt(self, token: str) -> str:
        if not isinstance(token, str):
            raise ValueError("Encrypted token must be a string")
        parts = token.split(":")
        if len(parts) != 4 or parts[0] != "v1":
            raise ValueError("Invalid encrypted token format")
        try:
            nonce = base64.b64decode(parts[1], validate=True)
            ciphertext = base64.b64decode(parts[2], validate=True)
            mac = base64.b64decode(parts[3], validate=True)
        except Exception as exc:
            raise ValueError("Malformed base64 in encrypted token") from exc

        if len(nonce) != 16 or len(mac) != 32:
            raise ValueError("Invalid nonce or MAC length in encrypted token")

        expected_mac = hmac.new(
            self._mac_key, b"v1:" + nonce + ciphertext, hashlib.sha256
        ).digest()
        if not hmac.compare_digest(expected_mac, mac):
            raise ValueError("Token MAC verification failed")

        keystream = _derive_keystream(self._enc_key, nonce, len(ciphertext))
        raw = bytes(a ^ b for a, b in zip(ciphertext, keystream))
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("Decrypted payload is not valid UTF-8") from exc


def _write_bytes_atomic(path: Path, data: bytes, mode: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.{secrets.token_hex(6)}.tmp")
    if mode is not None:
        fd = os.open(str(tmp_path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
    else:
        tmp_path.write_bytes(data)
    os.replace(tmp_path, path)


def _write_json_file(path: Path, payload: Any, mode: int | None = None) -> None:
    data = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
    _write_bytes_atomic(path, data, mode=mode)


class PublishingStore:
    """Disk-backed store for OAuth config, encrypted accounts, upload queue, and UTC quota."""

    def __init__(self, data_dir: Path, env_path: Path | None = None) -> None:
        self.data_dir = Path(data_dir)
        self.staging_dir = self.data_dir / "staging"
        self.env_path = Path(env_path) if env_path is not None else None
        self._lock = threading.RLock()

        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.staging_dir.mkdir(parents=True, exist_ok=True)

        self._config_path = self.data_dir / "config.json"
        self._accounts_path = self.data_dir / "accounts.json"
        self._uploads_path = self.data_dir / "uploads.json"
        self._quota_path = self.data_dir / "quota.json"
        self._secret_key_path = self.data_dir / ".secret_key"

        self._env_file_vars = _read_env_file(self.env_path)
        self._cipher = TokenCipher(self._load_or_create_secret_key())
        self._uploads: dict[str, PublishJobPublic] = {}
        self._hydrate_uploads()

    def _get_env(self, key: str) -> str:
        if key in os.environ and os.environ[key].strip():
            return os.environ[key].strip()
        return self._env_file_vars.get(key, "").strip()

    def _load_or_create_secret_key(self) -> bytes | str:
        env_secret = self._get_env("PUBLISHING_SECRET_KEY")
        if env_secret:
            return env_secret

        if self._secret_key_path.is_file():
            if stat.S_IMODE(self._secret_key_path.stat().st_mode) != 0o600:
                os.chmod(self._secret_key_path, 0o600)
            key_bytes = self._secret_key_path.read_bytes()
            if len(key_bytes) >= 32:
                return key_bytes

        new_key = secrets.token_bytes(32)
        _write_bytes_atomic(self._secret_key_path, new_key, mode=0o600)
        return new_key

    def _read_config_raw(self) -> dict[str, Any]:
        if not self._config_path.is_file():
            return {}
        try:
            data = json.loads(self._config_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except json.JSONDecodeError:
            return {}

    def _decrypt_optional_secret(self, raw_secret: str) -> str:
        if not raw_secret:
            return ""
        if raw_secret.startswith("v1:"):
            return self._cipher.decrypt(raw_secret)
        return raw_secret

    def get_youtube_oauth_secrets(
        self,
    ) -> tuple[str, str, str, Literal["env", "platform", "unconfigured"]]:
        with self._lock:
            env_id = self._get_env("YOUTUBE_CLIENT_ID")
            env_secret = self._get_env("YOUTUBE_CLIENT_SECRET")
            env_redirect = self._get_env("YOUTUBE_REDIRECT_URI")

            raw = self._read_config_raw()
            yt = raw.get("youtube", {}) if isinstance(raw.get("youtube"), dict) else {}
            cfg_id = str(yt.get("client_id", "")).strip()
            cfg_secret_raw = str(yt.get("client_secret", "")).strip()
            cfg_secret = self._decrypt_optional_secret(cfg_secret_raw) if cfg_secret_raw else ""
            cfg_redirect = str(yt.get("redirect_uri", "")).strip()

            client_id = env_id or cfg_id
            client_secret = env_secret or cfg_secret
            redirect_uri = env_redirect or cfg_redirect or DEFAULT_REDIRECT_URI

            if env_id or env_secret:
                source: Literal["env", "platform", "unconfigured"] = "env"
            elif cfg_id or cfg_secret:
                source = "platform"
            else:
                source = "unconfigured"

            return client_id, client_secret, redirect_uri, source

    def get_youtube_config_public(self) -> OAuthAppConfigPublic:
        client_id, client_secret, redirect_uri, source = self.get_youtube_oauth_secrets()
        return OAuthAppConfigPublic(
            platform="youtube",
            client_id_masked=_mask_client_id(client_id),
            has_client_secret=bool(client_secret),
            source=source,
            redirect_uri=redirect_uri,
        )

    def save_youtube_config(
        self,
        client_id: str,
        client_secret: str | None = None,
        redirect_uri: str | None = None,
    ) -> OAuthAppConfigPublic:
        cleaned_id = client_id.strip()
        if not cleaned_id:
            raise ValueError("client_id cannot be empty")

        with self._lock:
            raw = self._read_config_raw()
            existing_yt = raw.get("youtube", {}) if isinstance(raw.get("youtube"), dict) else {}
            existing_secret_raw = str(existing_yt.get("client_secret", "")).strip()

            if client_secret is not None and client_secret.strip():
                secret_to_store = self._cipher.encrypt(client_secret.strip())
            elif existing_secret_raw:
                secret_to_store = existing_secret_raw
            else:
                secret_to_store = ""

            effective_redirect = (
                redirect_uri.strip()
                if redirect_uri and redirect_uri.strip()
                else str(existing_yt.get("redirect_uri", "")).strip() or DEFAULT_REDIRECT_URI
            )

            raw["youtube"] = {
                "client_id": cleaned_id,
                "client_secret": secret_to_store,
                "redirect_uri": effective_redirect,
            }
            _write_json_file(self._config_path, raw, mode=0o600)

        return self.get_youtube_config_public()

    def import_youtube_client_secret_json(
        self, raw_json: str | dict[str, Any]
    ) -> OAuthAppConfigPublic:
        if isinstance(raw_json, str):
            try:
                parsed = json.loads(raw_json)
            except json.JSONDecodeError as exc:
                raise ValueError("Invalid JSON in client_secret file") from exc
        else:
            parsed = raw_json

        if not isinstance(parsed, dict):
            raise ValueError("client_secret JSON must be an object")

        section: dict[str, Any] | None = None
        for key in ("web", "installed"):
            candidate = parsed.get(key)
            if isinstance(candidate, dict):
                section = candidate
                break

        if section is None:
            raise ValueError("JSON must contain a 'web' or 'installed' OAuth client block")

        client_id = str(section.get("client_id", "")).strip()
        client_secret = str(section.get("client_secret", "")).strip()
        if not client_id or not client_secret:
            raise ValueError("client_secret JSON is missing client_id or client_secret")

        redirect_uri: str | None = None
        uris = section.get("redirect_uris")
        if isinstance(uris, list):
            for uri in uris:
                if isinstance(uri, str) and "/api/publishing/youtube/oauth/callback" in uri:
                    redirect_uri = uri.strip()
                    break

        return self.save_youtube_config(
            client_id=client_id,
            client_secret=client_secret,
            redirect_uri=redirect_uri,
        )

    def _read_accounts_raw(self) -> list[dict[str, Any]]:
        if not self._accounts_path.is_file():
            return []
        try:
            data = json.loads(self._accounts_path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except json.JSONDecodeError:
            return []

    def _write_accounts_raw(self, records: list[ConnectedAccountRecord]) -> None:
        serialized: list[dict[str, Any]] = []
        for rec in records:
            serialized.append(
                {
                    "account_id": rec.account_id,
                    "platform": rec.platform,
                    "channel_id": rec.channel_id,
                    "channel_title": rec.channel_title,
                    "channel_handle": rec.channel_handle,
                    "thumbnail_url": rec.thumbnail_url,
                    "connected_at": rec.connected_at,
                    "token_expires_at": rec.token_expires_at,
                    "access_token_enc": self._cipher.encrypt(rec.access_token),
                    "refresh_token_enc": self._cipher.encrypt(rec.refresh_token)
                    if rec.refresh_token
                    else "",
                    "is_default": rec.is_default,
                    "defaults": rec.defaults.model_dump(),
                }
            )
        _write_json_file(self._accounts_path, serialized, mode=0o600)

    def _load_accounts_records(self) -> list[ConnectedAccountRecord]:
        records: list[ConnectedAccountRecord] = []
        for item in self._read_accounts_raw():
            if not isinstance(item, dict):
                continue
            access_enc = str(item.get("access_token_enc", ""))
            refresh_enc = str(item.get("refresh_token_enc", ""))
            access_token = self._cipher.decrypt(access_enc) if access_enc else ""
            refresh_token = self._cipher.decrypt(refresh_enc) if refresh_enc else ""
            defaults_raw = item.get("defaults")
            defaults = (
                ChannelDefaults.model_validate(defaults_raw)
                if isinstance(defaults_raw, dict)
                else ChannelDefaults()
            )
            records.append(
                ConnectedAccountRecord(
                    account_id=str(item["account_id"]),
                    platform=item.get("platform", "youtube"),
                    channel_id=str(item["channel_id"]),
                    channel_title=str(item["channel_title"]),
                    channel_handle=item.get("channel_handle"),
                    thumbnail_url=item.get("thumbnail_url"),
                    connected_at=float(item.get("connected_at", 0.0)),
                    token_expires_at=float(item.get("token_expires_at", 0.0)),
                    access_token=access_token,
                    refresh_token=refresh_token,
                    is_default=bool(item.get("is_default", False)),
                    defaults=defaults,
                )
            )
        return records

    def list_accounts(self) -> list[ConnectedAccountPublic]:
        with self._lock:
            return [rec.to_public() for rec in self._load_accounts_records()]

    def get_account_with_tokens(self, account_id: str) -> ConnectedAccountRecord | None:
        with self._lock:
            for rec in self._load_accounts_records():
                if rec.account_id == account_id:
                    return rec
            return None

    def get_default_account(
        self, platform: PlatformName = "youtube"
    ) -> ConnectedAccountRecord | None:
        with self._lock:
            candidates = [
                rec for rec in self._load_accounts_records() if rec.platform == platform
            ]
            if not candidates:
                return None
            for rec in candidates:
                if rec.is_default:
                    return rec
            return candidates[0]

    def upsert_account(
        self,
        *,
        platform: PlatformName,
        channel_id: str,
        channel_title: str,
        channel_handle: str | None,
        thumbnail_url: str | None,
        access_token: str,
        refresh_token: str,
        token_expires_at: float,
        is_default: bool | None = None,
    ) -> ConnectedAccountPublic:
        with self._lock:
            records = self._load_accounts_records()
            now = time.time()
            existing = next(
                (r for r in records if r.platform == platform and r.channel_id == channel_id),
                None,
            )

            if existing is not None:
                existing.channel_title = channel_title
                existing.channel_handle = channel_handle
                existing.thumbnail_url = thumbnail_url
                existing.access_token = access_token
                if refresh_token:
                    existing.refresh_token = refresh_token
                existing.token_expires_at = token_expires_at
                if is_default is True:
                    for rec in records:
                        if rec.platform == platform:
                            rec.is_default = rec.account_id == existing.account_id
                target = existing
            else:
                has_platform_default = any(
                    r.platform == platform and r.is_default for r in records
                )
                make_default = (
                    True if is_default is True else (not has_platform_default)
                )
                if make_default:
                    for rec in records:
                        if rec.platform == platform:
                            rec.is_default = False
                target = ConnectedAccountRecord(
                    account_id=uuid.uuid4().hex[:12],
                    platform=platform,
                    channel_id=channel_id,
                    channel_title=channel_title,
                    channel_handle=channel_handle,
                    thumbnail_url=thumbnail_url,
                    connected_at=now,
                    token_expires_at=token_expires_at,
                    access_token=access_token,
                    refresh_token=refresh_token,
                    is_default=make_default,
                    defaults=ChannelDefaults(),
                )
                records.append(target)

            self._write_accounts_raw(records)
            return target.to_public()

    def update_account(
        self,
        account_id: str,
        *,
        is_default: bool | None = None,
        defaults: ChannelDefaults | None = None,
        access_token: str | None = None,
        refresh_token: str | None = None,
        token_expires_at: float | None = None,
    ) -> ConnectedAccountPublic:
        with self._lock:
            records = self._load_accounts_records()
            target = next((r for r in records if r.account_id == account_id), None)
            if target is None:
                raise KeyError(f"Account '{account_id}' not found")

            if defaults is not None:
                target.defaults = defaults
            if access_token is not None:
                target.access_token = access_token
            if refresh_token is not None and refresh_token != "":
                target.refresh_token = refresh_token
            if token_expires_at is not None:
                target.token_expires_at = token_expires_at

            if is_default is True:
                for rec in records:
                    if rec.platform == target.platform:
                        rec.is_default = rec.account_id == target.account_id
            elif is_default is False and target.is_default:
                others = [
                    r for r in records if r.platform == target.platform and r.account_id != target.account_id
                ]
                if others:
                    target.is_default = False
                    others[0].is_default = True

            self._write_accounts_raw(records)
            return target.to_public()

    def delete_account(self, account_id: str) -> bool:
        with self._lock:
            records = self._load_accounts_records()
            target = next((r for r in records if r.account_id == account_id), None)
            if target is None:
                return False
            remaining = [r for r in records if r.account_id != account_id]
            if target.is_default:
                platform_remaining = [r for r in remaining if r.platform == target.platform]
                if platform_remaining:
                    platform_remaining[0].is_default = True
            self._write_accounts_raw(remaining)
            return True

    def _hydrate_uploads(self) -> None:
        if not self._uploads_path.is_file():
            return
        try:
            raw_list = json.loads(self._uploads_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return
        if not isinstance(raw_list, list):
            return

        changed = False
        now = time.time()
        for item in raw_list:
            if not isinstance(item, dict):
                continue
            try:
                job = PublishJobPublic.model_validate(item)
            except Exception:
                continue
            if job.status in ("queued", "uploading", "processing"):
                job = job.model_copy(
                    update={
                        "status": "error",
                        "error": "Interrupted by server restart",
                        "updated_at": now,
                    }
                )
                changed = True
            self._uploads[job.publish_id] = job

        if changed:
            self._persist_uploads()

        # Sweep orphaned staged files left over from interrupted runs
        if self.staging_dir.is_dir():
            for staged in self.staging_dir.iterdir():
                if staged.is_file():
                    staged.unlink(missing_ok=True)

    def _persist_uploads(self) -> None:
        ordered = sorted(
            self._uploads.values(),
            key=lambda j: (j.created_at, j.updated_at),
            reverse=True,
        )
        _write_json_file(
            self._uploads_path,
            [job.model_dump() for job in ordered],
        )

    def list_uploads(self) -> list[PublishJobPublic]:
        with self._lock:
            return sorted(
                self._uploads.values(),
                key=lambda j: (j.created_at, j.updated_at),
                reverse=True,
            )

    def get_upload(self, publish_id: str) -> PublishJobPublic | None:
        with self._lock:
            return self._uploads.get(publish_id)

    def upsert_upload(self, job: PublishJobPublic) -> PublishJobPublic:
        with self._lock:
            self._uploads[job.publish_id] = job
            self._persist_uploads()
            return job

    def _utc_today(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def _read_quota_map(self) -> dict[str, int]:
        if not self._quota_path.is_file():
            return {}
        try:
            raw = json.loads(self._quota_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return {str(k): int(v) for k, v in raw.items()}
        except (json.JSONDecodeError, ValueError, TypeError):
            pass
        return {}

    def record_quota(self, units: int) -> QuotaSummary:
        with self._lock:
            today = self._utc_today()
            quota_map = self._read_quota_map()
            current = quota_map.get(today, 0)
            quota_map[today] = current + max(0, int(units))
            _write_json_file(self._quota_path, quota_map)
            return self.get_quota_summary()

    def get_quota_summary(self) -> QuotaSummary:
        with self._lock:
            today = self._utc_today()
            used = self._read_quota_map().get(today, 0)
            remaining = max(0, DAILY_QUOTA_LIMIT - used)
            return QuotaSummary(
                date_utc=today,
                used_units=used,
                daily_limit=DAILY_QUOTA_LIMIT,
                remaining_units=remaining,
                estimated_uploads_left=remaining // QUOTA_VIDEO_UPLOAD,
            )
