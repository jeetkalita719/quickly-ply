"""Configuration: builds the real adapters from environment variables.

Every secret and every provider choice comes from the environment, so moving to another cloud browser or LLM is
a configuration change. Each provider lists the variables it needs, and all missing ones are reported together.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from quickly_ply.adapters.clock import SystemClock
from quickly_ply.adapters.files import FolderFileStore
from quickly_ply.adapters.http_links import HttpLinkResolver
from quickly_ply.adapters.telegram import TelegramChat
from quickly_ply.ports import LLM, BrowserProvider, ChatTransport, Clock, FileStore, LinkResolver

DEFAULT_LLM_MODEL = "gpt-5.4-mini"


class ConfigError(Exception):
    """A required setting is missing or invalid."""


@dataclass(frozen=True)
class _Provider[T]:
    needs: tuple[str, ...]
    build: Callable[[Mapping[str, str]], T]


def _kernel(env: Mapping[str, str]) -> BrowserProvider:
    from kernel import Kernel

    from quickly_ply.adapters.kernel import KernelBrowser

    return KernelBrowser(Kernel(api_key=env["KERNEL_API_KEY"]))


def _local_chromium(env: Mapping[str, str]) -> BrowserProvider:
    from quickly_ply.adapters.local_chromium import LocalChromium, PortalSessionStore

    try:
        store = PortalSessionStore(_data_dir(env) / "portal-sessions", env["PORTAL_SESSION_KEY"])
    except ValueError:
        raise ConfigError("PORTAL_SESSION_KEY must be a Fernet key; .env.example shows how to make one") from None
    return LocalChromium(store)


def _drive(env: Mapping[str, str]) -> FileStore:
    from quickly_ply.adapters.drive import DriveFileStore

    return DriveFileStore(client_id=env["GOOGLE_CLIENT_ID"], client_secret=env["GOOGLE_CLIENT_SECRET"],
                          refresh_token=env["GOOGLE_REFRESH_TOKEN"], folder_id=env["GOOGLE_DRIVE_FOLDER_ID"])


def _folder(env: Mapping[str, str]) -> FileStore:
    return FolderFileStore(_data_dir(env) / "files")


def _openai(env: Mapping[str, str]) -> LLM:
    from openai import OpenAI

    from quickly_ply.adapters.openai_llm import OpenAILLM

    return OpenAILLM(OpenAI(api_key=env["OPENAI_API_KEY"]), env.get("LLM_MODEL") or DEFAULT_LLM_MODEL)


# A new provider is one adapter plus one line here; choosing it is then a change of BROWSER_PROVIDER or LLM_PROVIDER.
BROWSER_PROVIDERS: dict[str, _Provider[BrowserProvider]] = {
    "kernel": _Provider(("KERNEL_API_KEY",), _kernel),
    # Laptop only: the deployed image has no Chromium. Kernel encrypts the Portal Sessions it holds itself; this keeps
    # them in DATA_DIR, encrypted with the key.
    "local": _Provider(("PORTAL_SESSION_KEY",), _local_chromium),
}
LLM_PROVIDERS: dict[str, _Provider[LLM]] = {
    "openai": _Provider(("OPENAI_API_KEY",), _openai),
}
FILE_STORES: dict[str, _Provider[FileStore]] = {
    "drive": _Provider(("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REFRESH_TOKEN", "GOOGLE_DRIVE_FOLDER_ID"),
                       _drive),
    # Laptop only: share links open only on the machine itself, and the nightly backup stays on the same disk.
    "folder": _Provider((), _folder),
}


@dataclass(frozen=True)
class Config:
    data_dir: Path
    profile_file: Path
    allowed_user_id: int
    chat: ChatTransport
    browser: BrowserProvider
    links: LinkResolver
    llm: LLM
    files: FileStore
    clock: Clock
    description: str


def load_config(env: Mapping[str, str]) -> Config:
    browser_name, browser = _choose("BROWSER_PROVIDER", "kernel", BROWSER_PROVIDERS, env)
    llm_name, llm = _choose("LLM_PROVIDER", "openai", LLM_PROVIDERS, env)
    files_name, files = _choose("FILE_STORE", "drive", FILE_STORES, env)
    needed = ("TELEGRAM_BOT_TOKEN", "TELEGRAM_USER_ID", *browser.needs, *llm.needs, *files.needs)
    if missing := [name for name in needed if not env.get(name)]:
        raise ConfigError(f"missing environment variables: {', '.join(missing)}")
    try:
        user_id = int(env["TELEGRAM_USER_ID"])
    except ValueError:
        raise ConfigError("TELEGRAM_USER_ID must be a number (your numeric Telegram user ID)") from None

    data_dir = _data_dir(env)
    data_dir.mkdir(parents=True, exist_ok=True)
    return Config(
        data_dir=data_dir,
        profile_file=Path(env.get("PROFILE_FILE") or data_dir / "profile.json"),
        allowed_user_id=user_id,
        chat=TelegramChat(env["TELEGRAM_BOT_TOKEN"], allowed_user_id=user_id),
        browser=browser.build(env),
        links=HttpLinkResolver(),
        llm=llm.build(env),
        files=files.build(env),
        clock=SystemClock(),
        description=f"browser {browser_name}, LLM {llm_name}, files in {files_name}, data in {data_dir}",
    )


def _data_dir(env: Mapping[str, str]) -> Path:
    return Path(env.get("DATA_DIR") or "data")


def _choose[T](setting: str, default: str, providers: dict[str, _Provider[T]],
               env: Mapping[str, str]) -> tuple[str, _Provider[T]]:
    name = env.get(setting) or default
    if name not in providers:
        raise ConfigError(f"{setting}={name!r} is not one of: {', '.join(providers)}")
    return name, providers[name]
