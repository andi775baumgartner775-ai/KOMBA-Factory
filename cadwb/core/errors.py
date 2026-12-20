"""Einheitliche Fehlerobjekte und Exitcodes für Kern, Dienst und CLI."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# Exitcodes laut Bauplan 6.1
EXIT_OK = 0
EXIT_INPUT = 2
EXIT_CONFLICT = 3
EXIT_GEOMETRY = 4
EXIT_CHECK = 5
EXIT_RUNTIME = 6

_CODE_CLASS = {
    # Eingabe
    "JSON_INVALID": EXIT_INPUT,
    "DUPLICATE_KEY": EXIT_INPUT,
    "SCHEMA_INVALID": EXIT_INPUT,
    "SCHEMA_VERSION_UNSUPPORTED": EXIT_INPUT,
    "INPUT_TOO_LARGE": EXIT_INPUT,
    "REF_MISSING": EXIT_INPUT,
    "REF_CYCLE": EXIT_INPUT,
    "DIV_ZERO": EXIT_INPUT,
    "NOT_FINITE": EXIT_INPUT,
    "EXPR_TOO_DEEP": EXIT_INPUT,
    "OUT_OF_RANGE": EXIT_INPUT,
    "NOT_POSITIVE": EXIT_INPUT,
    "LOCKED": EXIT_INPUT,
    "FORBIDDEN_FOR_AGENT": EXIT_INPUT,
    "ID_EXISTS": EXIT_INPUT,
    "NOT_FOUND": EXIT_INPUT,
    "HAS_DEPENDENTS": EXIT_INPUT,
    "READ_ONLY": EXIT_INPUT,
    "INVALID_PATH": EXIT_INPUT,
    "NO_PROJECT": EXIT_INPUT,
    "PROPOSAL_INVALID": EXIT_INPUT,
    "PROFILE_MISSING": EXIT_INPUT,
    "PROFILE_INVALID": EXIT_INPUT,
    "ENGINE_VERSION": EXIT_INPUT,
    "SKETCH_INVALID": EXIT_INPUT,
    # Fertigungsstand
    "PROFILE_CHANGED": EXIT_CONFLICT,
    "STALE": EXIT_CONFLICT,
    # Konflikt
    "REVISION_CONFLICT": EXIT_CONFLICT,
    "LOCK_BUSY": EXIT_CONFLICT,
    "TARGET_EXISTS": EXIT_CONFLICT,
    "PROPOSAL_CHANGED": EXIT_CONFLICT,
    # Geometrie
    "REFERENCE_UNRESOLVED": EXIT_GEOMETRY,
    "GEOMETRY_INVALID": EXIT_GEOMETRY,
    "GEOMETRY_ERROR": EXIT_GEOMETRY,
    "FIT_FACE_CHANGED": EXIT_GEOMETRY,
    "SKETCH_CONFLICT": EXIT_GEOMETRY,
    "SKETCH_PROFILE": EXIT_GEOMETRY,
    # Prüfung
    "REQUIREMENT_VIOLATED": EXIT_CHECK,
    "CHECK_FAILED": EXIT_CHECK,
    # Laufzeit
    "WORKER_TIMEOUT": EXIT_RUNTIME,
    "WORKER_CRASHED": EXIT_RUNTIME,
    "WRITE_FAILED": EXIT_RUNTIME,
    "SERVICE_UNAVAILABLE": EXIT_RUNTIME,
    "INTERNAL": EXIT_RUNTIME,
    "SUPERSEDED": EXIT_RUNTIME,
    "ENGINE_MISSING": EXIT_RUNTIME,
    "SLICE_FAILED": EXIT_RUNTIME,
    "TIMEOUT": EXIT_RUNTIME,
    "CANCELLED": EXIT_RUNTIME,
}


def exit_code_for(code: str) -> int:
    return _CODE_CLASS.get(code, EXIT_RUNTIME)


@dataclass
class Issue:
    code: str
    message: str
    path: str = ""
    ids: list[str] = field(default_factory=list)
    hint: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"code": self.code, "path": self.path, "message": self.message}
        if self.ids:
            d["ids"] = list(self.ids)
        if self.hint:
            d["hint"] = self.hint
        return d


class CadError(Exception):
    """Fehler mit einem oder mehreren Issues. Wird nie still ersetzt."""

    def __init__(self, code: str, message: str, path: str = "", ids: list[str] | None = None,
                 hint: str | None = None, issues: list[Issue] | None = None):
        super().__init__(message)
        if issues:
            self.issues = issues
        else:
            self.issues = [Issue(code, message, path, list(ids or []), hint)]

    @property
    def code(self) -> str:
        return self.issues[0].code

    def to_list(self) -> list[dict[str, Any]]:
        return [i.to_dict() for i in self.issues]

    @staticmethod
    def many(issues: list[Issue]) -> "CadError":
        return CadError(issues[0].code, issues[0].message, issues=issues)

    @staticmethod
    def from_dicts(errors: list[dict[str, Any]]) -> "CadError":
        return CadError.many([Issue(e.get("code", "INTERNAL"), e.get("message", ""), e.get("path", ""),
                                    list(e.get("ids", [])), e.get("hint")) for e in errors])


def exit_code_for_errors(errors: list[dict[str, Any]]) -> int:
    if not errors:
        return EXIT_OK
    return min(exit_code_for(e.get("code", "INTERNAL")) for e in errors)
