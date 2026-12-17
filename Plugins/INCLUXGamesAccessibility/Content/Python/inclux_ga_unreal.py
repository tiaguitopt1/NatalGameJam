"""INCLUX - Games Accessibility para Unreal: lê o projeto, corre as regras e mostra o relatório.

Menu: Window › INCLUX - Games Accessibility.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import unreal

import inclux_ga_report
from inclux_ga_rules import CameraData, Element, Scan, Sound, run_all

TAG = "[INCLUX - Games Accessibility]"
MENU_PATH = "LevelEditor.MainMenu.Window"
MENU_SECTION = "INCLUXGamesSection"
MENU_LABEL = "INCLUX - Games Accessibility"
REPORT_NAME = "INCLUX_Relatorio_Acessibilidade.html"
SCREEN = (1920.0, 1080.0)
NATIVE_TO_PX = 96.0 / 72.0  # o valor guardado está em pontos a 96 DPI: × 4/3 = píxeis no ecrã

SELECTABLE_KINDS = [  # mais específicos primeiro
    ("CheckBox", "Caixa de seleção"),
    ("Slider", "Slider"),
    ("SpinBox", "Slider"),
    ("ComboBoxString", "Lista"),
    ("ComboBoxKey", "Lista"),
    ("MultiLineEditableTextBox", "Campo de texto"),
    ("EditableTextBox", "Campo de texto"),
    ("EditableText", "Campo de texto"),
    ("Button", "Botão"),
]


# ---------------------------------------------------------------- ajudas

def log(message: str) -> None:
    unreal.log(f"{TAG} {message}")


def warn(message: str) -> None:
    unreal.log_warning(f"{TAG} {message}")


def get_prop(obj: Any, *names: str, default: Any = None) -> Any:
    """Primeira propriedade que existe entre `names`."""
    if obj is None:
        return default
    getter = getattr(obj, "get_editor_property", None)
    for name in names:
        if callable(getter):
            try:
                return getter(name)
            except Exception:
                pass
        if hasattr(obj, name):
            try:
                return getattr(obj, name)
            except Exception:
                pass
    return default


def call(obj: Any, method: str, *args: Any, default: Any = None) -> Any:
    fn = getattr(obj, method, None)
    if callable(fn):
        try:
            return fn(*args)
        except Exception:
            return default
    return default


def text_of(value: Any) -> str:
    try:
        return "" if value is None else str(value)
    except Exception:
        return ""


def linear_to_hex(color: Any, default: str = "") -> str:
    """O Unreal guarda cores lineares; o contraste usa sRGB (como o Unity e as WCAG)."""
    try:
        out = []
        for v in (color.r, color.g, color.b):
            v = max(0.0, min(1.0, float(v)))
            s = v * 12.92 if v <= 0.0031308 else 1.055 * (v ** (1 / 2.4)) - 0.055
            out.append(int(round(s * 255)))
        return "#{:02X}{:02X}{:02X}".format(*out)
    except Exception:
        return default


def slate_color(value: Any) -> Any:
    specified = get_prop(value, "specified_color")
    return specified if specified is not None else value


def alpha_of(*colors: Any) -> float:
    a = 1.0
    for c in colors:
        try:
            a *= float(c.a)
        except Exception:
            pass
    return a


def multiply(a: Any, b: Any) -> Any:
    if a is None:
        return b
    if b is None:
        return a
    try:
        return unreal.LinearColor(a.r * b.r, a.g * b.g, a.b * b.b, a.a * b.a)
    except Exception:
        return a


def is_instance(obj: Any, class_name: str) -> bool:
    cls = getattr(unreal, class_name, None)
    return isinstance(cls, type) and isinstance(obj, cls)


def actor_label(actor: Any) -> str:
    label = call(actor, "get_actor_label")
    return str(label) if label else actor.get_name()


def components(actor: Any, class_name: str) -> List[Any]:
    cls = getattr(unreal, class_name, None)
    if not isinstance(cls, type):
        return []
    return [c for c in (call(actor, "get_components_by_class", cls, default=[]) or []) if c is not None]


# ---------------------------------------------------------------- projeto

def project_dir() -> Path:
    return Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))


def asset_class(asset_data: Any) -> str:
    path = get_prop(asset_data, "asset_class_path")
    name = get_prop(path, "asset_name") if path is not None else None
    return str(name if name is not None else get_prop(asset_data, "asset_class", default=""))


def project_assets(*class_names: str) -> List[Any]:
    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    assets = registry.get_assets_by_path("/Game", recursive=True) or []
    found = [a for a in assets if asset_class(a) in class_names]
    found.sort(key=lambda a: str(a.package_name))
    return found


def package_file(package_name: str, extension: str) -> Path:
    """/Game/Pasta/Nome  ->  <projeto>/Content/Pasta/Nome.uasset"""
    return project_dir() / "Content" / (package_name[len("/Game/"):] + extension)


def read_ini(name: str) -> str:
    path = project_dir() / "Config" / name
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""


_display_dpi: Optional[float] = None


def font_display_dpi() -> float:
    """DPI com que o editor mostra o tamanho das letras (Project Settings › User Interface › Font Resolution).

    Com 72 DPI, o número que aparece em Font › Size é igual aos píxeis no ecrã; com 96 DPI é menor.
    """
    global _display_dpi
    if _display_dpi is not None:
        return _display_dpi
    dpi = None
    try:
        settings = unreal.get_default_object(unreal.UserInterfaceSettings)
        if get_prop(settings, "use_custom_font_dpi", "b_use_custom_font_dpi", default=False):
            dpi = float(get_prop(settings, "custom_font_dpi", default=72))
        else:
            preset = str(get_prop(settings, "font_dpi_preset", default="")).upper()
            if "STANDARD" in preset:
                dpi = 72.0
            elif "UNREAL" in preset:
                dpi = 96.0
    except Exception:
        pass
    if dpi is None:
        ini = read_ini("DefaultEngine.ini")
        custom = re.search(r"^CustomFontDPI=(\d+)", ini, re.MULTILINE)
        if "bUseCustomFontDPI=True" in ini and custom:
            dpi = float(custom.group(1))
        elif "FontDPIPreset=Unreal" in ini:
            dpi = 96.0
        else:
            dpi = 72.0
    _display_dpi = dpi
    return dpi


def collect_project(scan: Scan) -> None:
    # "Código": ficheiros C++ e os nomes guardados dentro dos Blueprints e dos níveis
    # (os ficheiros .uasset/.umap guardam os nomes dos nós e funções em texto).
    source = project_dir() / "Source"
    if source.exists():
        for path in list(source.rglob("*.cpp")) + list(source.rglob("*.h")):
            try:
                scan.code[str(path.relative_to(project_dir()))] = path.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                pass
    for asset in project_assets("Blueprint", "WidgetBlueprint", "World"):
        package = str(asset.package_name)
        ext = ".umap" if asset_class(asset) == "World" else ".uasset"
        path = package_file(package, ext)
        try:
            if path.exists() and path.stat().st_size < 50_000_000:
                scan.code[package] = path.read_bytes().decode("latin-1")
        except Exception:
            pass

    scan.sound_classes = [str(a.asset_name) for a in project_assets("SoundClass")]
    scan.maps = [str(a.asset_name) for a in project_assets("World")]

    engine_ini = read_ini("DefaultEngine.ini")
    match = re.search(r"^GameDefaultMap=(.+)$", engine_ini, re.MULTILINE)
    scan.default_map = match.group(1).strip() if match else ""
    scan.mobile = "TargetedHardwareClass=Mobile" in engine_ini
    scan.remap_enabled = "bEnableUserSettings=True" in (read_ini("DefaultInput.ini") + engine_ini)

    try:
        uproject = next(project_dir().glob("*.uproject")).read_text(encoding="utf-8", errors="ignore")
        scan.has_xr = bool(re.search(r'"Name":\s*"(OpenXR|OculusVR|SteamVR|OculusXR)"\s*,\s*"Enabled":\s*true', uproject))
    except Exception:
        pass

    # Falas: Sound Waves com nome de voz; com ou sem legendas (Subtitles).
    voice = re.compile(r"voice|voz|dialog|fala|speech|narra|vo_", re.IGNORECASE)
    for asset in project_assets("SoundWave"):
        if not voice.search(str(asset.asset_name)):
            continue
        wave = call(asset, "get_asset")
        subtitles = get_prop(wave, "subtitles", default=[]) or []
        (scan.speech_with_subtitles if len(subtitles) > 0 else scan.speech_assets).append(str(asset.asset_name))
    scan.speech_with_subtitles += [str(a.asset_name) for a in project_assets("DialogueWave")]


# ---------------------------------------------------------------- menus (UMG)

def selectable_kind(widget: Any) -> Optional[str]:
    for class_name, kind in SELECTABLE_KINDS:
        if is_instance(widget, class_name):
            return kind
    return None


def children(widget: Any) -> List[Any]:
    return list(call(widget, "get_all_children", default=[]) or [])


def first_text_block(widget: Any, depth: int = 0) -> Any:
    if depth > 6:
        return None
    for child in children(widget):
        if is_instance(child, "TextBlock"):
            return child
        found = first_text_block(child, depth + 1)
        if found is not None:
            return found
    return None


def parents(widget: Any):
    current = call(widget, "get_parent")
    while current is not None:
        yield current
        current = call(current, "get_parent")


def button_background(button: Any):
    """Cor atrás do texto de um botão e o tipo de fundo."""
    style = get_prop(button, "widget_style")
    normal = get_prop(style, "normal")
    if normal is None:
        return None, "none"
    tint = slate_color(get_prop(normal, "tint_color"))
    color = multiply(get_prop(button, "background_color"), tint)
    if get_prop(normal, "resource_object") is not None:
        return color, "image"
    if "NO_DRAW" in str(get_prop(normal, "draw_as", default="")).upper():
        return None, "none"
    return color, ("transparent" if alpha_of(get_prop(button, "background_color"), tint) < 0.99 else "solid")


def border_background(border: Any):
    brush = get_prop(border, "background")
    color = multiply(get_prop(border, "brush_color"), slate_color(get_prop(brush, "tint_color")))
    if brush is not None and "NO_DRAW" in str(get_prop(brush, "draw_as", default="")).upper():
        return None, "none"
    if get_prop(brush, "resource_object") is not None:
        return color, "image"
    if color is None or alpha_of(color) < 0.01:
        return None, "none"
    return color, ("transparent" if alpha_of(color) < 0.99 else "solid")


def read_background(widget: Any, element: Element) -> None:
    for parent in parents(widget):
        if is_instance(parent, "Button"):
            color, kind = button_background(parent)
        elif is_instance(parent, "Border"):
            color, kind = border_background(parent)
        else:
            continue
        if kind == "none":
            continue
        element.background_kind = kind
        element.background_color = linear_to_hex(color, "#FFFFFF")
        element.background_path = parent.get_name()
        return


def canvas_rect(widget: Any) -> Optional[tuple]:
    """(x, y, largura, altura) num ecrã 1920 × 1080, se o elemento estiver num Canvas Panel com âncora num ponto."""
    slot = get_prop(widget, "slot")
    if not is_instance(slot, "CanvasPanelSlot"):
        return None
    try:
        anchors = slot.get_anchors()
        mn, mx = anchors.minimum, anchors.maximum
        if abs(mn.x - mx.x) > 1e-3 or abs(mn.y - mx.y) > 1e-3:
            return None  # âncora esticada: o tamanho depende do ecrã
        pos, size, align = slot.get_position(), slot.get_size(), slot.get_alignment()
        x = mn.x * SCREEN[0] + pos.x - align.x * size.x
        y = mn.y * SCREEN[1] + pos.y - align.y * size.y
        return (x, y, size.x, size.y)
    except Exception:
        return None


def read_text(text_block: Any, element: Element) -> None:
    element.has_text = True
    element.text = text_of(get_prop(text_block, "text"))
    element.text_color = linear_to_hex(slate_color(get_prop(text_block, "color_and_opacity")), "#FFFFFF")
    font = get_prop(text_block, "font")
    try:
        native = float(get_prop(font, "size", default=24))
    except Exception:
        native = 24.0
    element.screen_px = native * NATIVE_TO_PX                       # píxeis reais num ecrã 1080p
    element.font_size = round(native * 96.0 / font_display_dpi(), 1)  # o número que aparece no editor
    element.all_caps = "UPPER" in str(get_prop(text_block, "text_transform_policy", default="")).upper()
    wrap = float(get_prop(text_block, "wrap_text_at", default=0) or 0)
    rect = canvas_rect(text_block)
    element.text_width_px = wrap if wrap > 0 else (rect[2] if rect else 0)
    if element.text in ("Text Block", "Text"):  # texto de exemplo do Unreal: preenchido durante o jogo
        element.text = ""
    read_background(text_block, element)


def widget_blueprints_loaded(assets: List[Any]) -> List[Any]:
    loaded = []
    for a in assets:
        bp = call(a, "get_asset")
        if bp is not None:
            loaded.append(bp)
    return loaded


def collect_menus(scan: Scan, blueprints: List[Any]) -> None:
    prefixes = {}
    for bp in blueprints:
        try:
            prefixes[bp.get_path_name() + ":WidgetTree."] = bp.get_name()
        except Exception:
            pass
    if not prefixes:
        return
    widget_class = getattr(unreal, "Widget", None)
    for widget in unreal.ObjectIterator(widget_class):
        try:
            path = widget.get_path_name()
        except Exception:
            continue
        menu = next((name for prefix, name in prefixes.items() if path.startswith(prefix)), None)
        if menu is None:
            continue
        where = f"Menu {menu}"
        kind = selectable_kind(widget)
        if kind:
            e = Element(kind, where, name=widget.get_name(), interactive=True, selectable=True, group=menu,
                        focusable=bool(get_prop(widget, "is_focusable", default=True)),
                        rect=canvas_rect(widget))
            if kind == "Botão":
                style = get_prop(widget, "widget_style")
                res = [get_prop(get_prop(style, s), "resource_object") for s in ("normal", "hovered", "pressed")]
                e.tint_only = res[0] == res[1] == res[2]
            text_block = first_text_block(widget)
            if text_block is not None:
                read_text(text_block, e)
            scan.elements.append(e)
        elif is_instance(widget, "TextBlock"):
            if any(selectable_kind(p) for p in parents(widget)):
                continue  # é o texto de um botão: já foi lido com o botão
            e = Element("Texto", where, name=widget.get_name(), group=menu)
            read_text(widget, e)
            scan.elements.append(e)


# ---------------------------------------------------------------- níveis

def level_actors() -> List[Any]:
    return list(unreal.get_editor_subsystem(unreal.EditorActorSubsystem).get_all_level_actors() or [])


def current_level() -> str:
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    return world.get_path_name().split(".")[0] if world else ""


def collect_level(scan: Scan, level_name: str) -> None:
    for actor in level_actors():
        name = f"Nível {level_name}"
        label = actor_label(actor)
        for comp in components(actor, "TextRenderComponent"):
            text = text_of(get_prop(comp, "text"))
            color = get_prop(comp, "text_render_color")
            hexc = "#{:02X}{:02X}{:02X}".format(color.r, color.g, color.b) if color is not None and isinstance(getattr(color, "r", None), int) else "#FFFFFF"
            scan.elements.append(Element("Texto 3D", name, name=label, has_text=True, text=text, text_color=hexc, world_text=True))

        audio = components(actor, "AudioComponent")
        if audio:
            hazard = any(call(actor, "actor_has_tag", t, default=False) for t in ("Hazard", "Danger"))
            visual = any(components(actor, c) for c in ("StaticMeshComponent", "SkeletalMeshComponent", "ParticleSystemComponent", "LightComponent"))
            visual = visual or any("Niagara" in c.get_class().get_name() for c in components(actor, "ActorComponent"))
            for comp in audio:
                sound = get_prop(comp, "sound")
                is_3d = bool(get_prop(comp, "override_attenuation", default=False)) or get_prop(comp, "attenuation_settings") is not None \
                    or get_prop(sound, "attenuation_settings") is not None
                sound_class = get_prop(sound, "sound_class_object")
                scan.sounds.append(Sound(name, name=label, sound_name=sound.get_name() if sound is not None else "", is_3d=is_3d,
                                         sound_class=sound_class.get_name() if sound_class is not None else "",
                                         hazard=hazard, visual_cue=visual))

        for cam in components(actor, "CameraComponent"):
            ortho = "ORTHO" in str(get_prop(cam, "projection_mode", default="")).upper()
            scan.cameras.append(CameraData(name, name=label, orthographic=ortho, fov=float(get_prop(cam, "field_of_view", default=90.0))))


def scan_open_level() -> Scan:
    scan = Scan()
    package = current_level()
    level_name = package.rsplit("/", 1)[-1] if package else "Untitled"
    scan.scope = f"Nível aberto ({level_name}) e todos os menus"
    collect_project(scan)
    collect_level(scan, level_name)
    collect_menus(scan, widget_blueprints_loaded(project_assets("WidgetBlueprint")))
    add_notices(scan, "Só foi analisado o nível aberto (e todos os menus).")
    return scan


def scan_whole_game() -> Optional[Scan]:
    if not unreal.EditorLoadingAndSavingUtils.save_dirty_packages_with_dialog(True, True):
        return None
    scan = Scan()
    collect_project(scan)
    original = current_level()
    levels = project_assets("World")
    subsystem = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    cancelled = False
    with unreal.ScopedSlowTask(len(levels) + 1, "INCLUX - Games Accessibility: a analisar o jogo todo...") as task:
        task.make_dialog(True)
        try:
            for a in levels:
                if task.should_cancel():
                    cancelled = True
                    break
                task.enter_progress_frame(1, f"Nível: {a.asset_name}")
                try:
                    if subsystem.load_level(str(a.package_name)):
                        collect_level(scan, str(a.asset_name))
                except Exception as error:
                    warn(f"Não foi possível abrir {a.package_name}: {error}")
            if not cancelled:
                task.enter_progress_frame(1, "Menus (Widget Blueprints)")
                collect_menus(scan, widget_blueprints_loaded(project_assets("WidgetBlueprint")))
        finally:
            if original.startswith("/Game") and current_level() != original:
                try:
                    subsystem.load_level(original)
                except Exception:
                    pass
    if cancelled:
        return None
    scan.scope = f"Jogo todo ({len(levels)} níveis e todos os menus)"
    add_notices(scan, "Foram analisados todos os níveis e menus da pasta Content.")
    return scan


def add_notices(scan: Scan, first: str) -> None:
    scan.notices.append(first + " Elementos criados pelo código com o jogo a correr não são vistos.")
    if (project_dir() / "Source").exists():
        scan.notices.append("Interfaces feitas só em C++ (Slate) não são analisadas.")


# ---------------------------------------------------------------- relatório

def report_path() -> Path:
    return project_dir() / REPORT_NAME


def run(whole_game: bool = False) -> None:
    scan = scan_whole_game() if whole_game else scan_open_level()
    if scan is None:
        unreal.EditorDialog.show_message(MENU_LABEL, "Análise cancelada. Nada foi alterado.", unreal.AppMsgType.OK)
        return
    findings = run_all(scan, log=warn)
    path = report_path()
    path.write_text(inclux_ga_report.build(scan, findings, unreal.SystemLibrary.get_game_name()), encoding="utf-8")
    log(f"Relatório criado: {path}")
    unreal.EditorDialog.show_message(MENU_LABEL, f"Relatório pronto ({scan.scope}).\n\n{inclux_ga_report.summary(findings)}\n\nO relatório vai abrir no navegador.", unreal.AppMsgType.OK)
    open_report()


def open_report() -> None:
    path = report_path()
    if path.exists():
        unreal.SystemLibrary.launch_url("file:///" + str(path).replace("\\", "/"))
    else:
        unreal.EditorDialog.show_message(MENU_LABEL, "Ainda não há relatório. Use primeiro «Check Open Scene».", unreal.AppMsgType.OK)


# ---------------------------------------------------------------- menu

MENU_ENTRIES = [
    ("INCLUXGames.CheckOpenScene", "Check Open Scene", "Analisa o nível aberto e todos os menus e abre o relatório.", "import inclux_ga_unreal as ga; ga.run()"),
    ("INCLUXGames.CheckWholeGame", "Check Whole Game", "Analisa todos os níveis e menus do projeto e abre o relatório.", "import inclux_ga_unreal as ga; ga.run(True)"),
    ("INCLUXGames.OpenReport", "Open Report", "Abre o último relatório.", "import inclux_ga_unreal as ga; ga.open_report()"),
]


def register_menu() -> None:
    menus = unreal.ToolMenus.get()
    menu = menus.extend_menu(MENU_PATH)
    menus.remove_section(MENU_PATH, MENU_SECTION)
    menu.add_section(MENU_SECTION, MENU_LABEL)
    try:  # inclux_ga_dev só existe na versão de desenvolvimento (ferramentas de teste da equipa)
        import inclux_ga_dev
        entries = MENU_ENTRIES + inclux_ga_dev.MENU_ENTRIES
    except ImportError:
        entries = MENU_ENTRIES
    for name, label, tooltip, command in entries:
        entry = unreal.ToolMenuEntry(name=name, type=unreal.MultiBlockType.MENU_ENTRY)
        entry.set_label(label)
        entry.set_tool_tip(tooltip)
        entry.set_string_command(unreal.ToolMenuStringCommandType.PYTHON, "", command)
        menu.add_menu_entry(MENU_SECTION, entry)
    menus.refresh_all_widgets()
    log("Menu criado em Window › INCLUX - Games Accessibility.")


register_menu()
