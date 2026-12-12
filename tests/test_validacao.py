from ipe.ai import validacao as V


def test_lista_e_textos():
    for k in ("vasos", "nodulos", "medsam2", "cefalometria", "elastografia", "calc_vascular", "composicao"):
        assert V.nao_validada(k)
    for k in ("densidade", "figado_rm", "enfisema", "abdome", "mpr", ""):
        assert not V.nao_validada(k)
    assert V.nota("vasos").endswith("Ainda não validada.") and V.nota("enfisema") == ""
    assert V.dica("Vasos", "vasos") == "Vasos — Ainda não validada." and V.dica("Densidade", "densidade") == "Densidade"

