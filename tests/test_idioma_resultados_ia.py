"""0.100.185: mensagens e tabelas OT das IAs no idioma do programa (o texto nasce em português)."""
import pytest

from ipe.core import i18n as I


@pytest.fixture
def ingles():
    antes = I.current()
    I.load("en")
    yield
    I.load(antes)


MSG_FIGADO = ("Fígado na RM pronto em 3.5 min — PDFF 10 %; R2* 46 s⁻¹ (ferro ≈ 1.4 mg Fe/g); fração de sinal (dupla eco) "
              "5.1 %; rigidez 2.3 kPa. Os números estão em Aplicações ▸ Achados de IA, para conferir antes do laudo; a "
              "máscara do fígado está na série “Fígado na RM · TotalSegmentator”.\n\nConfira: referência: PDFF ≥ 6.4% "
              "grau ≥ 1, ≥ 17.4% grau ≥ 2, ≥ 22.1% grau 3 (Tang et al., Radiology 2015) — texto de referência, não "
              "diagnóstico; ferro (LIC) pela calibração de Wood et al. (Blood 2005): LIC = 0.0254 · R2* (1.5 T) + 0.202 "
              "mg Fe/g de peso seco; estimativa, não diagnóstico; referência: LIC < 1.8 normal, 3.2–7 leve, 7–15 "
              "moderada, > 15 mg Fe/g grave; ROI automática: fígado do TotalSegmentator a ≥ 5 mm da borda, dentro da "
              "confiança do aparelho, sem os vasos grandes; referência: < 2.5 kPa normal; 2.5–2.9 normal ou "
              "inflamação; 2.9–3.5 estágio 1–2; 3.5–4.0 estágio 2–3; 4.0–5.0 estágio 3–4; > 5.0 estágio 4 ou cirrose "
              "(2D, 60 Hz — Venkatesh, Yin & Ehman, JMRI 2013) — texto de referência, não diagnóstico.")


def test_mensagem_do_figado_em_ingles(ingles):
    from ipe.ai.texto_tabela import M
    out = M(MSG_FIGADO)
    assert out.startswith("Liver MRI ready in 3.5 min — PDFF 10 %")
    assert "iron ≈ 1.4 mg Fe/g" in out and "\n\nCheck: reference: PDFF ≥ 6.4% grade ≥ 1" in out
    assert "dry weight" in out and "stage 4 or cirrhosis" in out
    for pt in ("Confira", "referência", "texto de referência", "fígado", "estágio", "peso seco"):
        assert pt not in out.split("“")[0] + out.split("”")[-1], pt


def test_tabela_e_laudo_em_ingles(ingles):
    from ipe.ai.texto_tabela import T
    from ipe.core.i18n import tr
    assert T("GORDURA HEPÁTICA (PDFF)") == "LIVER FAT (PDFF)"
    assert T("R2* 46 s⁻¹") .endswith("s-1")                         # a fonte da tabela não tem o "⁻¹"
    assert T("10.4 %") == "10.4 %"
    laudo = tr("- Escore de cálcio coronariano (Agatston): 120 — CAC-DRS A2/N1; cálcio coronariano moderado "
               "(SCCT/STR).\n- Cálcio coronariano, TCE (left main coronary artery): Agatston 12, volume 10 mm³.")
    assert "Coronary artery calcium score" in laudo and "- Coronary calcium, LM" in laudo
    assert tr("Fígado 1500 mL; Baço 150 mL") == "Liver 1500 mL; Spleen 150 mL"


def test_portugues_nao_muda():
    from ipe.ai.texto_tabela import M, T
    antes = I.current()
    I.load("pt-BR")
    try:
        assert M(MSG_FIGADO) == MSG_FIGADO and T("10.4 %") == "10.4 %"
    finally:
        I.load(antes)


def test_andamento_e_texto_ja_traduzido(ingles):
    from ipe.ai.texto_tabela import M
    from ipe.core.i18n import tr
    assert tr("Contando a partir de C2 na outra série") == "Counting from C2 on the other series"
    assert tr("vértebras (contagem a partir de C2)") == "vertebrae (count from C2)"
    ja = "5:38 — on CPU it takes a few minutes; you can keep working."
    assert M(ja) == ja                                  # traduzir de novo não estraga ("a few" ≠ "{} a {}")
    assert M("No servidor central: vasos") == "On the central server: vessels"
