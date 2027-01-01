# 模块职责：Skill 库业务：内置种子、CRUD、文件附件、Task 引用、执行期解析与 Prompt 组装。
# 事实源：内置 Skill 的文案只定义在 registry.SKILLS，这里只负责落库与回退。

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.file.models import File
from app.modules.skill import registry as builtin_registry
from app.modules.skill.models import Skill, SkillFile, TaskSkill
from app.modules.task.models import Task
from app.shared.exceptions import ConflictError, NotFoundError

BUILTIN_IDS: dict[str, uuid.UUID] = {
    "skill_design": uuid.UUID("33333333-3333-4333-8333-333333333333"),
    "doc_coauthoring": uuid.UUID("44444444-4444-4444-8444-444444444444"),
    "internal_comms": uuid.UUID("55555555-5555-4555-8555-555555555555"),
    "extract_wisdom": uuid.UUID("66666666-6666-4666-8666-666666666666"),
    "analyze_paper": uuid.UUID("77777777-7777-4777-8777-777777777777"),
    "compare_and_contrast": uuid.UUID("88888888-8888-4888-8888-888888888888"),
    "meeting_minutes": uuid.UUID("99999999-9999-4999-8999-999999999999"),
}

# 已下线的早期 MVP 简陋内置 Skill；仅清理未挂载用户附件的内置副本。
_RETIRED_BUILTIN_CODES: frozenset[str] = frozenset(
    {"multi_doc_analysis", "content_summary"}
)

# 内置 Skill 的唯一事实源是 registry.SKILLS（含 instruction/system_prompt）。
# 这里只转成「入库种子」需要的字段顺序，避免同一段文案写两处而漂移。
# 键必须与 BUILTIN_IDS、registry.SKILLS 保持一致。
BUILTIN_DEFINITIONS: dict[str, tuple[str, str, str, str]] = {
    code: (
        definition.name,
        definition.description,
        definition.instruction,
        definition.system_prompt,
    )
    for code, definition in builtin_registry.SKILLS.items()
}

PROMPT_BASE = """## 任务
{title}

{description}

## 资料
{context}"""


@dataclass(frozen=True)
class ResolvedSkill:
    id: str
    name: str
    system_prompt: str
    instruction: str
    output_type: str


def ensure_builtin_skills(session: Session) -> int:
    """Seed any missing builtin skills and retire legacy MVP placeholders.

    Idempotent; never overwrites user edits or skills with user-attached files.
    """
    changed = False
    retired = list(
        session.scalars(
            select(Skill).where(
                Skill.is_builtin.is_(True),
                Skill.code.in_(_RETIRED_BUILTIN_CODES),
            )
        )
    )
    for legacy in retired:
        has_assets = (
            session.scalars(
                select(SkillFile.file_id).where(SkillFile.skill_id == legacy.id).limit(1)
            ).first()
            is not None
        )
        if has_assets:
            continue
        for link in session.scalars(
            select(TaskSkill).where(TaskSkill.skill_id == legacy.id)
        ):
            session.delete(link)
        session.flush()
        session.delete(legacy)
        changed = True
    if changed:
        session.flush()

    existing_codes = {
        code
        for code in session.scalars(select(Skill.code).where(Skill.code.is_not(None)))
    }
    existing_names = set(session.scalars(select(Skill.name)))
    created = 0
    for code, (name, description, instruction, system_prompt) in (
        BUILTIN_DEFINITIONS.items()
    ):
        if code in existing_codes or name in existing_names:
            continue
        session.add(
            Skill(
                id=BUILTIN_IDS[code],
                code=code,
                name=name,
                description=description,
                system_prompt=system_prompt,
                instruction=instruction,
                output_type="text/markdown",
                is_builtin=True,
            )
        )
        created += 1
    if created or changed:
        session.commit()
    return created


def _to_resolved(skill: Skill) -> ResolvedSkill:
    return ResolvedSkill(
        id=str(skill.id),
        name=skill.name,
        system_prompt=skill.system_prompt,
        instruction=skill.instruction,
        output_type=skill.output_type,
    )


def list_skills(session: Session) -> list[Skill]:
    return list(
        session.scalars(
            select(Skill).order_by(Skill.is_builtin.desc(), Skill.created_at)
        )
    )


def _find_by_id_or_code(session: Session, skill_id: str) -> Skill | None:
    try:
        parsed = uuid.UUID(skill_id)
    except (ValueError, AttributeError):
        parsed = None
    if parsed is not None:
        skill = session.get(Skill, parsed)
        if skill is not None:
            return skill
    return session.scalars(select(Skill).where(Skill.code == skill_id)).first()


def get_skill(session: Session, skill_id: str) -> Skill:
    skill = _find_by_id_or_code(session, skill_id)
    if skill is None:
        raise NotFoundError("Skill 不存在", details={"skill_id": skill_id})
    return skill


def _builtin_resolved(code: str) -> ResolvedSkill:
    """运行期回退：只在 DB 尚无对应内置 Skill 时使用 registry 定义。"""
    definition = builtin_registry.SKILLS.get(code)
    if definition is None:
        raise NotFoundError("Skill 不存在", details={"skill_id": code})
    return ResolvedSkill(
        id=definition.id,
        name=definition.name,
        system_prompt=definition.system_prompt,
        instruction=definition.instruction,
        output_type=definition.output_type,
    )


