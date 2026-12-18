"""Read-only comparisons of reported or discussed plan states."""
from collections import defaultdict

from .model import Plan, planning_view


def compare(before: Plan, after: Plan, discussed: bool = True) -> dict:
    before, after = planning_view(before, discussed), planning_view(after, discussed)
    changes, notes = [], []

    def measure(m):
        return {"start": m.start.isoformat(), "end": m.end.isoformat() if m.end else None,
                "status": m.status, "type": m.type, "project": m.project_id, "operator": m.tso,
                "reason": m.reason, "responsible": m.responsible, "comment": m.comment,
                "element_ids": sorted({t.element_id for t in m.targets})}

    def project(p):
        return {"name": p.name, "color": p.color, "status": p.status,
                "start": p.start.isoformat() if p.start else None, "end": p.end.isoformat() if p.end else None,
                "element_ids": sorted(set(p.element_ids))}

    def emit(kind, identifier, old, new, key):
        fields = [k for k in (old or new) if old is None or new is None or old[k] != new[k]]
        if not fields:
            return
        changes.append({"key": key, "kind": kind, "id": identifier,
                        "change": "added" if old is None else "removed" if new is None else "changed",
                        "fields": fields, "before": old, "after": new,
                        "element_ids": sorted(set((old or {}).get("element_ids", [])) | set((new or {}).get("element_ids", [])))})

    previous = {m.fs_id: m for m in before.measures}
    current = {m.fs_id: m for m in after.measures}
    for key in previous.keys() & current.keys():
        emit("measure", current[key].id, measure(previous[key]), measure(current[key]), "m:" + key)
    old_ids, new_ids = defaultdict(list), defaultdict(list)
    for key in previous.keys() - current.keys():
        old_ids[previous[key].id].append(previous[key])
    for key in current.keys() - previous.keys():
        new_ids[current[key].id].append(current[key])
    for identifier in old_ids.keys() | new_ids.keys():
        old, new = old_ids[identifier], new_ids[identifier]
        if len(old) == len(new) == 1:
            emit("measure", identifier, measure(old[0]), measure(new[0]), "m:" + new[0].fs_id)
        else:
            if old and new:
                notes.append(f"{identifier}: several periods have different FS IDs; shown as removed and added rather than guessing a match.")
            for m in old:
                emit("measure", identifier, measure(m), None, "removed:" + m.fs_id)
            for m in new:
                emit("measure", identifier, None, measure(m), "added:" + m.fs_id)
    old_projects, new_projects = {p.id: p for p in before.projects}, {p.id: p for p in after.projects}
    for identifier in old_projects.keys() | new_projects.keys():
        emit("project", identifier, project(old_projects[identifier]) if identifier in old_projects else None,
             project(new_projects[identifier]) if identifier in new_projects else None, "p:" + identifier)
    changes.sort(key=lambda c: (c["id"], c["key"]))
    return {"before": before.filename, "after": after.filename, "planning_state": "myop" if discussed else "original",
            "changes": changes, "notes": notes, "issues": [i.model_dump() for i in before.issues]}
