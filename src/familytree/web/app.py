import logging
import tempfile
import os
import stat
import subprocess
import sys
from pathlib import Path
from nicegui import native, ui

from familytree.compiler.layout import LayoutConfig, PaperFormat
from familytree.compiler.renderer import TreeCompiler
from familytree.domain.models import Person
from familytree.storage.database import init_db
from familytree.storage.repository import FamilyRepository, TreeSnapshot, person_filename_stem
from familytree.web.panels.people import PeoplePanel
from familytree.web.panels.preview import PreviewPanel
from familytree.web.panels.stories import StoriesPanel
from familytree.web.panels.unions import UnionsPanel

log_path = Path(tempfile.gettempdir()) / "delta_family_tree.log"

logging.basicConfig(
    filename=str(log_path),
    level=logging.INFO,
    encoding="utf-8",
    format="%(asctime)s %(levelname)s %(message)s",
)

if getattr(sys, "frozen", False):
    os.environ.pop("SERVER_NAME", None)
    gv_dir = Path(sys._MEIPASS) / "graphviz_bin"
    if gv_dir.exists():
        dot_path = gv_dir / ("dot.exe" if os.name == "nt" else "dot")
        if dot_path.exists():
            if os.name != "nt":
                dot_path.chmod(
                    dot_path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
                )
            subprocess.run(
                [str(dot_path), "-c"],
                cwd=str(gv_dir),
                env={**os.environ, "GVBINDIR": str(gv_dir)},
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        os.environ["PATH"] = f"{gv_dir}{os.pathsep}{os.environ.get('PATH', '')}"
        os.environ["GVBINDIR"] = str(gv_dir)

class FamilyTreeApp:
    """Thin UI controller wiring NiceGUI forms to FamilyRepository and TreeCompiler."""

    def __init__(self, repo: FamilyRepository) -> None:
        self.repo = repo
        self.layout_config = LayoutConfig()
        self.compiler = TreeCompiler(self.layout_config)

        # Sort and Filter
        self.people_search: str = ""
        self.people_sort: str = (
            "name_asc"  # e.g., "name_asc", "name_desc", "birth_asc", "birth_desc"
        )

        # Pan/zoom state for the SVG viewport
        self.zoom_level: float = 1.0
        self.selected_person_id: str | None = None

    def build_ui(self) -> None:
        ui.colors(primary="#2E5A44", secondary="#8C7A6B", accent="#C29B40")
        person_options = self._build_person_options()

        # --- Top Header Bar ---
        with ui.header().classes("items-center justify-between px-4 py-2 shadow-sm"):
            with ui.row().classes("items-center gap-3"):
                ui.icon("account_tree", size="sm")
                ui.label("Delta Family Tree Studio").classes(
                    "text-lg font-bold tracking-wide"
                )

            with ui.row().classes("items-center gap-3"):
                ui.select(
                    options=[p.value for p in PaperFormat],
                    value=self.layout_config.paper.value,
                    label="Paper",
                    on_change=self._on_paper_change,
                ).props("dense outlined dark").classes("w-28")

                ui.select(
                    options=["landscape", "portrait"],
                    value=self.layout_config.orientation,
                    label="Orientation",
                    on_change=self._on_orientation_change,
                ).props("dense outlined dark").classes("w-32")

                self.focus_select = (
                    ui.select(
                        options=person_options,
                        value=self.selected_person_id,
                        label="Ancestors Of",
                        with_input=True,
                        on_change=self._on_focus_person_change,
                    )
                    .props("dense outlined dark clearable use-input input-debounce='0'")
                    .classes("w-56")
                )
                ui.button(
                    icon="close",
                    on_click=self._clear_focus_person,
                ).props("flat dense color=white").tooltip("Clear person (show full tree)")

                ui.button(
                    "Export A1/A0 Files",
                    icon="download",
                    on_click=self._export_files,
                ).props("outline color=white")

        # --- Main Split Workspace ---
        with ui.splitter(value=34).classes("w-full h-[calc(100vh-56px)]") as splitter:
            # LEFT PANE: Data Entry & Management Tabs
            with (
                splitter.before,
                ui.column().classes(
                    "w-full h-full p-4 overflow-y-auto bg-stone-50"
                ) as self.left_pane_scroll,
            ):
                with ui.tabs().classes("w-full") as tabs:
                    tab_people = ui.tab("People", icon="person")
                    tab_unions = ui.tab("Unions & Kids", icon="family_restroom")
                    tab_stories = ui.tab("Story Boxes", icon="auto_stories")

                with ui.tab_panels(tabs, value=tab_people).classes(
                    "w-full bg-transparent"
                ):
                    with ui.tab_panel(tab_people):
                        self.people_panel = PeoplePanel(
                            repo=self.repo,
                            on_change=self._refresh_all,
                            on_edit_started=self._scroll_left_pane_top,
                        )
                        self.people_panel.render()
                    with ui.tab_panel(tab_unions):
                        self.unions_panel = UnionsPanel(
                            repo=self.repo,
                            on_change=self._refresh_all,
                        )
                        self.unions_panel.render()
                    with ui.tab_panel(tab_stories):
                        self.stories_panel = StoriesPanel(
                            repo=self.repo,
                            on_change=self._refresh_all,
                        )
                        self.stories_panel.render()

            # RIGHT PANE: Live Graphviz SVG Preview
            with splitter.after:
                self.preview_panel = PreviewPanel(
                    repo=self.repo,
                    compiler=self.compiler,
                    on_recompile=self._refresh_all,
                    snapshot_provider=lambda: self._get_active_snapshot()[0],
                )
                self.preview_panel.render()

    # --- UI Helper and Action Helpers ---
    def _build_person_options(self) -> dict[str, str]:
        people = sorted(self.repo.list_people(), key=lambda p: p.full_name.lower())
        options: dict[str, str] = {}
        for person in people:
            yr = f" ({person.birth_year})" if person.birth_year else ""
            options[person.id] = f"{person.full_name}{yr}"
        return options

    def _get_active_snapshot(self) -> tuple[TreeSnapshot, Person | None]:
        full_snapshot = self.repo.get_snapshot()
        if not self.selected_person_id:
            return full_snapshot, None

        focus_person = next(
            (p for p in full_snapshot.people if p.id == self.selected_person_id),
            None,
        )
        if focus_person is None:
            self.selected_person_id = None
            return full_snapshot, None

        return full_snapshot.filter_ancestors_only(focus_person.id), focus_person

    def _on_focus_person_change(self, e) -> None:
        self.selected_person_id = e.value or None
        self.preview_panel.refresh()

    def _clear_focus_person(self) -> None:
        self.selected_person_id = None
        if self.focus_select is not None:
            self.focus_select.value = None
            self.focus_select.update()
        self.preview_panel.refresh()

    def _scroll_left_pane_top(self) -> None:
        print("Running _scroll_left_pane_top", flush=True)
        ui.run_javascript(f"""
            const el = getHtmlElement({self.left_pane_scroll.id});
            console.log("Left pane el:", el, {{
                scrollTop: el?.scrollTop,
                clientHeight: el?.clientHeight,
                scrollHeight: el?.scrollHeight,
            }});
            if (el) {{
                el.scrollTop = 0;
            }}
        """)

    def _on_paper_change(self, e) -> None:
        self.layout_config.paper = PaperFormat(e.value)
        self.preview_panel.refresh()

    def _on_orientation_change(self, e) -> None:
        self.layout_config.orientation = e.value
        self.preview_panel.refresh()

    def _export_files(self) -> None:
        snapshot, focus_person = self._get_active_snapshot()
        stem = person_filename_stem(focus_person) if focus_person else "tree"
        paths = self.compiler.export_files(snapshot, Path("output"), stem=stem)
        ui.notify(
            f"Exported {paths['dot'].name}, {paths['svg'].name}, {paths['pdf'].name} "
            f"to {paths['svg'].parent.resolve()}",
            type="positive",
        )

    def _refresh_all(self) -> None:
        if self.focus_select is not None:
            options = self._build_person_options()
            if self.selected_person_id not in options:
                self.selected_person_id = None
                self.focus_select.value = None
            self.focus_select.options = options
            self.focus_select.update()

        self.people_panel.refresh()
        self.unions_panel.refresh()
        self.stories_panel.refresh()
        self.preview_panel.refresh()

    def _adjust_zoom(self, delta: float) -> None:
        self.zoom_level = max(0.15, min(3.5, round(self.zoom_level + delta, 2)))
        self.zoom_label.set_text(f"{int(self.zoom_level * 100)}%")
        ui.run_javascript(f"""
            if (window.__treeView) {{
                window.__treeView.scale = Math.min(3.5, Math.max(0.15, +(window.__treeView.scale + {delta}).toFixed(2)));
                window.__applyTreeTransform();
            }}
        """)

    def _reset_zoom(self) -> None:
        self.zoom_level = 1.0
        self.zoom_label.set_text("100%")
        ui.run_javascript("""
            if (window.__treeView) {
                window.__treeView = { x: 24, y: 24, scale: 1 };
                window.__applyTreeTransform();
            }
        """)


def start_server(
    port: int = 8080,
    reload: bool = False,
) -> None:
    """Initializes SQLite and launches the NiceGUI application."""
    init_db()
    repo = FamilyRepository()

    is_desktop = os.getenv("APP_MODE", "desktop").strip().lower() == "desktop"

    @ui.page("/")
    def index_page() -> None:
        tree_app = FamilyTreeApp(repo)
        tree_app.build_ui()

    run_kwargs = {
        "title": "Delta Family Tree Studio",
        "port": native.find_open_port() if is_desktop else port,
        "reload": reload,
        "native": is_desktop,
    }

    if is_desktop:
        run_kwargs.update({
            "window_size": (1024,768),
            "frameless": False
        })
    else:
        run_kwargs["show"] = True

    ui.run(**run_kwargs)


if __name__ in {"__main__", "__mp_main__"}:
    start_server(reload=False)
