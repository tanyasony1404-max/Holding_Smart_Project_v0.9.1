"""Regression checks for the dashboard's top-level navigation views."""
from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path


class DashboardViewStructureParser(HTMLParser):
    VOID_ELEMENTS = {
        "area", "base", "br", "col", "embed", "hr", "img", "input",
        "link", "meta", "param", "source", "track", "wbr",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.view_parents: dict[str, list[str | None]] = {}

    def handle_starttag(self, tag: str, attrs) -> None:
        attributes = dict(attrs)
        classes = set((attributes.get("class") or "").split())
        if tag == "section" and "view" in classes:
            view_id = attributes.get("id") or "(missing-id)"
            self.view_parents.setdefault(view_id, []).append(
                self.stack[-1] if self.stack else None
            )
        if tag not in self.VOID_ELEMENTS:
            self.stack.append(tag)

    def handle_startendtag(self, tag: str, attrs) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in self.VOID_ELEMENTS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        # HTML permits optional end tags and the dashboard contains nested forms.
        # Remove the matching open element and any malformed nested tail; a view
        # nested below another hidden view is caught by the parent assertion.
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index] == tag:
                del self.stack[index:]
                break


def test_dashboard_navigation_views_are_unique_siblings_under_main():
    dashboard = (
        Path(__file__).resolve().parents[1]
        / "app"
        / "static"
        / "index.html"
    )
    parser = DashboardViewStructureParser()
    parser.feed(dashboard.read_text(encoding="utf-8"))
    parser.close()

    expected_views = {
        "view-overview",
        "view-contracts",
        "view-requests",
        "view-templates",
        "view-suppliers",
        "view-rfqs",
        "view-orders",
        "view-inventory",
        "view-audit",
    }
    assert set(parser.view_parents) == expected_views
    for view_id in sorted(expected_views):
        parents = parser.view_parents[view_id]
        assert len(parents) == 1, f"{view_id} is duplicated in the dashboard"
        assert parents[0] == "main", (
            f"{view_id} must be a direct child of main; actual ancestor "
            f"was {parents[0]!r}. Nested views remain hidden when their parent view is hidden."
        )
    assert parser.stack == [], f"Unclosed dashboard elements remain: {parser.stack!r}"
