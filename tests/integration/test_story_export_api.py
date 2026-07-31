"""Story Export API 集成测试——FastAPI TestClient + 真实 PostgreSQL。"""

from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient
from openpyxl import load_workbook  # type: ignore[import-untyped]

from reqpilot.domain.brainstorm.entity import BrainstormSession
from reqpilot.domain.brainstorm.story_entity import (
    UserStory,
    UserStorySourceRef,
    UserStoryVersion,
)
from reqpilot.domain.enums import (
    BrainstormSessionMode,
    StoryChangeSource,
    StoryStatus,
)
from reqpilot.infrastructure.database.repositories.brainstorm_session_repository import (
    SqlAlchemyBrainstormSessionRepository,
)
from reqpilot.infrastructure.database.repositories.user_story_repository import (
    SqlAlchemyUserStoryRepository,
)
from reqpilot.infrastructure.database.repositories.user_story_source_ref_repository import (
    SqlAlchemyUserStorySourceRefRepository,
)
from reqpilot.infrastructure.database.repositories.user_story_version_repository import (
    SqlAlchemyUserStoryVersionRepository,
)


def _make_session(db_session: object) -> BrainstormSession:
    repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    return repo.create(BrainstormSession(title="API导出测试会话"))


def _make_story(
    db_session: object,
    session: BrainstormSession,
    story_number: int,
    status: str = "draft",
) -> UserStory:
    story_repo = SqlAlchemyUserStoryRepository(db_session)  # type: ignore[arg-type]
    return story_repo.create(
        UserStory(
            session_id=session.id,
            origin_batch_id=None,
            story_number=story_number,
            status=StoryStatus(status),
        )
    )


def _make_version(
    db_session: object,
    story: UserStory,
    title: str = "测试故事",
) -> UserStoryVersion:
    version_repo = SqlAlchemyUserStoryVersionRepository(db_session)  # type: ignore[arg-type]
    return version_repo.create(
        UserStoryVersion(
            story_id=story.id,
            version_number=1,
            title=title,
            user_role="用户",
            goal="目标",
            business_value="价值",
            acceptance_criteria=["AC1"],
            change_source=StoryChangeSource.AI_GENERATION,
        )
    )


def _make_source_ref(
    db_session: object, version: UserStoryVersion, field_name: str = "title"
) -> None:
    ref_repo = SqlAlchemyUserStorySourceRefRepository(db_session)  # type: ignore[arg-type]
    ref_repo.create_batch(
        [
            UserStorySourceRef(
                story_version_id=version.id,
                field_name=field_name,
                source_type="ai_inference",
                source_id=uuid4(),
                display_label="AI 生成",
                is_inference=True,
            )
        ]
    )


def _adopt_story(db_session: object, story: UserStory, version: UserStoryVersion) -> UserStory:
    story_repo = SqlAlchemyUserStoryRepository(db_session)  # type: ignore[arg-type]
    story.adopt_version(version.id)
    return story_repo.update(story)


def _setup_adopted_stories(
    db_session: object, session: BrainstormSession, count: int = 2
) -> list[UserStory]:
    stories: list[UserStory] = []
    for i in range(1, count + 1):
        s = _make_story(db_session, session, story_number=i)
        v = _make_version(db_session, s, title=f"故事{i}")
        _make_source_ref(db_session, v)
        _adopt_story(db_session, s, v)
        stories.append(s)
    return stories


# ── Markdown export ──


def test_export_markdown_selected(client: TestClient, db_session: object) -> None:
    session = _make_session(db_session)
    stories = _setup_adopted_stories(db_session, session, count=2)
    resp = client.post(
        f"/brainstorm/sessions/{session.id}/user-stories/export",
        json={
            "format": "markdown",
            "scope": "selected",
            "story_ids": [str(s.id) for s in stories],
        },
    )
    assert resp.status_code == 200
    assert "text/markdown" in resp.headers.get("content-type", "")
    assert "attachment" in resp.headers.get("content-disposition", "")
    content = resp.content.decode("utf-8")
    assert "故事1" in content
    assert "故事2" in content


