from pathlib import Path

from npt.utils import project_root


def write_agent_instructions(project_path: str, fragments: list[str]) -> None:
    project = Path(project_path)
    project.mkdir(parents=True, exist_ok=True)
    output = project / "AGENTS.md"
    source = Path(project_root) / "files" / "agents"
    names = dict.fromkeys(["agents.md", *fragments])
    sections = [(source / name).read_text(encoding="utf-8").strip() for name in names]

    # Keep instructions supplied by a downloaded template or a custom file set.
    existing = next(
        (path for path in project.iterdir() if path.name.casefold() == "agents.md"),
        None,
    )
    if existing is not None:
        content = existing.read_text(encoding="utf-8-sig").strip()
        if content and content not in sections:
            sections.append(content)
        if existing.name != output.name:
            existing.rename(output)

    output.write_text("\n\n".join(sections) + "\n", encoding="utf-8")
