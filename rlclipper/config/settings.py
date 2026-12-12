"""Chargement et validation de config.toml (pydantic-settings) et de scoring.yaml.

Specs : « Formats de fichiers et configuration ». Valeurs par défaut : config.example.toml.
Le mot de passe OBS est un `SecretStr` : il n'apparaît ni dans `repr`, ni dans les journaux.
"""

from __future__ import annotations

import os
import re
import tomllib
from pathlib import Path
from typing import Literal, get_args

import tomli_w
import yaml
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError, model_validator
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

DEFAULT_SCORING = Path(__file__).parent / "defaults" / "scoring.yaml"

# Types de moments du barème. Doit rester égal à scoring.models.MomentKind (vérifié par un test) :
# config est sous scoring dans le tableau des dépendances, il ne l'importe pas.
KindName = Literal["goal", "save", "assist", "demo", "aerial", "shot_saved"]

_ENV_VAR = re.compile(r"%([A-Za-z_][A-Za-z0-9_]*)%")


class ConfigError(ValueError):
    """Fichier de configuration illisible ou invalide (message en français, chemin inclus)."""


def expand_path(value: str) -> Path:
    """Remplace les variables Windows `%NOM%` (et `~`) ; une variable absente reste telle quelle."""
    expanded = _ENV_VAR.sub(lambda m: os.environ.get(m.group(1), m.group(0)), value)
    return Path(expanded).expanduser()


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GeneralSettings(_Section):
    demos_dir: str = "%USERPROFILE%\\Documents\\My Games\\Rocket League\\TAGame\\Demos"
    output_dir: str = "%USERPROFILE%\\Videos\\RLClipper"
    tracked_player: str = ""  # pseudo du joueur suivi (F4)
    port: int = Field(default=8765, ge=1024, le=65535)
    rush_retention_days: int = Field(default=7, ge=1)

    @property
    def demos_path(self) -> Path:
        return expand_path(self.demos_dir)

    @property
    def output_path(self) -> Path:
        return expand_path(self.output_dir)


class ParserSettings(_Section):
    engine: Literal["subtr-actor", "rrrocket"] = "subtr-actor"
    rrrocket_path: str = ""


class StatsApiSettings(_Section):
    url: str = "ws://127.0.0.1:49124"
    connect_timeout_s: float = Field(default=5, gt=0)
    command_confirm_timeout_s: float = Field(default=3, gt=0)


class CaptureSettings(_Section):
    recorder: Literal["ffmpeg", "obs"] = "ffmpeg"  # décision du 12/12/2026 : ffmpeg par défaut
    pre_roll_s: float = Field(default=1.0, ge=0)
    countdown_s: float = Field(default=5, ge=0)
    max_drift_s: float = Field(default=0.5, gt=0)
    retries_per_shot: int = Field(default=1, ge=0)


class ObsSettings(_Section):
    url: str = "ws://127.0.0.1:4455"
    password: SecretStr = SecretStr("")  # jamais journalisé
    profile: str = "RL Clipper"


class FfmpegSettings(_Section):
    grab: Literal["ddagrab", "gdigrab"] = "ddagrab"
    encoder: Literal["auto", "h264_nvenc", "hevc_amf", "h264_qsv", "libx264"] = "auto"


class EditSettingsDefaults(_Section):
    fps: int = Field(default=60, gt=0)
    style: Literal["clean", "hype"] = "clean"
    framing: Literal["blur", "follow_ball"] = "blur"
    target_s: float = Field(default=45, ge=30, le=60)  # clip de 30 à 60 s
    music_db: float = 0
    game_audio_db: float = -12
    loudness_lufs: float = -14


class AiSettings(_Section):
    mode: Literal["rules", "claude_code"] = "rules"
    claude_bin: str = "claude"
    timeout_s: float = Field(default=60, gt=0)


