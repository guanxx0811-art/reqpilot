"""work_order_list 页面回归测试。"""

from __future__ import annotations

import ast
from pathlib import Path

_PAGES = Path(__file__).resolve().parents[3] / "apps" / "web" / "pages"


def _has_main_guard(source: str) -> bool:
    """检查源码是否包含 `if __name__ == \"__main__\": run()`。"""
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.If):
            test_src = ast.unparse(node.test)
            if "__name__" in test_src and "__main__" in test_src:
                # 确认 body 中包含 run() 调用
                for stmt in node.body:
                    if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
                        callee = ast.unparse(stmt.value.func)
                        if callee == "run":
                            return True
                    # 可能是直接的 Call 而非 Expr
                    if isinstance(stmt, ast.Expr):
                        if isinstance(stmt.value, ast.Call):
                            if ast.unparse(stmt.value.func) == "run":
                                return True
    return False


class TestAllPagesHaveMainGuard:
    def test_work_order_list(self) -> None:
        source = (_PAGES / "work_order_list.py").read_text(encoding="utf-8")
        assert _has_main_guard(source), "work_order_list.py 缺少 `if __name__ == '__main__': run()`"

    def test_work_order_create(self) -> None:
        source = (_PAGES / "work_order_create.py").read_text(encoding="utf-8")
        assert _has_main_guard(source), (
            "work_order_create.py 缺少 `if __name__ == '__main__': run()`"
        )

    def test_work_order_detail(self) -> None:
        source = (_PAGES / "work_order_detail.py").read_text(encoding="utf-8")
        assert _has_main_guard(source), (
            "work_order_detail.py 缺少 `if __name__ == '__main__': run()`"
        )

    def test_all_pages_have_main_guard(self) -> None:
        for py_file in sorted(_PAGES.glob("*.py")):
            if py_file.name == "__init__.py":
                continue
            source = py_file.read_text(encoding="utf-8")
            assert _has_main_guard(source), (
                f"{py_file.name} 缺少 `if __name__ == '__main__': run()` 入口"
            )
