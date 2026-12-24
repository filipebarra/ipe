"""Catálogo central de ações do viewer.

Cada ação tem um identificador fixo, um nome e um grupo. O atalho de teclado é escolhido pelo
usuário em Preferências ▸ Atalhos de teclado e fica em settings.json -> "shortcuts".

**Até a 0.100.175 a lista de atalhos vinha quase vazia** (0.65, pedido dele: "remova todos os atalhos,
eu vou ajustar aos poucos"). Só vêm configuradas as teclas que ele pediu, em `PADROES`. Tecla de
fábrica que ele não escolheu é tecla que atrapalha: num programa de 75 ações, 70 atalhos de
fábrica significam 70 teclas que disparam algo sem ele saber. O catálogo continua inteiro — o que
está vazio é o atalho, e cada ação continua alcançável por menu e por barra.
"""

from __future__ import annotations

# Atalhos de fábrica. Até a 0.100.175 eram só os seis que ele pediu; na 0.100.176 (pedido D5: "crie a lista de
# atalhos, considerando o que é mais usado, com o inglês como padrão — window (W), e não janela") entrou a
# lista abaixo. As letras seguem o nome em inglês da ação (W = Window, Z = Zoom, P = Pan, S = Stack…), como no
# OsiriX/Horos e no Weasis, valem igual nos três idiomas e repetem o mapa que era o padrão até a 0.64 (o guia o
# guardava como "sugestão"), para quem já se acostumou. Ficam de fora as teclas que já têm dono: 0–9 (janelas
# prontas no quadro), ↑↓ PgUp PgDn Home End (cortes), Del e Esc (medidas), F9 (ditado) e as do programa
# (Ctrl+I importar, Ctrl+P filme, Ctrl+Shift+P impressões, Ctrl+B banco, Ctrl+Shift+F PACS, Ctrl+Q, Ctrl+,).
PADROES: dict[str, str] = {
    # ferramentas do botão esquerdo
    "tool.wl": "W",              # Window/level
    "tool.zoom": "Z",            # Zoom
    "tool.pan": "P",             # Pan
    "tool.scroll": "S",          # Stack (rolar cortes)
    "tool.measure": "M",         # Measure (régua)
    "tool.angle": "A",           # Angle
    "tool.cobb": "Shift+C",      # Cobb
    "tool.ellipse": "E",         # Ellipse ROI
    "tool.rect": "Shift+E",      # ROI retangular
    "tool.polygon": "G",         # polyGon / livre
    "tool.probe": "V",           # Value (valor do pixel)
    "tool.arrow": "Shift+A",     # Arrow
    "tool.text": "T",            # Text
    "tool.cross": "X",           # cursor 3D (cruz)
    "tool.loupe": "U",           # loUpe
    "tool.grow": "Shift+V",      # Volume: segmentar 3D
    "tool.oblique": "O",         # Oblique MPR
    "annot.prev": ",",           # imagem anterior com medida
    "annot.next": ".",           # imagem seguinte com medida
    "marca.prev": "Alt+,",       # 0.100.178: imagem marcada anterior (chave, medida ou IA)
    "marca.next": "Alt+.",       # 0.100.178: próxima imagem marcada
    "tool.laser": "L",           # 0.100.178: Laser (apresentação)
    "tool.traco": "Shift+L",     # 0.100.178: traço que some (Line)
    # imagem
    "view.invert": "I",          # Invert
    "view.fit": "F",             # Fit
    "view.reset": "R",           # Reset
    "view.cine": "C",            # Cine
    "view.histogram": "H",       # Histogram
    "view.rotate_cw": "Alt+R",   # Rotate
    "view.rotate_ccw": "Alt+Shift+R",
    "view.flip_h": "Alt+H",      # flip Horizontal
    "view.flip_v": "Alt+V",      # flip Vertical
    "view.anonymize": "Shift+H",  # Hide: ocultar dados do paciente
    "overlay.toggle": "Shift+I",  # Information de outros sistemas: CAD/IA
    "view.letra_maior": "Ctrl+=",
    "view.letra_menor": "Ctrl+-",
    "view.copy": "Ctrl+C",       # a imagem do quadro, como está na tela, para a área de transferência (0.99.9)
    # séries, MPR, dinâmica, sincronização
    "series.prev": "[",
    "series.next": "]",
    "mpr.toggle": "Shift+M",     # MPR
    "view.3d": "Ctrl+3",         # 3D
    "dyn.open": "Shift+D",       # Dynamic
    "phase.next": "Shift+Right",  # fase da dinâmica (as setas sozinhas são das etapas da mamografia)
    "phase.prev": "Shift+Left",
    "sync.auto": "Shift+S",      # Sync
    "sync.window": "Shift+W",    # sync Window
    "sync.zoom": "Shift+Z",      # sync Zoom
    "view.reflines": "Shift+R",  # Reference lines
    # imagens-chave, exames, laudo, filme
    "key.toggle": "K",           # Key image
    "key.show": "Shift+K",
    "key.gravar": "Ctrl+S",      # Save: KO + GSPS no exame
    "study.priors": "Shift+P",   # Priors
    "study.export": "Ctrl+E",    # Export
    "report.open": "Ctrl+R",     # Report
    "film.add": "F1",            # a imagem do quadro vai para o filme (no visualizador F1 é do filme)
    "film.series": "F2",         # a série do quadro no filme (inteira / intervalo)
    # mamografia
    "mg.quad_next": "Q",         # zoom por quadrante da mama; cada Q vai para o próximo, em ciclo
    "mg.quad_prev": "Shift+Q",
    "mg.next": "Right",          # → próxima etapa do protocolo de mamografia
    "mg.prev": "Left",           # ← etapa anterior
    "mg.tomo": "Shift+T",        # 2D ↔ Tomosynthesis
}

