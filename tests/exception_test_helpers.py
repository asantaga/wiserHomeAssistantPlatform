"""Lightweight HA exception metadata for tests without a running HA instance."""


class HomeAssistantError(RuntimeError):
    def __init__(self, message=None, *, translation_domain=None,
                 translation_key=None, translation_placeholders=None):
        super().__init__(message or translation_key or "")
        self.translation_domain = translation_domain
        self.translation_key = translation_key
        self.translation_placeholders = translation_placeholders
