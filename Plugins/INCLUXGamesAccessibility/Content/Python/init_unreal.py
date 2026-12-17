"""Corrido pelo Unreal ao abrir o editor (qualquer init_unreal.py numa pasta Content/Python).

Importar o módulo do plugin cria o menu Window › INCLUX - Games Accessibility.
"""
import unreal

try:
    import inclux_ga_unreal  # noqa: F401  (cria o menu ao ser importado)
except Exception as error:  # o editor tem de continuar a funcionar mesmo que algo falhe
    unreal.log_error(f"[INCLUX - Games Accessibility] Não foi possível carregar o plugin: {error}")
