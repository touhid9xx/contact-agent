"""File template renderer (templates/en only for v1).

Email files start with a `Subject:` line; SMS files are body-only.
Substitution uses string.Template.safe_substitute with the caller's context.
"""

from pathlib import Path
from string import Template

from backend.domain.value_objects import Channel

_REMINDER_TEMPLATES = frozenset({"T-60", "T-30", "T-14"})


class FileTemplateRenderer:
    def __init__(self, base_dir: str | Path) -> None:
        self._base_dir = Path(base_dir)

    def render(self, template: str, channel: Channel, context: dict[str, str]) -> tuple[str, str]:
        stem = "reminder" if template in _REMINDER_TEMPLATES else "escalation"
        path = self._base_dir / f"{stem}_{channel.value}.txt"
        text = path.read_text(encoding="utf-8")
        subject = ""
        body = text
        if channel is Channel.EMAIL and text.startswith("Subject:"):
            first_line, _, rest = text.partition("\n")
            subject = first_line.removeprefix("Subject:").strip()
            body = rest.strip("\n")
        return (
            Template(subject).safe_substitute(context),
            Template(body).safe_substitute(context),
        )