def test_export_markdown_content_type(client: TestClient, db_session: object) -> None:
    session = _make_session(db_session)
    stories = _setup_adopted_stories(db_session, session, count=1)
    resp = client.post(
        f"/brainstorm/sessions/{session.id}/user-stories/export",
        json={
            "format": "markdown",
            "scope": "selected",
            "story_ids": [str(stories[0].id)],
        },
    )
    assert resp.status_code == 200
    assert "text/markdown; charset=utf-8" in resp.headers.get("content-type", "")


def test_export_txt_content_type(client: TestClient, db_session: object) -> None:
    session = _make_session(db_session)
    stories = _setup_adopted_stories(db_session, session, count=1)
    resp = client.post(
        f"/brainstorm/sessions/{session.id}/user-stories/export",
        json={
            "format": "txt",
            "scope": "selected",
            "story_ids": [str(stories[0].id)],
        },
    )
    assert resp.status_code == 200
    assert "text/plain; charset=utf-8" in resp.headers.get("content-type", "")


def test_export_xlsx_content_type(client: TestClient, db_session: object) -> None:
    session = _make_session(db_session)
    stories = _setup_adopted_stories(db_session, session, count=1)
    resp = client.post(
        f"/brainstorm/sessions/{session.id}/user-stories/export",
        json={
            "format": "xlsx",
            "scope": "selected",
            "story_ids": [str(stories[0].id)],
        },
    )
    assert resp.status_code == 200
    assert "spreadsheetml.sheet" in resp.headers.get("content-type", "")


def test_export_filename_star_header(client: TestClient, db_session: object) -> None:
    session = _make_session(db_session)
    stories = _setup_adopted_stories(db_session, session, count=1)
    resp = client.post(
        f"/brainstorm/sessions/{session.id}/user-stories/export",
        json={
            "format": "markdown",
            "scope": "selected",
            "story_ids": [str(stories[0].id)],
        },
    )
    assert resp.status_code == 200
    cd = resp.headers.get("content-disposition", "")
    assert "filename*=" in cd


def test_export_all_adopted(client: TestClient, db_session: object) -> None:
    session = _make_session(db_session)
    _setup_adopted_stories(db_session, session, count=2)
    resp = client.post(
        f"/brainstorm/sessions/{session.id}/user-stories/export",
        json={"format": "markdown", "scope": "all_adopted", "story_ids": []},
    )
    assert resp.status_code == 200


def test_unadopted_selected_422(client: TestClient, db_session: object) -> None:
    session = _make_session(db_session)
    story = _make_story(db_session, session, story_number=1)
    resp = client.post(
        f"/brainstorm/sessions/{session.id}/user-stories/export",
        json={
            "format": "markdown",
            "scope": "selected",
            "story_ids": [str(story.id)],
        },
    )
    assert resp.status_code == 422


def test_unadopted_all_adopted_422(client: TestClient, db_session: object) -> None:
    session = _make_session(db_session)
    _make_story(db_session, session, story_number=1)
    resp = client.post(
        f"/brainstorm/sessions/{session.id}/user-stories/export",
        json={"format": "markdown", "scope": "all_adopted", "story_ids": []},
    )
    assert resp.status_code == 422


def test_session_not_found_404(client: TestClient) -> None:
    resp = client.post(
        f"/brainstorm/sessions/{uuid4()}/user-stories/export",
        json={"format": "markdown", "scope": "all_adopted", "story_ids": []},
    )
    assert resp.status_code == 404


def test_story_not_found_404(client: TestClient, db_session: object) -> None:
    session = _make_session(db_session)
    resp = client.post(
        f"/brainstorm/sessions/{session.id}/user-stories/export",
        json={
            "format": "markdown",
            "scope": "selected",
            "story_ids": [str(uuid4())],
        },
    )
    assert resp.status_code == 404


