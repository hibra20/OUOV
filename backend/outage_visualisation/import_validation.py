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

_STORED = "Loaded plan"  # problems of the plan that is already there, found with a new map


def _against_new_map(issues: list[Issue]) -> list[Issue]:
    """The rows of the loaded plan that the map to be imported does not serve."""
    advice = ("Add the equipment to the new map with the same code, or first choose “Close plan” "
              "and then load this map.")
    return [issue.model_copy(update={
        "sheet": f"{_STORED} · {issue.sheet}",
        "message": issue.message.replace("in the loaded map", "in the new map"),
        "fix": advice + (f" {issue.fix}" if issue.fix else "") if issue.severity == "error" else issue.fix,
    }) for issue in issues]


def _unexpected(error: Exception) -> Issue:
    return Issue(severity="error", sheet="Program",
                 message=f"Unexpected error while checking ({type(error).__name__}: {error}).",
                 fix="This is probably a fault in the program, not in your file. Please pass this message on "
                     "together with the file.")


def rejection(plan: Plan) -> str | None:
    """Why a plan that could be read is still not taken over."""
    errors = [i for i in plan.issues if i.severity == 'error']
    if errors:
        first = errors[0]
        place = f'{first.sheet}, row {first.row}: ' if first.row else f'{first.sheet}: '
        return f'Errors in the data check: {len(errors)}. {place}{first.message}'
    if not plan.measures and not plan.projects:
        return 'There are no measures or projects that can be imported.'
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
                    message = f"A {suffix} file is expected."
                    raise PlanError(message, [Issue(severity='error', sheet='File', message=message,
                                                    found=filename, expected=f'a file name ending in {suffix}',
                                                    fix=f'Choose the {suffix} file.')])
                passed('File received', f'{filename} · {len(data):,} bytes')
                if kind == 'map':
                    _, index = load_map(data)
                    passed('SVG and network structure', f'{index.schema_id} · drawing readable')
                    summary = [f'{len(index.elements)} equipment items', index.title]
                    if workspace._plan_file.exists():
                        try:
                            issues = _against_new_map(workspace._read_stored_plan(index).issues)
                        except Exception as error:
                            if workspace.plan is not None:
                                message = f'The loaded plan does not match this map: {error}'
                                found = getattr(error, 'issues', None) or [
                                    Issue(severity='error', sheet='Measures', message=message)]
                                raise PlanError(message, _against_new_map(found)) from error
                            issues = [Issue(severity='warning', sheet='Saved plan', message=
                                            f'Not readable; applying moves it to history: {error}')]
                    passed('Codes and assignments', f'{len(index.elements)} unique equipment items checked')
                else:
                    plan, _ = workspace.prepare_plan(data, filename)
                    passed('Workbook and data table', 'Column layout and export as an Excel table checked')
                    passed('Dates and MYOP history', f'{len(plan.measures)} measures · {len(plan.discussion_history)} history entries')
                    issues = plan.issues
                    summary = [f'{len(plan.measures)} measures', f'{len(plan.projects)} projects']
                    if not plan.measures and not plan.projects:
                        issues = [*issues, Issue(severity='error', sheet='Measures', message='There are no measures or projects that can be imported.',
                                                 fix='Fix the other errors; otherwise add entries to the Measures sheet from row 2.')]
                    issues = [*issues, *(Issue(severity='warning', sheet='MYOP comparison', message=note)
                                         for note in differences(plan, workspace.plan))]
            except (MapError, PlanError) as error:
                checks.append({'label': 'Check failed', 'state': 'failed', 'detail': str(error)})
                issues = error.issues
            except Exception as error:  # whatever it is, the answer has to say it
                traceback.print_exc()
                failure = _unexpected(error)
                checks.append({'label': 'Check failed', 'state': 'failed', 'detail': failure.message})
                issues = [failure]
            if kind == 'map':
                try:
                    issues = [*issues, *map_warnings(data)]
                except Exception:  # advice only; it must not replace the result of the check
                    traceback.print_exc()
            errors = sum(i.severity == 'error' for i in issues)
            warnings = len(issues) - errors
            if not any(c['state'] == 'failed' for c in checks):
                checks.append({'label': 'Data check', 'state': 'failed' if errors else 'warning' if warnings else 'passed',
                               'detail': f'Errors: {errors} · Notes: {warnings}' if issues else 'All data in order'})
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
                raise ValueError('The check has expired. Please check the file again.')
            if item.version != workspace.version:
                raise ValueError('The loaded data has changed in the meantime. Please check again.')
            if item.kind == 'map':
                workspace.set_map(item.data, item.filename)
            else:
                workspace.set_plan(item.data, item.filename)
            del self.pending[token]
            return item.kind
