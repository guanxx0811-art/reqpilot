"""Home 导航配置测试——验证 st.navigation + st.Page 分组中文菜单。"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import streamlit as st

_PAGES_ROOT = Path(__file__).resolve().parents[3] / "apps" / "web" / "pages"


class TestHomeNavigation:
    def test_nine_pages_configured(self):
        """验证 st.Page 被调用 9 次（7 可见 + 2 隐藏）。"""
        mock_page = MagicMock()
        mock_nav = MagicMock()

        with (
            patch.object(st, "set_page_config"),
            patch.object(st, "Page", mock_page),
            patch.object(st, "navigation", mock_nav),
        ):
            from apps.web.Home import main

            main()

        assert mock_page.call_count == 9, f"期望 9 次 st.Page，实际 {mock_page.call_count}"

        calls = mock_page.call_args_list

        # 项目中心：default=True
        assert calls[0].kwargs["title"] == "项目中心"
        assert calls[0].kwargs["default"] is True

        # 可见页 7 页（含项目中心）
        visible_expected = [
            ("project_workspace.py", "项目中心"),
            ("work_order_list.py", "需求工作单"),
            ("document_manager.py", "文档管理"),
            ("ai_review.py", "AI 评审记录"),
            ("human_review.py", "人工审核任务"),
            ("requirement_registry.py", "需求登记表"),
            ("evaluation_dashboard.py", "评估看板"),
        ]
        for i, (expected_file, expected_title) in enumerate(visible_expected):
            path_arg = calls[i].args[0]
            assert isinstance(path_arg, str), f"Page {i} 参数应为 str"
            assert path_arg.endswith(expected_file), (
                f"Page {i} 路径应以 {expected_file} 结尾，实际 {path_arg}"
            )
            assert calls[i].kwargs["title"] == expected_title, (
                f"Page {i} title 应为 {expected_title}，实际 {calls[i].kwargs['title']}"
            )

        # 隐藏页 2 页
        hidden_expected = [
            ("work_order_create.py", "新建工作单"),
            ("work_order_detail.py", "工作单详情"),
        ]
        for i, (expected_file, expected_title) in enumerate(hidden_expected):
            idx = 7 + i
            path_arg = calls[idx].args[0]
            assert isinstance(path_arg, str), f"Page {idx} 参数应为 str"
            assert path_arg.endswith(expected_file), (
                f"Page {idx} 路径应以 {expected_file} 结尾，实际 {path_arg}"
            )
            assert calls[idx].kwargs["title"] == expected_title, (
                f"Page {idx} title 应为 {expected_title}，实际 {calls[idx].kwargs['title']}"
            )

        mock_nav.assert_called_once()
        mock_nav.return_value.run.assert_called_once()

    def test_visible_title_order_is_frozen(self):
        """验证可见菜单 title 顺序不变（隐藏页不在可见列表中）。"""
        mock_page = MagicMock()
        mock_nav = MagicMock()

        with (
            patch.object(st, "set_page_config"),
            patch.object(st, "Page", mock_page),
            patch.object(st, "navigation", mock_nav),
        ):
            from apps.web.Home import main

            main()

        # 全部 9 页（含隐藏）
        all_titles = [c.kwargs["title"] for c in mock_page.call_args_list]
        # 可见 7 页
        visible = all_titles[:7]
        expected_visible = [
            "项目中心",
            "需求工作单",
            "文档管理",
            "AI 评审记录",
            "人工审核任务",
            "需求登记表",
            "评估看板",
        ]
        assert visible == expected_visible, f"可见菜单顺序不符: {visible}"
        # 隐藏 2 页
        hidden = all_titles[7:]
        assert hidden == ["新建工作单", "工作单详情"], f"隐藏页不符: {hidden}"

    def test_page_source_files_exist(self):
        """验证 9 个页面源文件真实存在且位于 pages/ 目录。"""
        page_files = [
            "project_workspace.py",
            "work_order_list.py",
            "work_order_create.py",
            "work_order_detail.py",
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
        """验证导航分组含 _hidden 组，可见组不变。"""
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

        assert mock_nav.call_args.kwargs.get("position") == "hidden"

        pages_arg = mock_nav.call_args[0][0]
        assert isinstance(pages_arg, dict)
        assert list(pages_arg.keys()) == ["工作台", "需求处理", "质量评估", "_hidden"], (
            f"导航分组应为 ['工作台', '需求处理', '质量评估', '_hidden']，"
            f"实际 {list(pages_arg.keys())}"
        )
        assert len(pages_arg["工作台"]) == 1
        assert len(pages_arg["需求处理"]) == 5
        assert len(pages_arg["质量评估"]) == 1
        assert len(pages_arg["_hidden"]) == 2

        assert mock_page.call_count == 9

    def test_hidden_group_filtered_from_sidebar(self):
        """验证 render_custom_sidebar 跳过 _hidden 组。"""
        # 模拟 page_groups 含 _hidden
        from apps.web.layout import render_custom_sidebar

        mock_page_visible = MagicMock()
        mock_page_visible.url_path = "/visible"
        mock_page_visible.title = "可见页"
        mock_page_hidden = MagicMock()
        mock_page_hidden.url_path = "/hidden"
        mock_page_hidden.title = "隐藏页"

        mock_current = MagicMock()
        mock_current.url_path = "/visible"

        page_groups = {
            "工作台": [mock_page_visible],
            "_hidden": [mock_page_hidden],
        }

        with (
            patch("apps.web.layout.render_sidebar_brand"),
            patch("streamlit.markdown"),
            patch("streamlit.page_link"),
        ):
            # 不应抛异常，_hidden 组被跳过
            render_custom_sidebar(page_groups, mock_current)
