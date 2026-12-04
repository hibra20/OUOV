"""Read-only import checks and short-lived, version-bound import approvals."""
from dataclasses import dataclass
from time import monotonic
from uuid import uuid4

from .excel import PlanError
from .model import Issue
from .svg_map import MapError, load_map
from .workspace import Workspace, safe_name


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
            try:
                expected = '.svg' if kind == 'map' else '.xlsx'
                if not filename.lower().endswith(expected):
                    raise ValueError(f"Erwartet wird eine {expected}-Datei.")
                passed('Datei empfangen', f'{filename} · {len(data):,} Bytes'.replace(',', '.'))
                if kind == 'map':
                    _, index = load_map(data)
                    passed('SVG und Netzstruktur', f'{index.schema_id} · Zeichnung lesbar')
                    summary = [f'{len(index.elements)} Betriebsmittel', index.title]
                    if workspace.plan is not None:
                        checked = workspace._read_stored_plan(index)
                        issues = checked.issues
                    passed('Kennungen und Zuordnungen', f'{len(index.elements)} eindeutige Betriebsmittel geprüft')
                else:
                    plan, _ = workspace.prepare_plan(data, filename)
                    passed('Arbeitsmappe und Datentabelle', 'Spaltenstruktur und Export als Excel-Tabelle geprüft')
                    passed('Termine und MYOP-Historie', f'{len(plan.measures)} Maßnahmen · {len(plan.discussion_history)} Historieneinträge')
                    issues = plan.issues
                    summary = [f'{len(plan.measures)} Maßnahmen', f'{len(plan.projects)} Projekte']
                    if not plan.measures and not plan.projects:
                        issues = [*issues, Issue(severity='error', sheet='Massnahmen', message='Keine importierbaren Maßnahmen oder Projekte vorhanden.')]
                errors = sum(i.severity == 'error' for i in issues)
                warnings = len(issues) - errors
                checks.append({'label': 'Datenabgleich', 'state': 'failed' if errors else 'warning' if warnings else 'passed',
                               'detail': f'{errors} Fehler · {warnings} Hinweise' if issues else 'Alle Daten in Ordnung'})
            except (ValueError, MapError, PlanError) as error:
                checks.append({'label': 'Prüfung nicht bestanden', 'state': 'failed', 'detail': str(error)})
                errors, warnings = 1, 0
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
