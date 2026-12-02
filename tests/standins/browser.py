"""The test stand-in for the cloud browser provider is local Chromium, which is also a real adapter for
running the agent on a laptop without Kernel."""

from quickly_ply.adapters.local_chromium import LocalChromium, LocalChromiumSession

__all__ = ["LocalChromium", "LocalChromiumSession"]
