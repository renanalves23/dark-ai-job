from __future__ import annotations

from dataclasses import dataclass, field
import time
from typing import Literal

from pydantic import BaseModel, Field

PlatformName = Literal["youtube", "tiktok"]
PrivacyStatus = Literal["private", "unlisted", "public"]
UploadJobStatus = Literal[
    "queued",
    "uploading",
    "processing",
    "completed",
    "error",
    "cancelled",
]


class ChannelDefaults(BaseModel):
    privacy_status: PrivacyStatus = "private"
    category_id: str = "22"
    default_language: str = "pt-BR"
    made_for_kids: bool = False
    default_tags: list[str] = Field(default_factory=list)
    description_footer: str = ""
    auto_shorts_tag: bool = True


class ConnectedAccountPublic(BaseModel):
    account_id: str
    platform: PlatformName
    channel_id: str
    channel_title: str
    channel_handle: str | None = None
    thumbnail_url: str | None = None
    connected_at: float
    token_expires_at: float
    is_default: bool = False
    defaults: ChannelDefaults = Field(default_factory=ChannelDefaults)


class OAuthAppConfigPublic(BaseModel):
    platform: PlatformName
    client_id_masked: str
    has_client_secret: bool
    source: Literal["env", "platform", "unconfigured"]
    redirect_uri: str


class PublishJobPublic(BaseModel):
    publish_id: str
    platform: PlatformName
    account_id: str
    channel_title: str
    source_type: Literal["clip", "local_file"]
    source_job_id: str | None = None
    clip_name: str | None = None
    filename: str
    file_size_bytes: int
    title: str
    description: str = ""
    tags: list[str] = Field(default_factory=list)
    category_id: str = "22"
    privacy_status: PrivacyStatus = "private"
    publish_at: str | None = None
    made_for_kids: bool = False
    default_language: str = "pt-BR"
    include_subtitles: bool = False
    thumbnail_filename: str | None = None
    status: UploadJobStatus = "queued"
    bytes_uploaded: int = 0
    progress_percent: float = 0.0
    video_id: str | None = None
    video_url: str | None = None
    studio_url: str | None = None
    error: str | None = None
    quota_cost: int = 0
    created_at: float = Field(default_factory=time.time)
    updated_at: float = Field(default_factory=time.time)


class QuotaSummary(BaseModel):
    date_utc: str
    used_units: int
    daily_limit: int = 10000
    remaining_units: int
    estimated_uploads_left: int


@dataclass
class ConnectedAccountRecord:
    """Internal account record holding plaintext OAuth tokens in memory only."""

    account_id: str
    platform: PlatformName
    channel_id: str
    channel_title: str
    channel_handle: str | None
    thumbnail_url: str | None
    connected_at: float
    token_expires_at: float
    access_token: str
    refresh_token: str
    is_default: bool = False
    defaults: ChannelDefaults = field(default_factory=ChannelDefaults)

    def to_public(self) -> ConnectedAccountPublic:
        return ConnectedAccountPublic(
            account_id=self.account_id,
            platform=self.platform,
            channel_id=self.channel_id,
            channel_title=self.channel_title,
            channel_handle=self.channel_handle,
            thumbnail_url=self.thumbnail_url,
            connected_at=self.connected_at,
            token_expires_at=self.token_expires_at,
            is_default=self.is_default,
            defaults=self.defaults,
        )
