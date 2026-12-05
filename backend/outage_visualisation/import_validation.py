"""Read-only import checks and short-lived, version-bound import approvals."""
import traceback
from dataclasses import dataclass
from time import monotonic
from uuid import uuid4

from .excel import PlanError
from .model import Issue, Plan
from .myop import differences
from .svg_map import MapError, load_map
from .svg_structure import warnings as map_warnings
from .workspace import Workspace, safe_name

_STORED = "Geladener Plan"  # problems of the plan that is already there, found with a new map


def _against_new_map(issues: list[Issue]) -> list[Issue]:
    """The rows of the loaded plan that the map to be imported does not serve."""
    advice = ("Das Betriebsmittel in der neuen Karte mit derselben Kennung ergänzen – oder zuerst "
              "„Plan schließen“ und dann diese Karte laden.")
    return [issue.model_copy(update={
        "sheet": f"{_STORED} · {issue.sheet}",
        "message": issue.message.replace("in der geladenen Karte", "in der neuen Karte"),
        "fix": advice + (f" {issue.fix}" if issue.fix else "") if issue.severity == "error" else issue.fix,
    }) for issue in issues]


def _unexpected(error: Exception) -> Issue:
    return Issue(severity="error", sheet="Programm",
                 message=f"Unerwarteter Fehler beim Prüfen ({type(error).__name__}: {error}).",
                 fix="Das ist wahrscheinlich ein Fehler im Programm und nicht in deiner Datei. Bitte diese "
                     "Meldung zusammen mit der Datei weitergeben.")


def rejection(plan: Plan) -> str | None:
    """Why a plan that could be read is still not taken over."""
    errors = [i for i in plan.issues if i.severity == 'error']
    if errors:
        first = errors[0]
        place = f'{first.sheet}, Zeile {first.row}: ' if first.row else f'{first.sheet}: '
        return f'{len(errors)} Fehler im Datenabgleich. {place}{first.message}'
    if not plan.measures and not plan.projects:
        return 'Keine importierbaren Maßnahmen oder Projekte vorhanden.'
    return None


@dataclass
class PendingImport:
    kind: str
    data: bytes
    filename: str
    version: int
    expires: float


class ImportValidation:
    def __init__(self, workspace: Workspace):
        self.workspace = workspace
        self.pending: dict[str, PendingImport] = {}

    def check(self, kind: str, data: bytes, filename: str) -> dict:
        workspace = self.workspace
        with workspace.lock:
            self.pending = {k: v for k, v in self.pending.items() if v.expires > monotonic()}
            filename = safe_name(filename)
            checks, issues, summary = [], [], []
            def passed(label, detail):
                checks.append({'label': label, 'detail': detail, 'state': 'passed'})
            suffix = '.svg' if kind == 'map' else '.xlsx'
            try:
                if not filename.lower().endswith(suffix):
                    message = f"Erwartet wird eine {suffix}-Datei."
                    raise PlanError(message, [Issue(severity='error', sheet='Datei', message=message,
                                                    found=filename, expected=f'ein Dateiname mit der Endung {suffix}',
                                                    fix=f'Die {suffix}-Datei auswählen.')])
                passed('Datei empfangen', f'{filename} · {len(data):,} Bytes'.replace(',', '.'))
                if kind == 'map':
                    _, index = load_map(data)
                    passed('SVG und Netzstruktur', f'{index.schema_id} · Zeichnung lesbar')
                    summary = [f'{len(index.elements)} Betriebsmittel', index.title]
                    if workspace._plan_file.exists():
                        try:
                            issues = _against_new_map(workspace._read_stored_plan(index).issues)
                        except Exception as error:
                            if workspace.plan is not None:
                                message = f'Der geladene Plan passt nicht zu dieser Karte: {error}'
                                found = getattr(error, 'issues', None) or [
                                    Issue(severity='error', sheet='Massnahmen', message=message)]
                                raise PlanError(message, _against_new_map(found)) from error
                            issues = [Issue(severity='warning', sheet='Gespeicherter Plan', message=
                                            f'Nicht lesbar; er wird beim Übernehmen nach history verschoben: {error}')]
                    passed('Kennungen und Zuordnungen', f'{len(index.elements)} eindeutige Betriebsmittel geprüft')
                else:
                    plan, _ = workspace.prepare_plan(data, filename)
                    passed('Arbeitsmappe und Datentabelle', 'Spaltenstruktur und Export als Excel-Tabelle geprüft')
                    passed('Termine und MYOP-Historie', f'{len(plan.measures)} Maßnahmen · {len(plan.discussion_history)} Historieneinträge')
                    issues = plan.issues
                    summary = [f'{len(plan.measures)} Maßnahmen', f'{len(plan.projects)} Projekte']
                    if not plan.measures and not plan.projects:
                        issues = [*issues, Issue(severity='error', sheet='Massnahmen', message='Keine importierbaren Maßnahmen oder Projekte vorhanden.',
                                                 fix='Die übrigen Fehler beheben; sonst im Blatt Massnahmen ab Zeile 2 Einträge ergänzen.')]
                    issues = [*issues, *(Issue(severity='warning', sheet='MYOP-Abgleich', message=note)
                                         for note in differences(plan, workspace.plan))]
            except (MapError, PlanError) as error:
                checks.append({'label': 'Prüfung nicht bestanden', 'state': 'failed', 'detail': str(error)})
                issues = error.issues
            except Exception as error:  # whatever it is, the answer has to say it
                traceback.print_exc()
                failure = _unexpected(error)
                checks.append({'label': 'Prüfung nicht bestanden', 'state': 'failed', 'detail': failure.message})
                issues = [failure]
            if kind == 'map':
                try:
                    issues = [*issues, *map_warnings(data)]
                except Exception:  # advice only; it must not replace the result of the check
                    traceback.print_exc()
            errors = sum(i.severity == 'error' for i in issues)
            warnings = len(issues) - errors
            if not any(c['state'] == 'failed' for c in checks):
                checks.append({'label': 'Datenabgleich', 'state': 'failed' if errors else 'warning' if warnings else 'passed',
                               'detail': f'{errors} Fehler · {warnings} Hinweise' if issues else 'Alle Daten in Ordnung'})
            valid = errors == 0
            token = None
            if valid:
                while len(self.pending) >= 4:
                    self.pending.pop(next(iter(self.pending)))
                token = str(uuid4())
                self.pending[token] = PendingImport(kind, data, filename, workspace.version, monotonic() + 900)
            return {'id': token, 'kind': kind, 'filename': filename, 'valid': valid, 'errors': errors,
                    'warnings': warnings, 'checks': checks, 'issues': [i.model_dump() for i in issues], 'summary': summary}

    def apply(self, token: str) -> str:
        workspace = self.workspace
        with workspace.lock:
            item = self.pending.get(token)
            if item is None or item.expires < monotonic():
                raise ValueError('Die Prüfung ist abgelaufen. Bitte die Datei erneut prüfen.')
            if item.version != workspace.version:
                raise ValueError('Die geladenen Daten wurden inzwischen geändert. Bitte erneut prüfen.')
            if item.kind == 'map':
                workspace.set_map(item.data, item.filename)
            else:
                workspace.set_plan(item.data, item.filename)
            del self.pending[token]
            return item.kind
