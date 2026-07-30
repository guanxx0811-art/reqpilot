"""Home 导航配置测试——验证 st.navigation + st.Page 分组中文菜单。"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import streamlit as st

_PAGES_ROOT = Path(__file__).resolve().parents[3] / "apps" / "web" / "pages"


class TestHomeNavigation:
    def test_seven_pages_configured(self):
        """验证 st.Page 被调用 7 次（Phase 10A：新增需求工作单），title 和路径精确匹配。"""
        mock_page = MagicMock()
        mock_nav = MagicMock()

        with (
            patch.object(st, "set_page_config"),
            patch.object(st, "Page", mock_page),
            patch.object(st, "navigation", mock_nav),
        ):
            from apps.web.Home import main

            main()

        assert mock_page.call_count == 7, f"期望 7 次 st.Page，实际 {mock_page.call_count}"

        calls = mock_page.call_args_list

        # 项目中心：文件路径 + title="项目中心" + default=True
        assert calls[0].kwargs["title"] == "项目中心"
        assert calls[0].kwargs["default"] is True

        # 其余 6 页：文件路径 + 中文 title
        expected_files = [
            "work_order_list.py",  # 需求工作单
            "document_manager.py",  # 文档管理
            "ai_review.py",  # AI 评审记录
            "human_review.py",  # 人工审核任务
            "requirement_registry.py",  # 需求登记表
            "evaluation_dashboard.py",  # 评估看板
        ]
        expected_titles = [
            "需求工作单",
            "文档管理",
            "AI 评审记录",
            "人工审核任务",
            "需求登记表",
            "评估看板",
        ]

        for i, (expected_file, expected_title) in enumerate(
            zip(expected_files, expected_titles, strict=True)
        ):
            idx = i + 1
            path_arg = calls[idx].args[0]
            assert isinstance(path_arg, str), f"Page {idx} 参数应为 str，实际 {type(path_arg)}"
            assert path_arg.endswith(expected_file), (
                f"Page {idx} 路径应以 {expected_file} 结尾，实际 {path_arg}"
            )
            assert calls[idx].kwargs["title"] == expected_title, (
                f"Page {idx} title 应为 {expected_title}，实际 {calls[idx].kwargs['title']}"
            )

        # st.navigation 被调用一次
        mock_nav.assert_called_once()

        # navigation.run() 被调用一次
        mock_nav.return_value.run.assert_called_once()

    def test_title_order_is_frozen(self):
        """验证 title 顺序精确等于冻结列表（Phase 10A：新增需求工作单）。"""
        mock_page = MagicMock()
        mock_nav = MagicMock()

        with (
            patch.object(st, "set_page_config"),
            patch.object(st, "Page", mock_page),
            patch.object(st, "navigation", mock_nav),
        ):
            from apps.web.Home import main

            main()

        titles = [c.kwargs["title"] for c in mock_page.call_args_list]
        assert titles == [
            "项目中心",
            "需求工作单",
            "文档管理",
            "AI 评审记录",
            "人工审核任务",
            "需求登记表",
            "评估看板",
        ], f"菜单顺序不符: {titles}"

    def test_page_source_files_exist(self):
        """验证七个页面源文件真实存在且位于 pages/ 目录。"""
        page_files = [
            "project_workspace.py",
            "work_order_list.py",
            "document_manager.py",
            "ai_review.py",
            "human_review.py",
            "requirement_registry.py",
            "evaluation_dashboard.py",
        ]

        for fname in page_files:
            resolved = _PAGES_ROOT / fname
            assert resolved.is_file(), f"页面文件不存在: {resolved}"
            assert resolved.resolve().parent == _PAGES_ROOT.resolve(), (
                f"页面文件不在 pages/ 目录: {resolved}"
            )
            assert resolved.name == fname, f"页面文件名不匹配: 期望 {fname}，实际 {resolved.name}"

    def test_navigation_sections(self):
        """验证 st.navigation 使用 hidden 模式，自定义侧边栏渲染。"""
        mock_page = MagicMock()
        mock_nav = MagicMock()
        mock_sidebar = MagicMock()

        with (
            patch.object(st, "set_page_config"),
            patch.object(st, "Page", mock_page),
            patch.object(st, "navigation", mock_nav),
            patch.object(st, "sidebar", mock_sidebar, create=True),
        ):
            from apps.web.Home import main

            main()

        # 使用 position="hidden"，自定义侧边栏
        assert mock_nav.call_args.kwargs.get("position") == "hidden", (
            f"position 应为 'hidden'，实际 {mock_nav.call_args.kwargs.get('position')}"
        )

        pages_arg = mock_nav.call_args[0][0]
        assert isinstance(pages_arg, dict), f"分组导航应传入 dict，实际 {type(pages_arg)}"
        assert list(pages_arg.keys()) == ["工作台", "需求处理", "质量评估"], (
            f"导航分组应为 ['工作台', '需求处理', '质量评估']，实际 {list(pages_arg.keys())}"
        )
        # Phase 10A：工作台仅含项目中心
        assert len(pages_arg["工作台"]) == 1
        # 需求处理含 5 页：需求工作单、文档管理、AI 评审记录、人工审核任务、需求登记表
        assert len(pages_arg["需求处理"]) == 5
        assert len(pages_arg["质量评估"]) == 1

        # 验证 st.Page 调用 7 次
        assert mock_page.call_count == 7
        titles = [c.kwargs["title"] for c in mock_page.call_args_list]
        expected = [
            "项目中心",
            "需求工作单",
            "文档管理",
            "AI 评审记录",
            "人工审核任务",
            "需求登记表",
            "评估看板",
        ]
        assert titles == expected
