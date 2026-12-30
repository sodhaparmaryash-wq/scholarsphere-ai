"""Navigation registry: only exposes endpoints that are registered in the app."""
from flask import current_app, url_for


NAV_GROUPS = [
    ("Overview", [
        ("Dashboard", "main.dashboard", "bi-grid-1x2"),
        ("Analytics", "analytics.index", "bi-bar-chart-line"),
    ]),
    ("Discover", [
        ("Repository", "repository.index", "bi-journal-richtext"),
        ("Semantic Search", "semantic.index", "bi-search"),
        ("Knowledge Graph", "graph.index", "bi-diagram-3"),
        ("AI Assistant", "rag.index", "bi-stars"),
        ("Agentic Workspace", "agents.index", "bi-cpu"),
    ]),
    ("Workspace", [
        ("My Library", "library.index", "bi-bookmark-star"),
        ("Interoperability", "interop.index", "bi-arrow-left-right"),
        ("Profile", "auth.profile", "bi-person"),
    ]),
    ("Administration", [
        ("Admin", "admin.index", "bi-shield-lock"),
    ]),
]


def available_navigation() -> list:
    registered = current_app.view_functions
    groups = []
    for group_name, items in NAV_GROUPS:
        visible = []
        for label, endpoint, icon in items:
            if endpoint in registered:
                visible.append({"label": label, "url": url_for(endpoint), "icon": icon, "endpoint": endpoint})
        if visible:
            groups.append({"name": group_name, "links": visible})
    return groups
