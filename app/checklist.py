import re
import uuid

NUMBERED = re.compile(r"^(\s*)(\d+)[.)]\s*(?:\[([ xX])\]\s*)?(.+?)\s*$")
NESTED = re.compile(r"^(\s{2,})(?:[-*•]\s*)?(?:\[([ xX])\]\s*)?(.+?)\s*$")


def _new_id():
    return uuid.uuid4().hex[:12]


def _done_from_mark(mark):
    return bool(mark and mark.strip().lower() == "x")


def _lookup_done(previous, text, level):
    if not previous:
        return False
    key = (level, text.strip().lower())
    for item in previous:
        if (item.get("level", 0), (item.get("text") or "").strip().lower()) == key:
            return bool(item.get("done"))
    for item in previous:
        if (item.get("text") or "").strip().lower() == text.strip().lower():
            return bool(item.get("done"))
    return False


def parse_checklist(description: str, previous=None) -> list:
    """Turn numbered description lines (1. / 2) into checklist items."""
    previous = previous or []
    items = []
    for raw in (description or "").splitlines():
        if not raw.strip():
            continue
        numbered = NUMBERED.match(raw)
        if numbered:
            indent, _num, mark, text = numbered.groups()
            level = 1 if len(indent) >= 2 else 0
            done = _done_from_mark(mark) or _lookup_done(previous, text, level)
            items.append({"id": _new_id(), "text": text.strip(), "done": done, "level": level})
            continue
        nested = NESTED.match(raw)
        if nested and items:
            _indent, mark, text = nested.groups()
            # Skip nested lines that are really top-level prose without markers
            if NUMBERED.match(raw.lstrip()):
                continue
            done = _done_from_mark(mark) or _lookup_done(previous, text, 1)
            items.append({"id": _new_id(), "text": text.strip(), "done": done, "level": 1})
    return items


def checklist_out(items) -> list:
    result = []
    for item in items or []:
        result.append(
            {
                "id": str(item.get("id") or _new_id()),
                "text": item.get("text") or "",
                "done": bool(item.get("done")),
                "level": int(item.get("level") or 0),
            }
        )
    return result


def toggle_checklist_item(items, item_id, done=None):
    next_items = checklist_out(items)
    found = False
    for item in next_items:
        if item["id"] == item_id:
            item["done"] = (not item["done"]) if done is None else bool(done)
            found = True
            break
    return next_items, found