class Settings(BaseSettings):
    """Contenu de config.toml. Seules les valeurs du fichier comptent (pas de variables d'env)."""

    model_config = SettingsConfigDict(extra="forbid")

    general: GeneralSettings = GeneralSettings()
    parser: ParserSettings = ParserSettings()
    statsapi: StatsApiSettings = StatsApiSettings()
    capture: CaptureSettings = CaptureSettings()
    obs: ObsSettings = ObsSettings()
    ffmpeg: FfmpegSettings = FfmpegSettings()
    edit: EditSettingsDefaults = EditSettingsDefaults()
    ai: AiSettings = AiSettings()

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (init_settings,)


def find_config(workspace: Path, cwd: Path | None = None) -> Path:
    """config.toml du dossier courant (développement) s'il existe, sinon celui du workspace."""
    local = (cwd or Path.cwd()) / "config.toml"
    return local if local.is_file() else workspace / "config.toml"


def load_settings(path: Path) -> Settings:
    """Lit config.toml ; fichier absent = valeurs par défaut."""
    if not path.is_file():
        return Settings()
    try:
        data = tomllib.loads(path.read_text("utf-8"))
        return Settings(**data)
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path} : TOML invalide ({e})") from e
    except ValidationError as e:
        raise ConfigError(f"{path} : réglages invalides\n{_errors(e)}") from e


def settings_to_toml(settings: Settings) -> str:
    data = settings.model_dump(mode="python")
    data["obs"]["password"] = settings.obs.password.get_secret_value()
    return tomli_w.dumps(data)


def save_settings(settings: Settings, path: Path) -> None:
    """Écrit config.toml de façon atomique (.tmp puis os.replace)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(settings_to_toml(settings), "utf-8")
    os.replace(tmp, path)


# --- scoring.yaml ---------------------------------------------------------------------------


class Window(_Section):
    before: float = Field(ge=0)
    after: float = Field(ge=0)
    anchor: Literal["goal", "chain"] | None = None


class Bonus(_Section):
    """Un bonus s'applique si `when` est vrai, ou `per` fois (nombre lu dans le contexte)."""

    points: int
    when: str | None = None
    per: str | None = None

    @model_validator(mode="after")
    def _when_xor_per(self) -> Bonus:
        if (self.when is None) == (self.per is None):
            raise ValueError("un bonus a soit `when`, soit `per`, pas les deux ni aucun")
        return self


class KindRules(_Section):
    base: int = Field(ge=0)
    window: Window
    bonus: dict[str, Bonus] = {}


class Selection(_Section):
    min_moments: int = Field(ge=1)
    max_moments: int = Field(ge=1)
    max_total_s: float = Field(gt=0)

    @model_validator(mode="after")
    def _min_le_max(self) -> Selection:
        if self.min_moments > self.max_moments:
            raise ValueError("min_moments doit être <= max_moments")
        return self


class ScoringRules(_Section):
    version: Literal[1]
    max_score: int = Field(gt=0)
    kinds: dict[KindName, KindRules]
    selection: Selection

    @model_validator(mode="after")
    def _all_kinds(self) -> ScoringRules:
        missing = set(get_args(KindName)) - set(self.kinds)
        if missing:
            raise ValueError(f"types de moments sans barème : {sorted(missing)}")
        return self


def load_scoring(path: Path | None = None) -> ScoringRules:
    """Lit scoring.yaml (le barème par défaut si `path` est None)."""
    path = path or DEFAULT_SCORING
    try:
        data = yaml.safe_load(path.read_text("utf-8"))
        return ScoringRules.model_validate(data)
    except yaml.YAMLError as e:
        raise ConfigError(f"{path} : YAML invalide ({e})") from e
    except ValidationError as e:
        raise ConfigError(f"{path} : barème invalide\n{_errors(e)}") from e


def install_default_scoring(dest: Path) -> Path:
    """Copie le barème par défaut au premier lancement ; ne remplace jamais un fichier existant."""
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".tmp")
        tmp.write_bytes(DEFAULT_SCORING.read_bytes())
        os.replace(tmp, dest)
    return dest


def _errors(e: ValidationError) -> str:
    return "\n".join(
        f"  - {'.'.join(str(p) for p in err['loc'])} : {err['msg']}" for err in e.errors()
    )