def resolve_skill(session: Session, skill_id: str | None) -> ResolvedSkill:
    """Resolve a skill; fall back to library default / builtin."""
    if skill_id:
        try:
            return _to_resolved(get_skill(session, skill_id))
        except NotFoundError:
            return _builtin_resolved(skill_id)
    skill = session.scalars(
        select(Skill).order_by(Skill.is_builtin.desc(), Skill.created_at)
    ).first()
    if skill is not None:
        return _to_resolved(skill)
    return _builtin_resolved(builtin_registry.DEFAULT_SKILL_ID)


def render_messages(
    skill: ResolvedSkill, task: Task, context_text: str
) -> list[dict[str, str]]:
    description = task.description.strip() if task.description else "（无额外说明）"
    user_content = PROMPT_BASE.format(
        title=task.title,
        description=description,
        context=context_text,
    )
    instruction = skill.instruction.strip()
    if instruction:
        user_content += "\n\n## 输出要求\n" + instruction
    return [
        {"role": "system", "content": skill.system_prompt},
        {"role": "user", "content": user_content},
    ]


def create_skill(
    session: Session,
    *,
    name: str,
    description: str | None,
    instruction: str,
    system_prompt: str | None = None,
) -> Skill:
    exists = session.scalars(select(Skill).where(Skill.name == name)).first()
    if exists is not None:
        raise ConflictError("同名 Skill 已存在", details={"name": name})
    skill = Skill(
        name=name,
        description=description,
        instruction=instruction,
        system_prompt=system_prompt or "",
        is_builtin=False,
    )
    session.add(skill)
    session.flush()
    session.commit()
    session.refresh(skill)
    return skill


def update_skill(
    session: Session,
    skill: Skill,
    *,
    name: str | None = None,
    description: str | None = None,
    instruction: str | None = None,
    system_prompt: str | None = None,
) -> Skill:
    if name is not None and name != skill.name:
        exists = session.scalars(select(Skill).where(Skill.name == name)).first()
        if exists is not None:
            raise ConflictError("同名 Skill 已存在", details={"name": name})
        skill.name = name
    if description is not None:
        skill.description = description
    if instruction is not None:
        skill.instruction = instruction
    if system_prompt is not None:
        skill.system_prompt = system_prompt
    session.flush()
    session.commit()
    session.refresh(skill)
    return skill


def delete_skill(session: Session, skill: Skill) -> None:
    # Remove Task references first and flush before deleting Skill so DB
    # ON DELETE CASCADE does not race SQLAlchemy's unit-of-work delete order.
    for link in session.scalars(
        select(TaskSkill).where(TaskSkill.skill_id == skill.id)
    ):
        session.delete(link)
    session.flush()
    session.delete(skill)
    session.flush()
    session.commit()


# --- Skill assets (files / folders) --------------------------------------


def list_skill_files(
    session: Session, skill_id: uuid.UUID
) -> list[tuple[SkillFile, File]]:
    stmt = (
        select(SkillFile, File)
        .join(File, File.id == SkillFile.file_id)
        .where(SkillFile.skill_id == skill_id, File.status == "active")
        .order_by(SkillFile.path, File.filename)
    )
    return [(link, file_row) for link, file_row in session.execute(stmt)]


def add_skill_file(
    session: Session, skill: Skill, file: File, path: str | None = None
) -> SkillFile:
    existing = session.get(SkillFile, (skill.id, file.id))
    if existing is not None:
        if path:
            existing.path = path
        session.flush()
        session.commit()
        return existing
    link = SkillFile(skill_id=skill.id, file_id=file.id, path=path)
    session.add(link)
    session.flush()
    session.commit()
    return link


def remove_skill_file(
    session: Session, skill_id: uuid.UUID, file_id: uuid.UUID
) -> None:
    link = session.get(SkillFile, (skill_id, file_id))
    if link is None:
        raise NotFoundError("Skill 未关联该文件")
    session.delete(link)
    session.flush()
    session.commit()


def get_skill_file(session: Session, skill_id: uuid.UUID, file_id: uuid.UUID) -> File:
    link = session.get(SkillFile, (skill_id, file_id))
    if link is None:
        raise NotFoundError("Skill 未关联该文件")
    file_row = session.get(File, file_id)
    if file_row is None or file_row.status != "active":
        raise NotFoundError("文件不存在")
    return file_row


# --- Task ↔ Skill references --------------------------------------------


def list_task_skills(session: Session, task_id: uuid.UUID) -> list[Skill]:
    stmt = (
        select(Skill)
        .join(TaskSkill, TaskSkill.skill_id == Skill.id)
        .where(TaskSkill.task_id == task_id)
        .order_by(TaskSkill.created_at)
    )
    return list(session.scalars(stmt))


def add_task_skill(session: Session, task: Task, skill: Skill) -> TaskSkill:
    existing = session.scalars(
        select(TaskSkill).where(
            TaskSkill.task_id == task.id, TaskSkill.skill_id == skill.id
        )
    ).first()
    if existing is not None:
        return existing
    link = TaskSkill(task_id=task.id, skill_id=skill.id)
    session.add(link)
    session.flush()
    session.commit()
    return link


def remove_task_skill(
    session: Session, task_id: uuid.UUID, skill_id: uuid.UUID
) -> None:
    link = session.scalars(
        select(TaskSkill).where(
            TaskSkill.task_id == task_id, TaskSkill.skill_id == skill_id
        )
    ).first()
    if link is None:
        raise NotFoundError("该 Skill 未被 Task 引用")
    session.delete(link)
    session.flush()
    session.commit()
