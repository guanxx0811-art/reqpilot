"""Home 导航配置测试——验证 st.navigation + st.Page 显式中文菜单。"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import streamlit as st

_PAGES_ROOT = Path(__file__).resolve().parents[3] / "apps" / "web" / "pages"


class TestHomeNavigation:
    def test_seven_pages_configured(self):
        """验证 st.Page 被调用 7 次，title 和路径精确匹配。"""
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

        # 首页：callable + title="首页" + default=True
        assert calls[0].kwargs["title"] == "首页"
        assert calls[0].kwargs["default"] is True

        # 其余 6 页：文件路径 + 中文 title
        expected_files = [
            "ai_review.py",
            "document_manager.py",
            "evaluation_dashboard.py",
            "human_review.py",
            "project_workspace.py",
            "requirement_registry.py",
        ]
        expected_titles = [
            "AI 需求评审",
            "文档管理",
            "评估看板",
            "人工审核",
            "项目工作区",
            "需求登记表",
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
        pages_arg = mock_nav.call_args[0][0]
        assert len(pages_arg) == 7

        # navigation.run() 被调用一次
        mock_nav.return_value.run.assert_called_once()

    def test_title_order_is_frozen(self):
        """验证 title 顺序精确等于冻结列表。"""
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
            "首页",
            "AI 需求评审",
            "文档管理",
            "评估看板",
            "人工审核",
            "项目工作区",
            "需求登记表",
        ], f"菜单顺序不符: {titles}"

    def test_page_source_files_exist(self):
        """验证六个页面源文件真实存在且位于 pages/ 目录。"""
        page_files = [
            "ai_review.py",
            "document_manager.py",
            "evaluation_dashboard.py",
            "human_review.py",
            "project_workspace.py",
            "requirement_registry.py",
        ]

        for fname in page_files:
            resolved = _PAGES_ROOT / fname
            assert resolved.is_file(), (
                f"页面文件不存在: {resolved}"
            )
            assert resolved.resolve().parent == _PAGES_ROOT.resolve(), (
                f"页面文件不在 pages/ 目录: {resolved}"
            )
            assert resolved.name == fname, (
                f"页面文件名不匹配: 期望 {fname}，实际 {resolved.name}"
            )
