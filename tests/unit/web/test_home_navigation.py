"""Home 导航配置测试——验证 st.navigation + st.Page 显式中文菜单。"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import streamlit as st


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
        expected = [
            ("apps/web/pages/ai_review.py", "AI 需求评审"),
            ("apps/web/pages/document_manager.py", "文档管理"),
            ("apps/web/pages/evaluation_dashboard.py", "评估看板"),
            ("apps/web/pages/human_review.py", "人工审核"),
            ("apps/web/pages/project_workspace.py", "项目工作区"),
            ("apps/web/pages/requirement_registry.py", "需求登记表"),
        ]

        for i, (expected_path, expected_title) in enumerate(expected):
            idx = i + 1
            assert calls[idx].args[0] == expected_path, (
                f"Page {idx} 路径应为 {expected_path}，实际 {calls[idx].args[0]}"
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