def test_discarded_story_422(client: TestClient, db_session: object) -> None:
    session = _make_session(db_session)
    story = _make_story(db_session, session, story_number=1)
    v = _make_version(db_session, story)
    _adopt_story(db_session, story, v)
    story.discard()
    SqlAlchemyUserStoryRepository(db_session).update(story)  # type: ignore[arg-type]
    resp = client.post(
        f"/brainstorm/sessions/{session.id}/user-stories/export",
        json={
            "format": "markdown",
            "scope": "selected",
            "story_ids": [str(story.id)],
        },
    )
    assert resp.status_code == 422


def test_invalid_format_422(client: TestClient, db_session: object) -> None:
    session = _make_session(db_session)
    resp = client.post(
        f"/brainstorm/sessions/{session.id}/user-stories/export",
        json={"format": "pdf", "scope": "all_adopted", "story_ids": []},
    )
    assert resp.status_code == 422


def test_invalid_scope_422(client: TestClient, db_session: object) -> None:
    session = _make_session(db_session)
    resp = client.post(
        f"/brainstorm/sessions/{session.id}/user-stories/export",
        json={"format": "markdown", "scope": "invalid", "story_ids": []},
    )
    assert resp.status_code == 422


def test_empty_story_ids_422(client: TestClient, db_session: object) -> None:
    session = _make_session(db_session)
    resp = client.post(
        f"/brainstorm/sessions/{session.id}/user-stories/export",
        json={"format": "markdown", "scope": "selected", "story_ids": []},
    )
    assert resp.status_code == 422


def test_export_no_side_effects(client: TestClient, db_session: object) -> None:
    """导出前后 story row_version 不变。"""
    session = _make_session(db_session)
    stories = _setup_adopted_stories(db_session, session, count=1)
    story = stories[0]
    story_repo = SqlAlchemyUserStoryRepository(db_session)  # type: ignore[arg-type]
    before = story_repo.get_by_id(story.id)
    assert before is not None
    orig_row = before.row_version

    resp = client.post(
        f"/brainstorm/sessions/{session.id}/user-stories/export",
        json={
            "format": "markdown",
            "scope": "selected",
            "story_ids": [str(story.id)],
        },
    )
    assert resp.status_code == 200

    after = story_repo.get_by_id(story.id)
    assert after is not None
    assert after.row_version == orig_row


def test_temporary_session_export(client: TestClient, db_session: object) -> None:
    """临时 Session 也可导出。"""
    session_repo = SqlAlchemyBrainstormSessionRepository(db_session)  # type: ignore[arg-type]
    session = session_repo.create(
        BrainstormSession(title="临时会话", mode=BrainstormSessionMode.EXPLORATORY)
    )
    _setup_adopted_stories(db_session, session, count=1)
    resp = client.post(
        f"/brainstorm/sessions/{session.id}/user-stories/export",
        json={"format": "markdown", "scope": "all_adopted", "story_ids": []},
    )
    assert resp.status_code == 200


def test_xlsx_three_sheets(client: TestClient, db_session: object) -> None:
    """XLSX 导出包含三个 Sheet。"""
    session = _make_session(db_session)
    stories = _setup_adopted_stories(db_session, session, count=2)
    resp = client.post(
        f"/brainstorm/sessions/{session.id}/user-stories/export",
        json={
            "format": "xlsx",
            "scope": "selected",
            "story_ids": [str(s.id) for s in stories],
        },
    )
    assert resp.status_code == 200
    wb = load_workbook(__import__("io").BytesIO(resp.content))  # load from downloaded bytes
    assert "导出信息" in wb.sheetnames
    assert "用户故事" in wb.sheetnames
    assert "来源追溯" in wb.sheetnames
    assert len(wb.sheetnames) == 3


def test_xlsx_no_formulas_in_download(client: TestClient, db_session: object) -> None:
    """下载的 XLSX 中无公式单元格。"""
    session = _make_session(db_session)
    stories = _setup_adopted_stories(db_session, session, count=1)
    resp = client.post(
        f"/brainstorm/sessions/{session.id}/user-stories/export",
        json={
            "format": "xlsx",
            "scope": "selected",
            "story_ids": [str(s.id) for s in stories],
        },
    )
    assert resp.status_code == 200
    wb = load_workbook(__import__("io").BytesIO(resp.content))
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                assert cell.data_type != "f"
