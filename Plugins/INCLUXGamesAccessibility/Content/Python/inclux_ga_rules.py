"""INCLUX - Games Accessibility: as 28 regras básicas das Game Accessibility Guidelines (Unreal).

Este ficheiro não usa o Unreal: trabalha sobre os dados que o leitor (inclux_ga_unreal.py)
recolhe do projeto. Assim as regras podem ser testadas fora do Unreal.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, List, Optional

# ---------------------------------------------------------------- dados

ERROR, WARNING, TO_CONFIRM, CHECKLIST, PASS = 0, 1, 2, 3, 4
LABELS = {ERROR: "Erro", WARNING: "Aviso", TO_CONFIRM: "A confirmar", CHECKLIST: "Checklist", PASS: "Passa"}
CSS = {ERROR: "Error", WARNING: "Warning", TO_CONFIRM: "ToConfirm", CHECKLIST: "Checklist", PASS: "Pass"}


@dataclass
class Element:
    """Um elemento da interface (menus UMG) ou texto no mundo 3D."""
    kind: str                       # "Botão", "Texto", "Slider", "Texto 3D", ...
    path: str                       # onde está, ex.: "Menu WBP_Menu"
    name: str = ""                  # nome do elemento, ex.: "Jogar"
    interactive: bool = False
    selectable: bool = False        # widget do Unreal que recebe foco (Button, Slider, CheckBox...)
    focusable: bool = True          # Is Focusable ligado
    tint_only: bool = False         # estados (hovered/pressed) só mudam de cor
    rect: Optional[tuple] = None    # (x, y, largura, altura) em px num ecrã 1080p, se se souber
    group: str = ""                 # menu a que pertence (para as sobreposições)
    has_text: bool = False
    text: str = ""
    text_color: str = ""            # #RRGGBB (sRGB)
    font_size: float = 0            # tamanho como aparece no editor do Unreal (Font › Size)
    screen_px: float = -1           # tamanho num ecrã 1080p (px); -1 = não se sabe
    world_text: bool = False
    all_caps: bool = False
    text_width_px: float = 0
    background_kind: str = "none"   # none | solid | image | transparent
    background_color: str = ""
    background_path: str = ""


@dataclass
class Sound:
    path: str
    name: str = ""
    sound_name: str = ""
    is_3d: bool = False
    sound_class: str = ""
    hazard: bool = False
    visual_cue: bool = False


@dataclass
class CameraData:
    path: str
    name: str = ""
    orthographic: bool = False
    fov: float = 90.0


@dataclass
class Scan:
    elements: List[Element] = field(default_factory=list)
    sounds: List[Sound] = field(default_factory=list)
    cameras: List[CameraData] = field(default_factory=list)
    code: Dict[str, str] = field(default_factory=dict)      # ficheiro -> texto (C++ e nomes dentro dos Blueprints)
    sound_classes: List[str] = field(default_factory=list)
    speech_assets: List[str] = field(default_factory=list)  # sons de voz sem legendas
    speech_with_subtitles: List[str] = field(default_factory=list)
    has_xr: bool = False
    maps: List[str] = field(default_factory=list)
    default_map: str = ""
    mobile: bool = False
    remap_enabled: bool = False                              # Enhanced Input: user settings ligado
    notices: List[str] = field(default_factory=list)
    scope: str = ""


@dataclass
class Finding:
    rule_id: str
    rule_name: str
    severity: int
    title: str          # o problema em poucas palavras (título do grupo)
    item: str           # o elemento, ex.: Botão «Jogar» (ou "Todo o jogo")
    path: str = ""      # onde está
    detail: str = ""    # o que se mediu ou encontrou
    how_to_fix: str = ""
    why: str = ""
    source: str = ""


@dataclass
class Group:
    severity: int
    rule_id: str
    title: str
    why: str
    source: str
    items: List[Finding] = field(default_factory=list)


# ---------------------------------------------------------------- base

class Rule:
    id = ""
    name = ""
    gag_title = ""
    gag_value = ""
    why = ""

    def check(self, scan: Scan) -> Iterable[Finding]:
        raise NotImplementedError

    @property
    def source(self) -> str:
        text = f"Regra {self.id} das Game Accessibility Guidelines (nível básico): «{self.gag_title}»."
        return text + (" " + self.gag_value if self.gag_value else "")

    def make(self, item: str, path: str, severity: int, title: str, detail: str, how: str = "") -> Finding:
        return Finding(self.id, self.name, severity, title, item, path, detail, how,
                       "" if severity == PASS else self.why, self.source)

    def at(self, e: Element, severity: int, title: str, detail: str, how: str = "") -> Finding:
        return self.make(f"{e.kind} «{e.name or e.path}»", e.path, severity, title, detail, how)

    def project(self, severity: int, title: str, detail: str, how: str = "") -> Finding:
        return self.make("Todo o jogo", "", severity, title, detail, how)


class ChecklistRule(Rule):
    question = ""

    def check(self, scan):
        yield self.project(CHECKLIST, self.question, "")


def find_in_code(scan: Scan, pattern: str) -> Optional[str]:
    regex = re.compile(pattern, re.IGNORECASE)
    for name, text in scan.code.items():
        if regex.search(text):
            return name
    return None


def short(text: str, size: int = 40) -> str:
    text = (text or "").replace("\n", " ").strip()
    return text[:size] + "…" if len(text) > size else text


def label(e: Element) -> str:
    return "Este texto" if not (e.text or "").strip() else f"O texto «{short(e.text)}»"


def mostly_upper(text: str) -> bool:
    letters = [c for c in text or "" if c.isalpha()]
    return len(letters) >= 20 and sum(c.isupper() for c in letters) >= 0.9 * len(letters)


def chars_per_line(e: Element) -> int:
    if e.screen_px <= 0 or e.text_width_px <= 0:
        return 0
    return round(e.text_width_px / (e.screen_px * 0.5))


def fmt(value: float) -> str:
    return f"{value:.1f}".replace(".", ",")


# ---------------------------------------------------------------- contraste (fórmulas das WCAG)

def _lin(v: float) -> float:
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def contrast(a: str, b: str) -> float:
    la, lb = luminance(a), luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def suggest(text_hex: str, bg_hex: str, minimum: float = 4.5) -> str:
    target = (0, 0, 0) if luminance(bg_hex) > 0.18 else (255, 255, 255)
    h = text_hex.lstrip("#")
    start = [int(h[i:i + 2], 16) for i in (0, 2, 4)]
    for step in range(51):
        t = step / 50
        rgb = [round(s + (e - s) * t) for s, e in zip(start, target)]
        candidate = "#{:02X}{:02X}{:02X}".format(*rgb)
        if contrast(candidate, bg_hex) >= minimum:
            return candidate
    return "#{:02X}{:02X}{:02X}".format(*target)


def quote(e: Element) -> str:
    return f"«{short(e.text)}»"


# ================================================================ MOTOR

class GameSpeed(Rule):
    id, name = "M1", "Velocidade do jogo"
    gag_title = "Include an option to adjust the game speed"
    why = "Quem reage mais devagar ou tem pouca destreza precisa de mais tempo."

    def check(self, scan):
        where = find_in_code(scan, r"SetGlobalTimeDilation|CustomTimeDilation")
        if where:
            yield self.project(TO_CONFIRM, "Confirmar se o jogador pode escolher a velocidade", f"O jogo muda a velocidade em {where}.", "Confirme que essa opção aparece no menu.")
        else:
            yield self.project(WARNING, "Não há opção para jogar mais devagar", "Não encontrámos forma de mudar a velocidade do jogo.",
                               "Acrescente no menu uma opção de velocidade (por exemplo 50%, 75% e 100%) com o nó «Set Global Time Dilation». Se o jogo não depende de reflexos, ignore este ponto.")


class Haptics(Rule):
    id, name = "M2", "Vibração"
    gag_title = "Include toggle/slider for any haptics"
    why = "A vibração pode incomodar ou magoar algumas pessoas."

    def check(self, scan):
        where = find_in_code(scan, r"PlayForceFeedback|ClientPlayForceFeedback|PlayHapticEffect|ForceFeedbackEffect")
        if where:
            yield self.project(TO_CONFIRM, "Confirmar se a vibração se pode desligar", f"O jogo usa vibração em {where}.",
                               "Se não houver, acrescente no menu um botão para ligar e desligar a vibração.")
        else:
            yield self.project(PASS, "O jogo não usa vibração", "A regra não se aplica.")


class TargetSize(Rule):
    id, name = "M3", "Botões grandes e espaçados"
    gag_title = "Ensure interactive elements / virtual controls are large and well spaced, particularly on small or touch screens"
    gag_value = "Valor usado em telemóvel: pelo menos 0,96 cm."
    why = "Botões pequenos ou colados são difíceis de acertar para quem tem pouca precisão nas mãos."
    MOBILE_MIN_PX = 0.96 / 2.54 * 400  # 0,96 cm num telemóvel 1080p de cerca de 400 DPI

    def check(self, scan):
        targets = [e for e in scan.elements if e.interactive and e.rect]
        for e in targets:
            problem = False
            x, y, w, h = e.rect
            for o in targets:
                if o is e or o.group != e.group:
                    continue
                ox, oy, ow, oh = o.rect
                if x < ox + ow and ox < x + w and y < oy + oh and oy < y + h:
                    problem = True
                    if (e.name or e.path) < (o.name or o.path):
                        yield self.at(e, WARNING, "Botões sobrepostos", f"Está por cima de «{o.name or o.path}».",
                                      "No Designer do Widget Blueprint, afaste os dois e deixe espaço livre entre eles.")
            if scan.mobile and min(w, h) < self.MOBILE_MIN_PX:
                problem = True
                yield self.at(e, ERROR, "Botão pequeno demais para ecrã tátil",
                              f"Tem {w:.0f} × {h:.0f} px. Num telemóvel precisa de 0,96 cm (cerca de {self.MOBILE_MIN_PX:.0f} px).",
                              f"Aumente Size X e Size Y para pelo menos {self.MOBILE_MIN_PX:.0f}.")
            if not problem:
                yield self.at(e, PASS, "Botão sem sobreposições", f"{w:.0f} × {h:.0f} px." + ("" if scan.mobile else " A GAG só dá um tamanho mínimo para ecrãs táteis."))


class Sensitivity(Rule):
    id, name = "M4", "Sensibilidade dos controlos"
    gag_title = "Include an option to adjust the sensitivity of controls"
    why = "Quem tem tremores ou pouca amplitude de movimento precisa de controlos mais ou menos sensíveis."

    def check(self, scan):
        look = find_in_code(scan, r"AddControllerYawInput|AddControllerPitchInput|IA_Look|LookAction")
        if not look:
            yield self.project(PASS, "Sem câmara controlada por rato ou analógico", "A regra provavelmente não se aplica.")
            return
        option = find_in_code(scan, r"sensitiv|sensibilidade")
        if option:
            yield self.project(TO_CONFIRM, "Confirmar se a sensibilidade se pode ajustar", f"A câmara usa rato ou analógico ({look}) e há referências a sensibilidade ({option}).",
                               "Confirme que essa opção aparece no menu.")
        else:
            yield self.project(WARNING, "Não há opção de sensibilidade da câmara", f"A câmara usa rato ou analógico ({look}).",
                               "Acrescente no menu um slider de sensibilidade e multiplique por ele o valor que entra em «Add Controller Yaw Input» e «Add Controller Pitch Input».")


class SameInput(Rule):
    id, name = "M5", "Menus com o mesmo comando do jogo"
    gag_title = "Ensure that all areas of the user interface can be accessed using the same input method as the gameplay"
    why = "Quem joga com teclado, comando ou um controlo adaptado tem de conseguir usar os menus sem rato."

    def check(self, scan):
        selectables = [e for e in scan.elements if e.selectable]
        for e in selectables:
            if not e.focusable:
                yield self.at(e, ERROR, "Não se chega a este elemento com teclado ou comando", "«Is Focusable» está desligado.",
                              "No Designer, selecione o elemento e ligue Interaction › Is Focusable.")
        if selectables and not find_in_code(scan, r"SetUserFocus|SetKeyboardFocus|SetFocus"):
            yield self.project(WARNING, "Nenhum botão fica selecionado quando o menu abre", "Com teclado ou comando, o jogador não sabe por onde começar.",
                               "No Widget Blueprint, no evento «Construct», use o nó «Set User Focus» no primeiro botão.")
        clicks = find_in_code(scan, r"ReceiveActorOnClicked|ActorOnClicked|OnInputTouchBegin")
        if clicks:
            yield self.project(WARNING, "Objetos que só funcionam com rato ou toque", f"Há objetos do jogo que respondem a cliques ({clicks}).",
                               "Garanta que essas ações também se fazem com uma tecla ou com o comando.")


class SimpleControls(ChecklistRule):
    id, name = "M6", "Controlos simples"
    gag_title = "Ensure controls are as simple as possible, or provide a simpler alternative"
    why = "Combinações de teclas, carregar muitas vezes ou manter carregado afastam quem tem pouca destreza."
    question = "Os controlos são simples (sem combinações de teclas, sem carregar muitas vezes, sem manter carregado)?"


class Remap(Rule):
    id, name = "M7", "Controlos configuráveis"
    gag_title = "Allow controls to be remapped / reconfigured"
    why = "Quem joga só com uma mão ou com um controlo adaptado precisa de escolher as teclas."

    def check(self, scan):
        fixed = find_in_code(scan, r"K2Node_InputKey|InputKeyEvent|IsInputKeyDown|WasInputKeyJustPressed")
        remap = scan.remap_enabled or find_in_code(scan, r"MapPlayerKey|PlayerMappableKeySettings|EnhancedInputUserSettings")
        if fixed:
            yield self.project(WARNING, "Teclas fixas: o jogador não as pode mudar", f"Há eventos de tecla fixa ({fixed}).",
                               "Use Input Actions do Enhanced Input em vez de eventos de tecla, e um ecrã para mudar as teclas (Player Mappable Key Settings).")
        if remap:
            yield self.project(TO_CONFIRM, "Confirmar se todas as teclas se podem mudar", "O projeto tem sinais de que as teclas se podem mudar.",
                               "Confirme que todas as ações aparecem no ecrã de controlos.")
        if not fixed and not remap:
            yield self.project(TO_CONFIRM, "Confirmar se o jogador pode escolher as teclas", "Não encontrámos teclas fixas nem forma de as mudar.",
                               "Confirme como o jogo lê as teclas e se há um ecrã para as mudar.")


# ================================================================ COGNITIVE

class Flicker(ChecklistRule):
    id, name = "C1", "Imagens a piscar"
    gag_title = "Avoid flickering images and repetitive patterns"
    why = "Luzes a piscar e padrões repetidos podem provocar crises de epilepsia, enjoo ou dores de cabeça."
    question = "O jogo evita luzes ou imagens a piscar depressa e padrões de riscas? (O plugin ainda não consegue ver isto.)"


class OwnPace(ChecklistRule):
    id, name = "C2", "Textos ao próprio ritmo"
    gag_title = "Allow players to progress through text prompts at their own pace"
    why = "Quem lê devagar ou tem dislexia precisa de tempo para ler."
    question = "Os textos e diálogos esperam que o jogador carregue num botão, em vez de desaparecerem sozinhos?"


class Tutorial(ChecklistRule):
    id, name = "C3", "Tutorial interativo"
    gag_title = "Include interactive tutorials"
    why = "Aprender a jogar fazendo é mais fácil do que ler instruções."
    question = "O jogo ensina os controlos a jogar, e não só com um texto ou uma imagem?"


class SimpleLanguage(Rule):
    id, name = "C4", "Linguagem simples"
    gag_title = "Use simple clear language"
    gag_value = "A GAG não dá números: o limite de 20 palavras por frase é da INCLUX."
    why = "Frases longas e palavras difíceis afastam quem tem dificuldades de leitura, crianças e quem joga noutra língua."
    LONG = 20

    def check(self, scan):
        for e in scan.elements:
            if not e.has_text or not e.text.strip():
                continue
            longest = max((len(re.findall(r"\w+", s)) for s in re.split(r"[.!?;:\n]+", e.text)), default=0)
            if longest > self.LONG:
                yield self.at(e, TO_CONFIRM, "Frases longas", f"{quote(e)} tem uma frase com {longest} palavras.",
                              "Divida em frases curtas e troque palavras difíceis por palavras do dia a dia.")
        yield self.project(CHECKLIST, "Os textos usam palavras simples e frases curtas?", "Peça a alguém de fora da equipa para ler os textos do jogo.")


class QuickStart(Rule):
    id, name = "C5", "Começar a jogar depressa"
    gag_title = "Allow the game to be started without the need to navigate through multiple levels of menus"
    why = "Muitos menus seguidos cansam e confundem."

    def check(self, scan):
        start = scan.default_map.rsplit("/", 1)[-1].split(".")[0] if scan.default_map else "não definido"
        n = len(scan.maps)
        yield self.project(TO_CONFIRM, "Quantos ecrãs até começar a jogar?", f"O jogo começa no nível «{start}» e o projeto tem {n} {'nível' if n == 1 else 'níveis'}.",
                           "Confirme que se começa a jogar depressa. Se houver vários menus antes, ponha um botão «Jogar» logo no primeiro ecrã.")


class TextFormatting(Rule):
    id, name = "C6", "Formatação do texto"
    gag_title = "Use simple clear text formatting"
    gag_value = "Valores usados: texto longo em maiúsculas e minúsculas, alinhado à esquerda, com cerca de 70 caracteres por linha."
    why = "Texto todo em maiúsculas ou com linhas muito compridas é mais difícil de ler, sobretudo para quem tem dislexia."

    def check(self, scan):
        for e in scan.elements:
            if not e.has_text or not e.text.strip():
                continue
            long_text = len(e.text.strip()) >= 40
            problem = False
            if long_text and (e.all_caps or mostly_upper(e.text)):
                problem = True
                yield self.at(e, WARNING, "Texto longo todo em maiúsculas", f"{quote(e)} está todo em maiúsculas.",
                              "No Text Block, em Transform Policy, escolha None." if e.all_caps else "Escreva em maiúsculas e minúsculas, como numa frase normal.")
            chars = chars_per_line(e)
            if long_text and chars > 70 and len(e.text) > 70:
                problem = True
                yield self.at(e, WARNING, "Linhas de texto demasiado compridas", f"{quote(e)} tem linhas com cerca de {chars} caracteres. O ideal são cerca de 70.",
                              "Reduza Size X da caixa de texto, ou use Wrap Text At.")
            if long_text and not problem:
                yield self.at(e, PASS, "Texto bem formatado", f"{quote(e)}: maiúsculas e minúsculas e linhas com tamanho adequado.")


class FontSize(Rule):
    id, name = "C7", "Tamanho do texto"
    gag_title = "Use an easily readable default font size"
    gag_value = "Valor usado: pelo menos 28 px num ecrã 1080p."
    why = "Texto pequeno é difícil de ler para quem vê mal, para quem joga longe do ecrã e em ecrãs pequenos."
    MIN = 28.0

    def check(self, scan):
        for e in scan.elements:
            if not e.has_text:
                continue
            if not e.text.strip():
                yield self.at(e, TO_CONFIRM, "Texto que só é escrito durante o jogo", "Está vazio no editor, por isso não dá para medir.",
                              "Ponha o jogo a correr e confirme que tem pelo menos 28 px.")
            elif e.world_text or e.screen_px < 0:
                yield self.at(e, TO_CONFIRM, "Texto no cenário 3D: medir o tamanho com o jogo a correr", f"{quote(e)} muda de tamanho com a distância da câmara.",
                              "Ponha o jogo a correr, afaste-se o mais possível e confirme que o texto tem pelo menos 28 px de altura.")
            elif e.screen_px < self.MIN - 0.5:
                ratio = e.screen_px / e.font_size if e.font_size > 0 else 1.0
                needed = int(-(-self.MIN // ratio)) if ratio > 0 else int(self.MIN)
                yield self.at(e, ERROR, "Texto demasiado pequeno", f"{quote(e)} tem {e.screen_px:.0f} px. Precisa de 28 px.",
                              f"No Text Block, em Appearance › Font › Size, mude de {e.font_size:.0f} para {needed}.")
            else:
                yield self.at(e, PASS, "Texto com tamanho suficiente", f"{quote(e)} tem {e.screen_px:.0f} px.")


# ================================================================ VISION

class Contrast(Rule):
    id, name = "V1", "Contraste do texto"
    gag_title = "Provide high contrast between text/UI and background"
    gag_value = "Valor usado: pelo menos 4,5 para 1."
    why = "Com pouco contraste, o texto não se lê bem, sobretudo para quem vê mal ou tem daltonismo, e com sol ou reflexos no ecrã."
    MIN = 4.5
    BY_HAND = "Ponha o jogo a correr, tire uma captura do ecrã e meça o contraste com o Colour Contrast Analyser (gratuito). Tem de dar pelo menos 4,5 para 1."

    def check(self, scan):
        for e in scan.elements:
            if not e.has_text or not e.text.strip() or not e.text_color:
                continue
            q = quote(e)
            if e.world_text:
                yield self.at(e, TO_CONFIRM, "Texto no cenário 3D: medir o contraste com o jogo a correr", f"Atrás de {q} está o cenário, que muda.", self.BY_HAND)
            elif e.background_kind == "none":
                yield self.at(e, TO_CONFIRM, "Texto sem fundo, por cima do jogo", f"Atrás de {q} está o jogo, que muda de cor.",
                              "Ponha o texto dentro de um Border com cor lisa, ou confirme à mão. " + self.BY_HAND)
            elif e.background_kind == "image":
                yield self.at(e, TO_CONFIRM, "Texto por cima de uma imagem", f"Atrás de {q} está uma imagem ({e.background_path}), com várias cores.", self.BY_HAND)
            elif e.background_kind == "transparent":
                yield self.at(e, TO_CONFIRM, "Texto por cima de um fundo transparente", f"O fundo de {q} ({e.background_path}) deixa ver o que está por trás.",
                              "Torne o fundo opaco (A = 1 na cor), ou confirme à mão. " + self.BY_HAND)
            else:
                ratio = contrast(e.text_color, e.background_color)
                if ratio < self.MIN:
                    yield self.at(e, ERROR, "Pouco contraste entre o texto e o fundo", f"{q} tem {fmt(ratio)} para 1. Precisa de 4,5 para 1.",
                                  f"No Text Block, em Appearance › Color and Opacity, escreva no campo Hex sRGB {suggest(e.text_color, e.background_color)[1:]} (agora é {e.text_color[1:]}). "
                                  f"Ou mude a cor do fundo em «{e.background_path}».")
                else:
                    yield self.at(e, PASS, "Contraste suficiente", f"{q} tem {fmt(ratio)} para 1.")


class VrComfort(Rule):
    id, name = "V2", "Enjoo em realidade virtual"
    gag_title = "Avoid VR simulation sickness triggers"
    why = "Andar sem mexer o corpo, em realidade virtual, pode provocar enjoo e tonturas."

    def check(self, scan):
        if not scan.has_xr:
            yield self.project(PASS, "O jogo não usa realidade virtual", "A regra não se aplica.")
            return
        comfort = find_in_code(scan, r"Teleport|Vignette|SnapTurn|comfort|conforto")
        yield self.project(TO_CONFIRM, "Confirmar as opções de conforto em realidade virtual",
                           f"Há sinais de opções de conforto ({comfort})." if comfort else "Não encontrámos opções de conforto.",
                           "Ofereça teletransporte, rodar aos saltos e escurecer as bordas ao andar.")


class FieldOfView(Rule):
    id, name = "V3", "Campo de visão"
    gag_title = "If the game uses field of view (3D engine only), set an appropriate default for the expected viewing environment"
    gag_value = "A GAG não dá um valor."
    why = "Um campo de visão desadequado provoca enjoo e dificulta ver o que se passa."

    def check(self, scan):
        cams = [c for c in scan.cameras if not c.orthographic]
        for c in cams:
            yield self.make(f"Câmara «{c.name or c.path}»", c.path, TO_CONFIRM, "Confirmar o campo de visão", f"Tem {c.fov:.0f}° (horizontal).",
                            "Confirme que é confortável. Se puder, ponha no menu uma opção para o mudar.")
        if not cams:
            yield self.project(TO_CONFIRM, "Confirmar o campo de visão", "Não há câmaras no nível: a câmara deve ser criada pela personagem quando o jogo começa.",
                               "Veja o Field of View da câmara no Blueprint da personagem.")


class ColourAlone(Rule):
    id, name = "V4", "Informação só por cor"
    gag_title = "Ensure no essential information is conveyed by a fixed colour alone"
    why = "Quem tem daltonismo pode não distinguir as cores."

    def check(self, scan):
        names = [e.name or e.path for e in scan.elements if e.selectable and e.tint_only]
        if names:  # agrupados numa só linha, para não encher o relatório
            more = "…" if len(names) > 10 else ""
            yield self.project(TO_CONFIRM, "Elementos que só mudam de cor quando ficam selecionados", f"{len(names)}: {', '.join(names[:10])}{more}.",
                               "Confirme que se vê qual está selecionado sem depender da cor. Se não, em Style use imagens diferentes em Hovered e Pressed, ou junte um contorno ou uma seta.")
        yield self.project(CHECKLIST, "Há informação importante dada só pela cor?", "Por exemplo: equipas, itens, perigos ou mapas. Se sim, junte uma forma, um ícone ou um texto.")


# ================================================================ HEARING

SUBTITLE = re.compile(r"subtit|caption|legenda", re.IGNORECASE)


def is_subtitle(e: Element) -> bool:
    return e.has_text and bool(SUBTITLE.search(e.name + " " + e.path))


class SubtitleStyle(Rule):
    id, name = "A1", "Legendas fáceis de ler"
    gag_title = "If any subtitles / captions are used, present them in a clear, easy to read way"
    gag_value = "Valores usados: pelo menos 46 px num ecrã 1080p, fundo atrás do texto e até 40 caracteres por linha."
    why = "Quem não ouve depende das legendas, e só as lê se forem grandes e tiverem fundo."

    def check(self, scan):
        for e in scan.elements:
            if not is_subtitle(e):
                continue
            ok = True
            if 0 < e.screen_px < 45.5:
                ok = False
                ratio = e.screen_px / e.font_size if e.font_size > 0 else 1.0
                yield self.at(e, ERROR, "Legenda pequena demais", f"Tem {e.screen_px:.0f} px. Precisa de 46 px.",
                              f"Em Appearance › Font › Size, mude de {e.font_size:.0f} para {int(-(-46 // ratio))}.")
            if e.background_kind == "none":
                ok = False
                yield self.at(e, WARNING, "Legenda sem fundo", "Fica por cima do jogo e pode perder-se.",
                              "Ponha a legenda dentro de um Border escuro (por exemplo, preto com A = 0,7).")
            chars = chars_per_line(e)
            if chars > 40:
                ok = False
                yield self.at(e, WARNING, "Linhas de legenda compridas demais", f"Cabem cerca de {chars} caracteres por linha. O máximo são 40.",
                              "Reduza Size X, ou use Wrap Text At e divida as falas em legendas mais curtas.")
            if e.all_caps or mostly_upper(e.text):
                ok = False
                yield self.at(e, WARNING, "Legenda em maiúsculas", "Está toda em maiúsculas.", "Escreva em maiúsculas e minúsculas.")
            if ok:
                yield self.at(e, PASS, "Legenda fácil de ler", "Tamanho, fundo e comprimento das linhas adequados.")


class SoundAlone(Rule):
    id, name = "A2", "Informação só por som"
    gag_title = "Ensure no essential information is conveyed by sounds alone"
    why = "Quem não ouve, ou joga sem som, perde o que só chega pelo som."

    def check(self, scan):
        hazards = [s for s in scan.sounds if s.hazard]
        for s in hazards:
            item = f"Som «{s.name or s.path}»"
            if not s.is_3d:
                yield self.make(item, s.path, ERROR, "Som de perigo sem direção", "Ouve-se igual em todo o lado: não diz de onde vem o perigo.",
                                "No componente de áudio, em Attenuation, ligue Override Attenuation (ou escolha um Attenuation Settings).")
            if not s.visual_cue:
                yield self.make(item, s.path, WARNING, "Som de perigo sem sinal visual", "Não tem nada visível no mesmo ator (modelo, partículas ou luz).",
                                "Junte um sinal visual ao perigo, por exemplo um ícone ou um brilho.")
            else:
                yield self.make(item, s.path, TO_CONFIRM, "Confirmar o sinal visual do perigo", "Tem um objeto visível no mesmo ator.",
                                "Confirme que esse sinal dá a mesma informação que o som.")
        if not hazards and scan.sounds:
            n = len(scan.sounds)
            yield self.project(TO_CONFIRM, "Sons importantes não marcados", f"Há {n} {'som' if n == 1 else 'sons'} no nível, mas nenhum marcado como perigo.",
                               "Dê a Tag «Hazard» (Details › Actor › Tags) aos atores com sons de perigo, para o plugin os verificar.")
        yield self.project(CHECKLIST, "O que se ouve também se vê?", "Perigos, inimigos a chegar e falas também aparecem no ecrã?")


class VolumeControls(Rule):
    id, name = "A3", "Volumes separados"
    gag_title = "Provide separate volume controls or mutes for effects, speech and background / music"
    why = "Quem ouve mal precisa de baixar a música para perceber as falas e os efeitos."
    MUSIC = re.compile(r"music|música|musica|bgm", re.IGNORECASE)
    EFFECTS = re.compile(r"sfx|effect|efeito|fx", re.IGNORECASE)
    VOICE = re.compile(r"voice|voz|dialog|fala|speech", re.IGNORECASE)

    def check(self, scan):
        if not scan.sounds and not scan.sound_classes:
            yield self.project(PASS, "Ainda não há sons", "A regra não se aplica para já.")
            return
        if not scan.sound_classes:
            yield self.project(ERROR, "Não é possível baixar a música sem baixar o resto", "O jogo tem sons, mas não tem Sound Classes.",
                               "1) Crie três Sound Classes: Música, Efeitos e Vozes. 2) Crie um Sound Mix. 3) Em cada som, escolha a Sound Class. "
                               "4) Ponha no menu um slider para cada uma, com o nó «Set Sound Mix Class Override».")
            return
        missing = [n for n, rx in (("música", self.MUSIC), ("efeitos", self.EFFECTS), ("vozes", self.VOICE)) if not any(rx.search(c) for c in scan.sound_classes)]
        if missing:
            yield self.project(WARNING, "Faltam grupos de volume", f"Não há Sound Class para: {', '.join(missing)}.",
                               "Crie uma Sound Class para cada tipo de som: Música, Efeitos e Vozes.")
        for s in scan.sounds:
            if not s.sound_class:
                yield self.make(f"Som «{s.name or s.path}»", s.path, WARNING, "Sons sem grupo de volume", "Não tem Sound Class.",
                                "Abra o som e, em Sound Class, escolha Música, Efeitos ou Vozes.")
        if find_in_code(scan, r"SetSoundMixClassOverride|SetSoundClassVolume|PushSoundMixModifier"):
            yield self.project(TO_CONFIRM, "Confirmar os controlos de volume", "O jogo muda volumes de Sound Classes.",
                               "Confirme que há um controlo para música, efeitos e vozes.")
        else:
            yield self.project(WARNING, "Não há controlos de volume no menu", "Nenhum Blueprint muda os volumes das Sound Classes.",
                               "Ponha no menu um slider para cada Sound Class, com o nó «Set Sound Mix Class Override».")


class SpeechSubtitles(Rule):
    id, name = "A4", "Legendas nas falas"
    gag_title = "Provide subtitles for all important speech"
    why = "Sem legendas, quem não ouve perde a história e as instruções."

    def check(self, scan):
        in_level = [s for s in scan.sounds if re.search(r"voice|voz|dialog|fala|speech|narra|vo_", f"{s.sound_name} {s.name} {s.path}", re.IGNORECASE)]
        if not scan.speech_assets and not scan.speech_with_subtitles and not in_level:
            yield self.project(PASS, "Não encontrámos falas", "A regra não se aplica para já.")
            return
        for name in scan.speech_assets:
            yield self.make(f"Som «{name}»", "", WARNING, "Falas sem legendas", "Este som de voz não tem legendas.",
                            "Abra o Sound Wave e preencha Subtitles, ou mostre a fala num texto de legenda.")
        if scan.speech_with_subtitles or any(is_subtitle(e) for e in scan.elements):
            yield self.project(TO_CONFIRM, "Confirmar que todas as falas têm legenda", "Há falas e há legendas.",
                               "Confirme que todas as falas importantes aparecem escritas.")
        elif not scan.speech_assets:
            yield self.project(WARNING, "Falas sem legendas", "Há falas no nível, mas não encontrámos legendas.",
                               "Preencha Subtitles nos Sound Waves das falas, ou mostre-as num texto com «Legenda» no nome.")


# ================================================================ SPEECH E GENERAL

class SpeechInput(Rule):
    id, name = "S1", "Voz não obrigatória"
    gag_title = "Ensure that speech input is not required, and included only as a supplementary / alternative input method"
    why = "Quem não fala, ou tem uma fala pouco clara, não consegue jogar se a voz for obrigatória."

    def check(self, scan):
        mic = find_in_code(scan, r"AudioCapture|VoiceCapture|SpeechRecogni|StartRecordingOutput")
        if mic:
            yield self.project(TO_CONFIRM, "Confirmar que a voz não é obrigatória", f"O jogo usa o microfone ({mic}).",
                               "Confirme que tudo o que se faz com a voz também se faz com um botão.")
        else:
            yield self.project(PASS, "O jogo não usa o microfone", "A regra não se aplica.")


class Feedback(ChecklistRule):
    id, name = "G1", "Pedir opinião sobre acessibilidade"
    gag_title = "Solicit accessibility feedback"
    why = "Só quem tem as dificuldades sabe dizer o que funciona."
    question = "A equipa pediu opinião a jogadores com incapacidade?"


class SavedSettings(Rule):
    id, name = "G2", "Opções guardadas"
    gag_title = "Ensure that all settings are saved/remembered"
    why = "Voltar a configurar tudo cada vez que se joga cansa, sobretudo quem precisa de muitas opções."

    def check(self, scan):
        if not [e for e in scan.elements if e.kind in ("Slider", "Caixa de seleção", "Lista")]:
            yield self.project(PASS, "Ainda não há opções nos menus", "A regra não se aplica para já.")
            return
        save = find_in_code(scan, r"SaveGameToSlot|AsyncSaveGameToSlot|SaveSettings|SaveConfig|ApplySettings")
        if save:
            yield self.project(TO_CONFIRM, "Confirmar que as opções ficam guardadas", f"O jogo guarda dados ({save}).",
                               "Feche e abra o jogo e confirme que as opções se mantêm.")
        else:
            yield self.project(WARNING, "As opções não ficam guardadas", "Há opções nos menus, mas nenhum Blueprint guarda dados.",
                               "Crie um Save Game com as opções; use «Save Game to Slot» quando mudam e «Load Game from Slot» ao abrir o jogo.")


class InGameInfo(Rule):
    id, name = "G3", "Informação de acessibilidade no jogo"
    gag_title = "Provide details of accessibility features in-game"
    why = "Os jogadores só usam as opções de acessibilidade se souberem que existem."

    def check(self, scan):
        found = next((e for e in scan.elements if e.has_text and re.search("acessibilidade|accessibility", e.text, re.IGNORECASE)), None)
        if found:
            yield self.at(found, TO_CONFIRM, "Confirmar a informação de acessibilidade", "Há um texto sobre acessibilidade.",
                          "Confirme que o jogo explica as opções de acessibilidade que tem.")
        else:
            yield self.project(WARNING, "O jogo não fala das suas opções de acessibilidade", "Não encontrámos nenhum texto sobre acessibilidade.",
                               "Acrescente no menu uma secção «Acessibilidade» com as opções que existem.")


class PackagingInfo(ChecklistRule):
    id, name = "G4", "Informação de acessibilidade na página do jogo"
    gag_title = "Provide details of accessibility features on packaging and/or website"
    why = "Quem tem uma incapacidade precisa de saber, antes de descarregar, se vai conseguir jogar."
    question = "A página do jogo (por exemplo no itch.io) diz que opções de acessibilidade tem?"


class Difficulty(Rule):
    id, name = "G5", "Níveis de dificuldade"
    gag_title = "Offer a wide choice of difficulty levels"
    why = "Escolher a dificuldade deixa jogar quem tem menos destreza ou se cansa depressa."

    def check(self, scan):
        found = next((e for e in scan.elements if e.has_text and re.search(r"f[aá]cil|dif[ií]cil|dificuldade|easy|hard|difficulty", e.text, re.IGNORECASE)), None)
        if found:
            yield self.at(found, TO_CONFIRM, "Confirmar os níveis de dificuldade", "Há um texto sobre dificuldade.",
                          "Confirme que há vários níveis, incluindo um muito fácil.")
        else:
            yield self.project(WARNING, "Não há níveis de dificuldade", "Não encontrámos escolha de dificuldade.",
                               "Ofereça pelo menos um nível mais fácil (mais tempo, menos inimigos ou mais vidas).")


ALL_RULES: List[Rule] = [
    GameSpeed(), Haptics(), TargetSize(), Sensitivity(), SameInput(), SimpleControls(), Remap(),
    Flicker(), OwnPace(), Tutorial(), SimpleLanguage(), QuickStart(), TextFormatting(), FontSize(),
    Contrast(), VrComfort(), FieldOfView(), ColourAlone(),
    SubtitleStyle(), SoundAlone(), VolumeControls(), SpeechSubtitles(),
    SpeechInput(),
    Feedback(), SavedSettings(), InGameInfo(), PackagingInfo(), Difficulty(),
]


def run_all(scan: Scan, log: Callable[[str], None] = print) -> List[Finding]:
    findings: List[Finding] = []
    order = {r.id: i for i, r in enumerate(ALL_RULES)}
    for rule in ALL_RULES:
        try:
            findings.extend(rule.check(scan))
        except Exception as error:  # uma regra com erro não pode parar as outras
            log(f"[INCLUX - Games Accessibility] A regra {rule.id} falhou: {error}")
    findings.sort(key=lambda f: (f.severity, order[f.rule_id]))
    return findings


def group(findings: List[Finding]) -> List[Group]:
    """Junta os resultados com a mesma gravidade, regra e título."""
    groups: List[Group] = []
    index: Dict[tuple, Group] = {}
    for f in findings:
        key = (f.severity, f.rule_id, f.title)
        if key not in index:
            index[key] = Group(f.severity, f.rule_id, f.title, f.why, f.source)
            groups.append(index[key])
        index[key].items.append(f)
    return groups