# (id, nome exibido, grupo)
CATALOGO: list[tuple[str, str, str]] = [
    ("tool.wl", "Ferramenta: janela/nível", "Ferramentas"),
    ("tool.zoom", "Ferramenta: zoom", "Ferramentas"),
    ("tool.pan", "Ferramenta: pan", "Ferramentas"),
    ("tool.scroll", "Ferramenta: rolar cortes", "Ferramentas"),
    ("tool.measure", "Ferramenta: régua", "Ferramentas"),
    ("tool.angle", "Ferramenta: ângulo", "Medidas"),
    ("tool.ellipse", "Ferramenta: ROI elíptica", "Medidas"),
    ("tool.polygon", "Ferramenta: ROI poligonal / livre", "Medidas"),
    ("tool.arrow", "Ferramenta: seta", "Medidas"),
    ("tool.text", "Ferramenta: texto", "Medidas"),
    ("tool.polyline", "Ferramenta: polilinha", "Medidas"),
    ("tool.rect", "Ferramenta: ROI retangular", "Medidas"),
    ("tool.probe", "Ferramenta: intensidade (valor do pixel)", "Medidas"),
    ("tool.ruler3d", "Ferramenta: régua 3D (um ponto em cada corte)", "Medidas"),
    ("tool.pencil", "Ferramenta: lápis", "Medidas"),
    ("tool.cobb", "Ferramenta: ângulo de Cobb", "Medidas"),
    ("tool.height", "Ferramenta: diferença de altura", "Medidas"),
    ("tool.ctr", "Ferramenta: índice cardiotorácico", "Medidas"),
    ("tool.spine", "Ferramenta: rotular coluna", "Medidas"),
    ("tool.tic", "Ferramenta: curva tempo-intensidade", "Medidas"),
    ("tool.calibration", "Ferramenta: linha de calibração", "Medidas"),
    ("annot.next", "Próxima imagem com medida", "Medidas"),
    ("annot.prev", "Imagem anterior com medida", "Medidas"),
    ("marca.next", "Próxima imagem marcada (chave, medida ou IA)", "Medidas"),
    ("marca.prev", "Imagem marcada anterior (chave, medida ou IA)", "Medidas"),
    ("tool.tarja", "Ferramenta: tarja (esconde texto gravado na imagem)", "Medidas"),
    ("tool.tttg", "Ortopedia: TT-TG", "Medidas"),
    ("tool.membro", "Ortopedia: eixos do membro inferior", "Medidas"),
    ("tool.hto", "Ortopedia: osteotomia tibial alta (Miniaci)", "Medidas"),
    ("tool.arco_pe", "Ortopedia: arco do pé", "Medidas"),
    ("tool.balanco", "Ortopedia: equilíbrio sagital da coluna", "Medidas"),
    ("tool.laser", "Ferramenta: laser (apresentação)", "Apresentação"),
    ("tool.traco", "Ferramenta: traço que some (apresentação)", "Apresentação"),
    ("tool.seta_temp", "Ferramenta: seta que some (apresentação)", "Apresentação"),
    ("annot.continuous", "Medição contínua (a ferramenta continua ativa)", "Medidas"),
    ("tool.cross", "Ferramenta: cursor 3D", "Ferramentas"),
    ("view.invert", "Inverter tons", "Imagem"),
    ("view.fit", "Ajustar à janela", "Imagem"),
    ("wl.switch", "Switch WL: próxima janela gravada no arquivo", "Imagem"),
    ("view.rotate_cw", "Girar 90° à direita", "Imagem"),
    ("view.rotate_ccw", "Girar 90° à esquerda", "Imagem"),
    ("view.rotate_180", "Girar 180°", "Imagem"),
    ("view.flip_h", "Espelhar esquerda ↔ direita", "Imagem"),
    ("view.flip_v", "Espelhar cima ↕ baixo", "Imagem"),
    ("view.orient_reset", "Voltar à orientação original", "Imagem"),
    ("view.reset", "Restaurar visualização", "Imagem"),
    ("view.cine", "Cine liga/desliga", "Imagem"),
    ("view.video", "Gravar vídeo do quadro…", "Imagem"),
    ("series.prev", "Série anterior no quadro", "Séries"),
    ("series.next", "Próxima série no quadro", "Séries"),
    ("key.toggle", "Marcar/desmarcar imagem-chave", "Imagens-chave"),
    ("key.show", "Mostrar imagens-chave", "Imagens-chave"),
    ("key.gravar", "Gravar imagens-chave e anotações no exame (KO + GSPS)", "Imagens-chave"),
    ("tool.quadzoom", "Ferramenta: zoom por quadrante (clique no quadro vai para o próximo)", "Imagem"),
    ("mg.quad_next", "Zoom por quadrante: próximo quadrante", "Imagem"),
    ("mg.quad_prev", "Zoom por quadrante: quadrante anterior", "Imagem"),
    ("mg.tomo", "Mamografia: pular entre 2D e tomossíntese (mesma lista)", "Mamografia"),
    ("tool.loupe", "Ferramenta: lupa", "Imagem"),
    ("mg.next", "Mamografia: próxima etapa do protocolo", "Mamografia"),
    ("mg.prev", "Mamografia: etapa anterior do protocolo", "Mamografia"),
    ("mpr.toggle", "MPR liga/desliga", "MPR"),
    ("tool.oblique", "Ferramenta: MPR oblíquo (desenhe uma linha)", "MPR"),
    ("tool.curve", "Ferramenta: MPR curvo (clique os pontos)", "MPR"),
    ("tool.canal", "Ferramenta: canal mandibular manual (pontos na panorâmica)", "MPR"),
    ("tool.arcada_editar", "Ferramenta: arcada, mover os pontos", "MPR"),
    ("tool.canal_editar", "Ferramenta: canal mandibular, corrigir", "MPR"),
    ("tool.canal1", "Ferramenta: canal mandibular em 1 clique", "MPR"),
    ("tool.implante", "Ferramenta: implante virtual", "MPR"),
    ("tool.regiao", "Ferramenta: odontologia, clique no local (via aérea, seio, altura óssea, risco)", "MPR"),
    ("tool.atm", "Ferramenta: ATM (linha ao longo do côndilo)", "MPR"),
    ("tool.dente", "Ferramenta: dente (número FDI)", "MPR"),
    ("tool.arcada", "Ferramenta: arcada dentária (panorâmica e cortes transversais)", "MPR"),
    ("view.3d", "3D: renderização de volume", "MPR"),
    ("mpr.axial", "Reconstruir no quadro ativo: axial", "MPR"),
    ("mpr.coronal", "Reconstruir no quadro ativo: coronal", "MPR"),
    ("mpr.sagital", "Reconstruir no quadro ativo: sagital", "MPR"),
    ("dyn.open", "Avaliação dinâmica (MSI, PEI, SER e curvas)", "MPR"),
    ("phase.next", "Dinâmica: próxima fase", "Dinâmicas"),
    ("phase.prev", "Dinâmica: fase anterior", "Dinâmicas"),
    ("sync.auto", "Sincronizar: automática (mesmo ponto do paciente)", "Sincronização"),
    ("sync.manual", "Sincronizar: manual (mantém a diferença entre os quadros)", "Sincronização"),
    ("sync.link", "Ligar/desligar quadros (manual, com deslocamento)", "Sincronização"),
    ("sync.mode", "Alternar modo de sincronização (desligado / mesmo estudo / todos)", "Sincronização"),
    ("sync.register", "Alinhar automaticamente com o outro exame (registro)", "Sincronização"),
    ("sync.group", "Trocar grupo de sincronização do quadro ativo", "Sincronização"),
    ("sync.window", "Sincronizar janela/nível", "Sincronização"),
    ("sync.zoom", "Sincronizar zoom e pan", "Sincronização"),
    ("view.reflines", "Linhas de referência", "Sincronização"),
    ("view.strip", "Tira de séries (miniaturas)", "Sincronização"),
    ("study.priors", "Adicionar exame anterior", "Estudos"),
    ("change.map", "O que mudou? (mapa contra o exame anterior)", "Estudos"),
    ("change.map.batch", "O que mudou? em lote (várias séries e exames)…", "Estudos"),
    ("timeline.open", "Linha do tempo do paciente (números das IAs)", "Estudos"),
    ("study.revisado", "Exame: marcar como revisado (ou voltar ao automático)", "Estudos"),
    ("view.anonymize", "Ocultar dados do paciente", "Imagem"),
    ("cad.revelar", "Revelar o CAD (ler antes, ver depois)", "Imagem"),
    ("view.mosaico", "Mosaico de cortes no quadro (2×2 → 3×3 → 4×4 → desligado)", "Imagem"),
    ("view.copy", "Copiar a imagem do quadro (área de transferência)", "Imagem"),
    ("view.annot_next", "Anotações: próximo nível (completa, parcial 1, parcial 2, ausente)", "Imagem"),
    ("view.letra_maior", "Anotações: letra maior", "Imagem"),
    ("view.letra_menor", "Anotações: letra menor", "Imagem"),
    ("view.letra_normal", "Anotações: letra no tamanho normal", "Imagem"),
    ("study.export", "Exportar (DICOM, CD/pendrive, imagens)", "Estudos"),
    ("film.add", "Enviar a imagem do quadro ao filme", "Filme"),
    ("film.add_all", "Enviar a imagem de todos os quadros ao filme", "Filme"),
    ("film.series", "Série do quadro no filme (inteira / intervalo)…", "Filme"),
    ("film.keys", "Imagens-chave no filme", "Filme"),
    ("film.show", "Abrir o compositor de filmes", "Filme"),
    ("tool.grow", "Ferramenta: segmentar 3D (volume, SUV, TLG)", "Medidas"),
    ("tool.suvesfera", "Ferramenta: esfera de SUV (SUVmáx, médio e peak)", "Medidas"),
    ("suv.esfera_raio", "Esfera de SUV: escolher o raio…", "Medidas"),
    ("lesion.panel", "Acompanhamento de lesões (painel)", "Oncologia"),
    ("report.open", "Laudo do exame", "Laudo"),
    ("esquema.open", "Esquemas do exame (desenhar os achados num modelo)", "Laudo"),
    ("overlay.toggle", "Mostrar/ocultar CAD/IA e anotações de outros sistemas", "Imagem"),
    ("mg.implant", "Mamografia: corrigir o implante", "Mamografia"),
    ("mg.enquadrar", "Mamografia: enquadrar a mama no quadro (descartar o ar)", "Mamografia"),
    ("mg.cem", "Mamografia contrastada: alternar baixa energia / recombinada", "Mamografia"),
    ("mg.inverter_mama", "Mamografia: inverter só a mama (fundo preto)", "Mamografia"),
    ("mg.corte_chave", "Mamografia: corte da tomossíntese como imagem-chave", "Mamografia"),
    ("mg.chave_proxima", "Imagens-chave: ir ao próximo corte marcado", "Mamografia"),
    ("mg.chave_anterior", "Imagens-chave: ir ao corte marcado anterior", "Mamografia"),
    ("mg.slab", "Tomossíntese: próxima espessura (slab)", "Mamografia"),
    ("view.histogram", "Histograma da imagem (ou da ROI)", "Imagem"),
    ("annot.export", "Exportar medidas para planilha (CSV/Excel)", "Medidas"),
    ("roteiro.mrpi", "Medidas guiadas: MRPI e MRPI 2.0", "Medidas"),
    ("cefalometria.auto", "Cefalometria do cavum (automática)", "Medidas"),
    ("linfonodos.auto", "Mapa dos níveis linfonodais (IA)", "Medidas"),
    ("abdome.auto", "Segmentar órgãos abdominais (IA)", "Medidas"),
    ("difusao.abrir", "Difusão: ADC, DWI sintética e ADC na ROI", "Medidas"),
    ("densidade.medir", "Densidade mamária: medir e revisar", "Mamografia"),
    ("densidade.segundo_plano", "Densidade mamária: medir em segundo plano", "Mamografia"),
    ("nodulos.auto", "Nódulos pulmonares (IA)", "Medidas"),
    ("composicao.auto", "Composição corporal em L3 e esteatose (IA)", "Medidas"),
    ("figado_rm.auto", "Gordura e ferro hepáticos na RM (IA)", "Medidas"),
    ("enfisema.auto", "Enfisema: % abaixo de −950 HU por pulmão e lobo (IA)", "Medidas"),
    ("genant.auto", "Fratura vertebral — Genant (IA)", "Medidas"),
    ("figado_lesoes.auto", "Lesões hepáticas e carga por segmento (IA)", "Medidas"),
    ("autopet.auto", "Lesões no PET-FDG: MTV e TLG (IA)", "Medidas"),
    ("aorta.auto", "Aorta: diâmetro por segmento (IA)", "Medidas"),
    ("calcio.auto", "Cálcio coronariano — Agatston (IA)", "Medidas"),
    ("carga_pet.auto", "Carga tumoral no PET (FDG/PSMA/DOTA)", "Medidas"),
    ("pet.maximo", "Ir ao SUV máximo perto do cursor", "Medidas"),
    ("brats.auto", "Glioma na RM — BraTS (IA)", "Medidas"),
    ("medula.auto", "Medula e canal: área e compressão por nível (IA)", "Medidas"),
    ("flames.auto", "Lesões de substância branca no FLAIR — FLAMeS (IA)", "Medidas"),
    ("achados.abrir", "Achados de IA: revisar, confirmar, descartar", "Medidas"),
    ("estruturas.abrir", "Estruturas: editar máscaras (SEG / RTSTRUCT)", "Medidas"),
]

# Forma histórica (id, nome, atalho padrão, grupo), que o resto do programa e os testes usam.
ACTIONS: list[tuple[str, str, str, str]] = [
    (aid, nome, PADROES.get(aid, ""), grupo) for aid, nome, grupo in CATALOGO
]

ACTION_IDS = {a[0] for a in ACTIONS}


def shortcut_for(settings, action_id: str) -> str:
    custom = settings.get("shortcuts", {}) or {}
    if action_id in custom:
        return custom[action_id]
    return PADROES.get(action_id, "")


def label_for(action_id: str) -> str:
    for aid, nome, _grupo in CATALOGO:
        if aid == action_id:
            return nome
    return action_id
