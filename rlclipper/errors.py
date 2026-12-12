"""Erreurs attendues et leurs codes stables.

Source : spécifications techniques, « Gestion des erreurs et journalisation ».
Un code est affiché dans l'interface avec l'action à faire et sert de clé dans les tests.
Ne pas ajouter de code sans l'ajouter aussi au tableau des specs.
"""

from enum import StrEnum


class ErrorCode(StrEnum):
    REPLAY_PARSE = "E_REPLAY_PARSE"
    PLAYER_NOT_FOUND = "E_PLAYER_NOT_FOUND"
    NO_MOMENTS = "E_NO_MOMENTS"
    RL_NOT_RUNNING = "E_RL_NOT_RUNNING"
    STATSAPI_DISABLED = "E_STATSAPI_DISABLED"
    STATSAPI_LOST = "E_STATSAPI_LOST"
    REPLAY_LOAD = "E_REPLAY_LOAD"
    COMMAND_REFUSED = "E_COMMAND_REFUSED"
    OBS_UNREACHABLE = "E_OBS_UNREACHABLE"
    RECORD_FAILED = "E_RECORD_FAILED"
    DRIFT = "E_DRIFT"
    FOCUS_LOST = "E_FOCUS_LOST"
    DISK_FULL = "E_DISK_FULL"
    FFMPEG = "E_FFMPEG"
    AI_FALLBACK = "E_AI_FALLBACK"
    CANCELLED = "E_CANCELLED"
    INTERNAL = "E_INTERNAL"  # exception inattendue, trace dans le journal


class ClipperError(Exception):
    def __init__(
        self, code: ErrorCode, message: str, hint: str = "", retryable: bool = False
    ) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.hint = hint
        self.retryable = retryable

    def to_response(self) -> dict[str, dict[str, str]]:
        """Format des réponses d'erreur de l'API HTTP locale."""
        return {"error": {"code": self.code.value, "message": self.message, "hint": self.hint}}
