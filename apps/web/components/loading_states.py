"""统一的界面状态展示组件。

提供 loading、empty、no selection、各类 error 的最小一致展示。
信息清楚但不泄露内部实现，不显示 traceback 或内部 detail。
Batch 2：show_empty / show_no_selection 改为浅紫品牌提示。
"""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager

import streamlit as st

from apps.web.ui_components import render_inline_notice


@contextmanager
def show_loading(message: str = "加载中…") -> Generator[None, None, None]:
    """显示加载状态（Streamlit spinner context manager）。"""
    with st.spinner(message):
        yield


def show_empty(message: str = "暂无数据") -> None:
    """显示空状态——浅紫品牌提示。"""
    render_inline_notice(message, kind="info")


def show_no_selection(message: str = "请先选择一个项目") -> None:
    """显示未选择状态——浅紫品牌提示，并给出明确操作引导。"""
    render_inline_notice(message, kind="info")


def show_not_found(message: str = "未找到请求的资源") -> None:
    """显示 404 错误。"""
    st.warning(message)


def show_conflict(message: str = "操作冲突，请刷新后重试") -> None:
    """显示 409 冲突错误。"""
    st.warning(message)


def show_validation_error(message: str = "输入数据不合法") -> None:
    """显示 422 校验错误。"""
    st.error(f"校验失败：{message}")


def show_service_unavailable(message: str = "服务暂不可用，请稍后重试") -> None:
    """显示 503 服务不可用错误。"""
    st.error(message)


def show_connection_error(message: str = "无法连接到 API 服务，请确认服务已启动") -> None:
    """显示连接失败错误。"""
    st.error(f"🔌 {message}")


def show_unexpected_error(message: str = "发生意外错误，请刷新页面后重试") -> None:
    """显示非预期错误的安全消息。"""
    st.error(message)


def show_error_safe(http_status: int, safe_message: str) -> None:
    """根据 HTTP status 将安全错误分发到对应展示函数。"""
    if http_status == 0:
        show_connection_error(safe_message)
    elif http_status == 404:
        show_not_found(safe_message or "未找到请求的资源")
    elif http_status == 409:
        show_conflict(safe_message or "操作冲突，请刷新后重试")
    elif http_status == 422:
        show_validation_error(safe_message or "输入数据不合法")
    elif http_status == 503:
        show_service_unavailable(safe_message or "服务暂不可用")
    else:
        show_unexpected_error(safe_message or f"请求失败（{http_status}）")


def show_retry_hint() -> None:
    """可恢复错误的重试提示。"""
    st.caption("请点击侧边栏的刷新按钮或重新加载页面重试。")
