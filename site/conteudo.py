"""Textos do site do Ipê (GitHub Pages), em inglês, português e espanhol — inglês primeiro.

Cada texto é T(en, pt, es). O site é organizado por tarefa do dia ("o que você quer fazer hoje?"), não por
lista de ferramentas: o Ipê é grande, e cada página mostra só o caminho de uma tarefa, com um vídeo curto,
os passos e onde fica cada coisa no programa.

Vídeos: os clipes curtos (sem som, em laço) ficam em `site/media/clipes/<idioma>/<nome>.mp4`, gravados do
próprio Ipê com exames de exemplo anonimizados. Os tutoriais longos têm um campo `youtube`: vazio, o site toca
o MP4 daqui; com o código do vídeo, mostra o YouTube.
"""
from __future__ import annotations

LINGUAS = ("en", "pt", "es")            # a primeira é a raiz do site
NOME_DA_LINGUA = {"en": "English", "pt": "Português", "es": "Español"}
REPO = "https://github.com/filipebarra/ipe"


def T(en: str, pt: str, es: str) -> dict:
    return {"en": en, "pt": pt, "es": es}


# ----------------------------------------------------------------------------------------------- textos gerais
GERAL = {
    "titulo": T("Ipê — DICOM viewer for research and teaching", "Ipê — visualizador DICOM para pesquisa e ensino",
                "Ipê — visor DICOM para investigación y docencia"),
    "descricao": T(
        "Free and open-source DICOM workstation for Windows, macOS and Linux, with a web viewer, breast imaging, "
        "PET/CT, AI segmentation, reporting and teaching case packs.",
        "Estação de trabalho DICOM livre e de código aberto para Windows, macOS e Linux, com visualizador web, "
        "mama, PET/CT, segmentação por IA, laudos e pacotes de casos para ensino.",
        "Estación de trabajo DICOM libre y de código abierto para Windows, macOS y Linux, con visor web, mama, "
        "PET/TC, segmentación por IA, informes y paquetes de casos para docencia."),
    "menu_tarefas": T("What do you want to do?", "O que você quer fazer?", "¿Qué quiere hacer?"),
    "menu_comecar": T("Get started", "Começar", "Empezar"),
    "menu_videos": T("Videos", "Vídeos", "Vídeos"),
    "video_em_ingles": T("in English", "em inglês", "en inglés"),
    "menu_baixar": T("Download", "Baixar", "Descargar"),
    "hero_titulo": T("A complete DICOM workstation.\nFree, for every system.",
                     "Uma estação DICOM completa.\nLivre, para todos os sistemas.",
                     "Una estación DICOM completa.\nLibre, para todos los sistemas."),
    "hero_texto": T(
        "Ipê opens CT, MR, mammography, PET/CT, nuclear medicine, ultrasound and radiography — with "
        "reconstructions, AI segmentation, reports and a viewer in the browser. Made by a breast radiologist, "
        "open source under GPL-3.0.",
        "O Ipê abre TC, RM, mamografia, PET/CT, medicina nuclear, ultrassom e raios X — com reconstruções, "
        "segmentação por IA, laudos e um visualizador no navegador. Feito por um radiologista de mama, código "
        "aberto sob a GPL-3.0.",
        "Ipê abre TC, RM, mamografía, PET/TC, medicina nuclear, ecografía y radiografía — con reconstrucciones, "
        "segmentación por IA, informes y un visor en el navegador. Hecho por un radiólogo de mama, código "
        "abierto bajo la GPL-3.0."),
    "hero_baixar": T("Download Ipê", "Baixar o Ipê", "Descargar Ipê"),
    "hero_ver": T("See what it does", "Ver o que ele faz", "Ver qué hace"),
    "hero_sistemas": T("Windows · macOS · Linux · any browser", "Windows · macOS · Linux · qualquer navegador",
                       "Windows · macOS · Linux · cualquier navegador"),
    "tarefas_titulo": T("What do you want to do today?", "O que você quer fazer hoje?", "¿Qué quiere hacer hoy?"),
    "tarefas_texto": T(
        "Ipê does a lot. Pick a task: each page shows a short video, the steps and where each thing is.",
        "O Ipê faz muita coisa. Escolha uma tarefa: cada página mostra um vídeo curto, os passos e onde fica cada "
        "coisa.",
        "Ipê hace mucho. Elija una tarea: cada página muestra un video corto, los pasos y dónde está cada cosa."),
    "ver_tarefa": T("See how", "Ver como", "Ver cómo"),
    "passos": T("Step by step", "Passo a passo", "Paso a paso"),
    "recursos": T("What else is here", "O que mais tem aqui", "Qué más hay aquí"),
    "onde": T("Where", "Onde", "Dónde"),
    "videos_relacionados": T("Tutorials", "Tutoriais", "Tutoriales"),
    "proxima": T("Next task", "Próxima tarefa", "Siguiente tarea"),
    "anterior": T("Previous task", "Tarefa anterior", "Tarea anterior"),
    "todas": T("All tasks", "Todas as tarefas", "Todas las tareas"),
    "clipe_legenda": T("Recorded in Ipê with anonymized example studies.",
                       "Gravado no Ipê com exames de exemplo anonimizados.",
                       "Grabado en Ipê con estudios de ejemplo anonimizados."),
    "clipe_legenda_desenho": T("Recorded in Ipê with a synthetic radiograph (a drawing, not a patient).",
                               "Gravado no Ipê com uma radiografia sintética (um desenho, não um paciente).",
                               "Grabado en Ipê con una radiografía sintética (un dibujo, no un paciente)."),
    "clipe_legenda_modelo": T("Recorded in Ipê with an example study and a toy model written for the video.",
                              "Gravado no Ipê com um exame de exemplo e um modelo de brinquedo feito para o vídeo.",
                              "Grabado en Ipê con un estudio de ejemplo y un modelo de juguete hecho para el video."),
    "clipe_legenda_fantoma": T("Recorded in Ipê with a synthetic CBCT (a drawn phantom, not a patient).",
                               "Gravado no Ipê com uma CBCT sintética (um fantoma desenhado, não um paciente).",
                               "Grabado en Ipê con una CBCT sintética (un fantoma dibujado, no un paciente)."),
    "novo": T("New", "Novo", "Nuevo"),
    "clipe_legenda_n183": T("Recorded in Ipê with synthetic studies (drawn phantoms, not patients) and example studies.",
                            "Gravado no Ipê com exames sintéticos (fantomas desenhados, não pacientes) e exames de exemplo.",
                            "Grabado en Ipê con estudios sintéticos (fantomas dibujados, no pacientes) y estudios de ejemplo."),
    "n183_titulo": T("New in 0.100.183: ten advanced tools", "Novo na 0.100.183: dez ferramentas avançadas",
                     "Nuevo en la 0.100.183: diez herramientas avanzadas"),
    "n183_texto": T(
        "Brain perfusion, DTI with tractography, phase-contrast flow, virtual endoscopy, bone removal in CT "
        "angiography, series stitching, ECG, annotation to train AI, hanging protocols as files and video of the "
        "viewport — in the same free viewer.",
        "Perfusão de crânio, DTI com tratografia, fluxo por contraste de fase, endoscopia virtual, tirar o osso na "
        "angio-TC, emenda de séries, ECG, anotação para treinar IA, protocolos de exibição em arquivo e vídeo do "
        "quadro — no mesmo visualizador gratuito.",
        "Perfusión cerebral, DTI con tractografía, flujo por contraste de fase, endoscopia virtual, quitar el hueso "
        "en la angio-TC, unión de series, ECG, anotación para entrenar IA, protocolos de visualización en archivo y "
        "vídeo del cuadro — en el mismo visor gratuito."),
    "n183_pontos": [
        T("CBF, CBV, MTT, Tmax and TTP maps from CT or DSC MR", "Mapas de CBF, CBV, MTT, Tmax e TTP da TC ou RM DSC",
          "Mapas de CBF, CBV, MTT, Tmax y TTP de la TC o RM DSC"),
        T("FA, color FA and tracts in 3D and over the images", "FA, FA colorido e tratos em 3D e sobre as imagens",
          "FA, FA color y tractos en 3D y sobre las imágenes"),
        T("Camera inside the colon, airways or a vessel, with autopilot",
          "Câmera dentro do cólon, das vias aéreas ou de um vaso, com piloto",
          "Cámara dentro del colon, las vías aéreas o un vaso, con piloto"),
        T("A video that explains each one, in English, Portuguese and Spanish",
          "Um vídeo que explica cada uma, em português, inglês e espanhol",
          "Un vídeo que explica cada una, en español, portugués e inglés"),
    ],
    "ver_video_novidades": T("Watch the video", "Ver o vídeo", "Ver el vídeo"),
    "odonto_titulo": T("Dental CBCT assessment", "Avaliação odontológica na CBCT", "Evaluación odontológica en CBCT"),
    "odonto_texto": T(
        "From the arch to the implant plan, in the same viewer you use for everything else: panoramic and "
        "numbered cross-sections, mandibular canal in one click, virtual implants from a brand library with the "
        "distance to the canal, FDI numbering, metal artifact reduction and the plan in 3D.",
        "Da arcada ao planejamento do implante, no mesmo visualizador de todo o resto: panorâmica e cortes "
        "transversais numerados, canal mandibular em um clique, implantes virtuais de uma biblioteca por marca "
        "com a distância ao canal, numeração FDI, redução de artefato metálico e o planejamento em 3D.",
        "De la arcada a la planificación del implante, en el mismo visor de todo lo demás: panorámica y cortes transversales "
        "numerados, canal mandibular en un clic, implantes virtuales de una biblioteca por marca con la "
        "distancia al canal, numeración FDI, reducción de artefacto metálico y la planificación en 3D."),
    "odonto_pontos": [
        T("Arch found by itself on the axial slice", "Arcada achada sozinha no corte axial",
          "Arcada detectada sola en el corte axial"),
        T("Canal traced in one click, implant colour by distance", "Canal em um clique, implante na cor da distância",
          "Canal en un clic, implante con color por distancia"),
        T("FDI numbering from one tooth", "Numeração FDI a partir de um dente", "Numeración FDI a partir de un diente"),
        T("Metal artifact reduction, synthetic panoramic, intraoral STL",
          "Redução de artefato metálico, panorâmica sintética, STL intraoral",
          "Reducción de artefacto metálico, panorámica sintética, STL intraoral"),
    ],
    "clipe_pausar": T("Pause", "Pausar", "Pausar"),
    "clipe_tocar": T("Play", "Tocar", "Reproducir"),
    "aviso": T(
        "Not intended for diagnostic use. Ipê is a research and teaching tool, not a registered medical device.",
        "Não destinado a uso diagnóstico. O Ipê é uma ferramenta de pesquisa e ensino, não um dispositivo médico "
        "registrado.",
        "No destinado a uso diagnóstico. Ipê es una herramienta de investigación y docencia, no un dispositivo "
        "médico registrado."),
    "rodape_licenca": T("Open source · GPL-3.0-or-later · © Filipe Ramos Barra",
                        "Código aberto · GPL-3.0-or-later · © Filipe Ramos Barra",
                        "Código abierto · GPL-3.0-or-later · © Filipe Ramos Barra"),
    "rodape_codigo": T("Source code", "Código-fonte", "Código fuente"),
    "rodape_creditos": T("Credits and licenses", "Créditos e licenças", "Créditos y licencias"),
    "rodape_historico": T("Release history", "Histórico de versões", "Historial de versiones"),
    "rodape_guia": T("User guide (PDF, Portuguese)", "Guia do usuário (PDF)", "Guía del usuario (PDF, portugués)"),
    "sugerir_lingua": T("This page is also in English.", "Esta página também está em português.",
                        "Esta página también está en español."),
    "sugerir_ir": T("Switch", "Mudar", "Cambiar"),
    "por_que_titulo": T("Why “Ipê”?", "Por que “Ipê”?", "¿Por qué “Ipê”?"),
    "por_que_texto": T(
        "In Brasília, in the middle of the dry season, the ipê trees bloom and the landscape changes. And there is a "
        "coincidence: ipê is in Fil<b>ipe</b>. Ipê was created by a breast radiologist who moved to macOS because of "
        "OsiriX and Horos and always wanted a complete program for Windows and Linux too. It is written with the "
        "help of Claude (Anthropic), working as a senior programmer on the author's requests — the clinical decisions "
        "and the checking on real studies remain his.",
        "Em Brasília, no meio da seca, os ipês florescem e a paisagem muda. E há uma coincidência: ipê está em "
        "Fil<b>ipe</b>. O Ipê foi criado por um radiologista de mama que migrou para o macOS por causa do OsiriX e do "
        "Horos e sempre quis um programa completo também para Windows e Linux. É escrito com a ajuda do Claude "
        "(Anthropic), que trabalha como programador sênior a pedido do autor — as decisões clínicas e a conferência "
        "em exames reais continuam dele.",
        "En Brasilia, en plena sequía, florecen los ipês y el paisaje cambia. Y hay una coincidencia: ipê está en "
        "Fil<b>ipe</b>. Ipê fue creado por un radiólogo de mama que pasó a macOS por OsiriX y Horos y siempre quiso "
        "un programa completo también para Windows y Linux. Está escrito con la ayuda de Claude (Anthropic), que "
        "trabaja como programador sénior a pedido del autor — las decisiones clínicas y la verificación en estudios "
        "reales siguen siendo suyas."),
    "por_que_mais": T("Read the full story", "Ler a história completa", "Leer la historia completa"),
    "destaques_titulo": T("At a glance", "Em resumo", "En resumen"),
    "videos_titulo": T("Videos", "Vídeos", "Vídeos"),
    "videos_texto": T(
        "Tutorials step by step, with subtitles. Short clips of each task are on the task pages.",
        "Tutoriais passo a passo, com legendas. Os clipes curtos de cada tarefa estão nas páginas das tarefas.",
        "Tutoriales paso a paso, con subtítulos. Los clips cortos de cada tarea están en las páginas de las tareas."),
    "em_breve": T("More tutorials are coming.", "Mais tutoriais em breve.", "Más tutoriales pronto."),
    "assistir_youtube": T("Watch on YouTube", "Ver no YouTube", "Ver en YouTube"),
    "baixar_video": T("Download the video", "Baixar o vídeo", "Descargar el video"),
}

# destaques da página inicial: (número/ícone, texto)
DESTAQUES = [
    ("3", T("systems — Windows, macOS and Linux — plus any browser through Ipê Web",
            "sistemas — Windows, macOS e Linux — e qualquer navegador pelo Ipê Web",
            "sistemas — Windows, macOS y Linux — y cualquier navegador con Ipê Web")),
    ("0", T("cost and nothing to register: open source, GPL-3.0", "custo e nenhum cadastro: código aberto, GPL-3.0",
            "costo y ningún registro: código abierto, GPL-3.0")),
    ("1", T("database for everything, PostgreSQL bundled — nothing to install",
            "banco para tudo, PostgreSQL embutido — nada a instalar",
            "base para todo, PostgreSQL incluido — nada que instalar")),
    ("EN·PT·ES", T("languages, with a translation editor for others", "idiomas, com editor de tradução para outros",
                   "idiomas, con editor de traducción para otros")),
]

# ------------------------------------------------------------------------------------------------------ tarefas
# Cada tarefa: slug, ícone (nome em ICONES do gerador), título, frase, clipe principal, clipes extras, passos
# (lista de T), recursos [(nome, texto, onde)], vídeos (ids de TUTORIAIS).
# Bloco "Novo" da página inicial: None = sem bloco; "odonto" = destaque da avaliação odontológica.
NOVIDADE = "n183"

TAREFAS = [
    {
        "slug": "read",
        "icone": "olho",
        "titulo": T("Read a study", "Ler um exame", "Leer un estudio"),
        "frase": T("Find the study, open it, scroll, adjust the window, measure and compare with priors.",
                   "Ache o exame, abra, role, ajuste a janela, meça e compare com os anteriores.",
                   "Encuentre el estudio, ábralo, desplace, ajuste la ventana, mida y compare con los previos."),
        "clipe": "ler",
        "cartao": "layout",            # imagem do cartão na página inicial (sem isto, a do clipe)
        "extras": [
            ("banco", T("The Database: search by name, ID, accession or description; the series of the selected study "
                        "on the right.",
                        "O Banco de dados: busca por nome, ID, accession ou descrição; à direita, as séries do exame "
                        "escolhido.",
                        "La Base de datos: búsqueda por nombre, ID, accession o descripción; a la derecha, las series "
                        "del estudio elegido.")),
            ("layout", T("Several series side by side, moving together (automatic sync by position in the patient).",
                         "Várias séries lado a lado, andando juntas (sincronização automática pela posição no "
                         "paciente).",
                         "Varias series lado a lado, moviéndose juntas (sincronización automática por la posición en "
                         "el paciente).")),
            ("mpr", T("MPR: the three planes from one CT series, with reference lines.",
                      "MPR: os três planos a partir de uma série de TC, com linhas de referência.",
                      "MPR: los tres planos a partir de una serie de TC, con líneas de referencia.")),
        ],
        "passos": [
            T("In the <b>Database</b>, type part of the name, ID or accession in the search box (use <code>|</code> "
              "for several terms).",
              "No <b>Banco de dados</b>, digite parte do nome, ID ou accession na busca (use <code>|</code> para vários "
              "termos).",
              "En la <b>Base de datos</b>, escriba parte del nombre, ID o accession en la búsqueda (use <code>|</code> "
              "para varios términos)."),
            T("Double-click the study. It opens in its own tab, with the series in the thumbnail strip on the left.",
              "Dê dois cliques no exame. Ele abre numa aba própria, com as séries na tira de miniaturas à esquerda.",
              "Doble clic en el estudio. Se abre en su propia pestaña, con las series en la tira de miniaturas a la "
              "izquierda."),
            T("Mouse wheel: slices. Each mouse button has its own tool — choose it in the toolbar (<b>Window</b>, "
              "<b>Pan</b>, <b>Zoom</b>, <b>Scroll</b>, <b>Ruler</b>…).",
              "Roda do mouse: cortes. Cada botão do mouse tem sua ferramenta — escolha na barra (<b>Janela</b>, "
              "<b>Pan</b>, <b>Zoom</b>, <b>Rolar</b>, <b>Régua</b>…).",
              "Rueda del ratón: cortes. Cada botón del ratón tiene su herramienta — elíjala en la barra "
              "(<b>Ventana</b>, <b>Pan</b>, <b>Zoom</b>, <b>Desplazar</b>, <b>Regla</b>…)."),
            T("Drag a thumbnail onto a viewport to show another series; <b>Layout</b> sets how many viewports.",
              "Arraste uma miniatura para um quadro para mostrar outra série; <b>Layout</b> escolhe quantos quadros.",
              "Arrastre una miniatura a un cuadro para mostrar otra serie; <b>Layout</b> elige cuántos cuadros."),
            T("<b>Priors</b> shows the patient's earlier studies above the strip — click one to compare.",
              "<b>Anteriores</b> mostra os exames antigos do paciente acima da tira — clique para comparar.",
              "<b>Previos</b> muestra los estudios anteriores del paciente sobre la tira — haga clic para comparar."),
            T("<b>Ctrl+C</b> copies the viewport as you see it, in high resolution.",
              "<b>Ctrl+C</b> copia o quadro como está na tela, em alta resolução.",
              "<b>Ctrl+C</b> copia el cuadro tal como se ve, en alta resolución."),
        ],
        "recursos": [
            (T("Measurements", "Medidas", "Mediciones"),
             T("Ruler, angle, Cobb, ROIs with mean and SD, arrow and text; all listed in one panel, exportable to a "
               "spreadsheet and to DICOM SR.",
               "Régua, ângulo, Cobb, ROIs com média e DP, seta e texto; todas num painel, exportáveis para planilha e "
               "para DICOM SR.",
               "Regla, ángulo, Cobb, ROI con media y DE, flecha y texto; todas en un panel, exportables a hoja de "
               "cálculo y a DICOM SR."),
             T("Ruler ▸ (arrow next to it)", "Régua ▸ (setinha ao lado)", "Regla ▸ (flecha al lado)")),
            (T("MPR and 3D", "MPR e 3D", "MPR y 3D"),
             T("Orthogonal, oblique and curved MPR, MIP slabs, volume rendering, STL/OBJ export.",
               "MPR ortogonal, oblíqua e curva, MIP com espessura, volume 3D, exportação STL/OBJ.",
               "MPR ortogonal, oblicuo y curvo, MIP con espesor, volumen 3D, exportación STL/OBJ."),
             T("MPR · 3D", "MPR · 3D", "MPR · 3D")),
            (T("Several monitors", "Vários monitores", "Varios monitores"),
             T("All monitors work as one workstation, with a layout per monitor and hanging protocols.",
               "Todos os monitores como uma só estação, com layout por monitor e protocolos de exibição.",
               "Todos los monitores como una sola estación, con diseño por monitor y protocolos de visualización."),
             T("Monitor", "Monitor", "Monitor")),
            (T("Key images", "Imagens-chave", "Imágenes clave"),
             T("Star the images that matter; they go to the report and are saved as DICOM.",
               "Marque as imagens importantes; elas vão para o laudo e ficam gravadas em DICOM.",
               "Marque las imágenes importantes; van al informe y se guardan en DICOM."),
             T("Key", "Chave", "Clave")),
            (T("Test studies", "Exames de teste", "Estudios de prueba"),
             T("No studies yet? Ipê generates synthetic phantoms to try everything.",
               "Sem exames ainda? O Ipê gera fantomas sintéticos para testar tudo.",
               "¿Sin estudios todavía? Ipê genera fantomas sintéticos para probarlo todo."),
             T("Help ▸ Generate test studies", "Ajuda ▸ Gerar exames de teste", "Ayuda ▸ Generar estudios de prueba")),
        ],
        "videos": [],
    },
    {
        "slug": "dentistry",
        "icone": "dente",
        "titulo": T("Dental CBCT", "Odontologia (CBCT)", "Odontología (CBCT)"),
        "frase": T("Arch, panoramic and cross-sections, mandibular canal, virtual implants, FDI numbering and the plan "
                   "in 3D.",
                   "Arcada, panorâmica e cortes transversais, canal mandibular, implantes virtuais, numeração FDI e o "
                   "planejamento em 3D.",
                   "Arcada, panorámica y cortes transversales, canal mandibular, implantes virtuales, numeración FDI "
                   "y la planificación en 3D."),
        "clipe": "odonto",
        "legenda": "clipe_legenda_fantoma",
        "extras": [
            ("odonto_canal", T("Mandibular canal in one click, a 4.0 × 10 mm implant in the gap and the plan in 3D "
                               "(canal in yellow, implant in the colour of its distance to the canal).",
                               "Canal mandibular em um clique, um implante de 4,0 × 10 mm na falha e o planejamento "
                               "no 3D (canal em amarelo, implante na cor da distância ao canal).",
                               "Canal mandibular en un clic, un implante de 4,0 × 10 mm en el espacio y la planificación en "
                               "3D (canal en amarillo, implante con el color de su distancia al canal).")),
            ("odonto_fdi", T("FDI numbering: say which tooth you click and Ipê numbers the rest of the arch; then go "
                             "straight to any tooth.",
                             "Numeração FDI: diga qual dente você clica e o Ipê numera o resto da arcada; depois vá "
                             "direto a qualquer dente.",
                             "Numeración FDI: diga qué diente pulsa e Ipê numera el resto de la arcada; luego vaya "
                             "directo a cualquier diente.")),
            ("odonto_mar", T("Metal artifact reduction (NMAR) as a new series, side by side with the original, which "
                             "never changes.",
                             "Redução de artefato metálico (NMAR) numa série nova, lado a lado com a original, que "
                             "não muda.",
                             "Reducción de artefacto metálico (NMAR) en una serie nueva, lado a lado con la original, "
                             "que no cambia.")),
            ("odonto_rx", T("Synthetic panoramic radiograph along the focal trough of the arch, saved in the study.",
                            "Panorâmica sintética pela faixa focal da arcada, gravada no exame.",
                            "Panorámica sintética por la franja focal de la arcada, guardada en el estudio.")),
        ],
        "passos": [
            T("Open the CBCT (or a face CT). The <b>Tooth</b> button appears in the toolbar.",
              "Abra a CBCT (ou uma TC de face). O botão <b>Dente</b> aparece na barra.",
              "Abra la CBCT (o una TC de cara). El botón <b>Diente</b> aparece en la barra."),
            T("On an axial slice through the teeth: <b>Tooth ▸ Arch: detect automatically</b>, or draw it with the "
              "<b>Arch</b> tool. The panoramic and the numbered cross-sections open beside it; drag the orange "
              "points to correct.",
              "Num corte axial que passe pelos dentes: <b>Dente ▸ Arcada: detectar sozinha</b>, ou trace com a "
              "ferramenta <b>Arcada</b>. A panorâmica e os cortes transversais numerados abrem ao lado; arraste os "
              "pontos laranja para corrigir.",
              "En un corte axial que pase por los dientes: <b>Diente ▸ Arcada: detectar automáticamente</b>, o trácelo con la "
              "herramienta <b>Arcada</b>. La panorámica y los cortes transversales numerados se abren al lado; "
              "arrastre los puntos naranja para corregir."),
            T("<b>Mandibular canal in 1 click</b>: click inside the canal on a cross-section. Check it on the "
              "slices; the manual canal and <b>Correct canal</b> are there when needed.",
              "<b>Canal mandibular em 1 clique</b>: clique dentro do canal num corte transversal. Confira nos "
              "cortes; o canal manual e o <b>Corrigir canal</b> estão lá quando precisar.",
              "<b>Canal mandibular en 1 clic</b>: haga clic dentro del canal en un corte transversal. "
              "Revíselo en los cortes; el canal manual y <b>Corregir canal</b> están ahí cuando haga falta."),
            T("<b>Implant</b>: choose the size or a brand and line in the library, click the crest on a "
              "cross-section and drag to tilt. The colour says the distance to the canal (green, orange, red).",
              "<b>Implante</b>: escolha o tamanho ou a marca e a linha na biblioteca, clique na crista num corte "
              "transversal e arraste para inclinar. A cor diz a distância ao canal (verde, laranja, vermelho).",
              "<b>Implante</b>: elija el tamaño o la marca y la línea en la biblioteca, haga clic en la cresta en "
              "un corte transversal y arrastre para inclinar. El color indica la distancia al canal (verde, "
              "naranja, rojo)."),
            T("<b>See the plan in 3D</b>, export the view (panoramic, cross-section and slice sheet) or the 3D "
              "model (STL, 3MF, OBJ).",
              "<b>Ver o planejamento no 3D</b>, exportar a vista (panorâmica, corte e lâmina de cortes) ou o modelo "
              "3D (STL, 3MF, OBJ).",
              "<b>Ver la planificación en 3D</b>, exportar la vista (panorámica, corte y lámina de cortes) o el modelo 3D "
              "(STL, 3MF, OBJ)."),
        ],
        "recursos": [
            (T("Implant library", "Biblioteca de implantes", "Biblioteca de implantes"),
             T("Common brands and lines with their diameters and lengths, plus your own; the model goes with the "
               "implant into the plan.",
               "Marcas e linhas comuns com os diâmetros e comprimentos, e as que você cadastrar; o modelo vai com o "
               "implante para o planejamento.",
               "Marcas y líneas comunes con sus diámetros y longitudes, y las que usted registre; el modelo va con "
               "el implante al plan."),
             T("Tooth ▸ Implant ▸ Implant library (brand and line)", "Dente ▸ Implante ▸ Biblioteca de implantes",
               "Diente ▸ Implante ▸ Biblioteca de implantes")),
            (T("Airway and sinuses", "Via aérea e seios", "Vías aéreas y senos"),
             T("Airway volume and minimum area with a colour map in 3D, maxillary sinus volume and mucosal "
               "thickening, sinus cyst diameters, residual bone height.",
               "Volume da via aérea e área mínima com mapa de cores no 3D, volume do seio maxilar e espessamento "
               "mucoso, diâmetros do cisto do seio, altura óssea residual.",
               "Volumen de la vía aérea y área mínima con mapa de colores en 3D, volumen del seno maxilar y "
               "engrosamiento mucoso, diámetros del quiste del seno, altura ósea residual."),
             T("Tooth ▸ Airways and sinuses", "Dente ▸ Vias e seios", "Diente ▸ Vías aéreas y senos")),
            (T("TMJ", "ATM", "ATM"),
             T("Slices perpendicular to the condyle and the joint spaces (anterior, superior, posterior).",
               "Cortes perpendiculares ao côndilo e os espaços articulares (anterior, superior, posterior).",
               "Cortes perpendiculares al cóndilo y los espacios articulares (anterior, superior, posterior)."),
             T("Tooth ▸ TMJ", "Dente ▸ ATM", "Diente ▸ ATM")),
            (T("Synthetic radiographs", "Radiografias sintéticas", "Radiografías sintéticas"),
             T("Panoramic along the arch and lateral ceph, saved as series of the study.",
               "Panorâmica pela arcada e ceph lateral, gravadas como séries do exame.",
               "Panorámica por la arcada y ceph lateral, guardadas como series del estudio."),
             T("Tooth ▸ Synthetic radiographs", "Dente ▸ Radiografias sintéticas", "Diente ▸ Radiografías sintéticas")),
            (T("Intraoral scan", "Escaneamento intraoral", "Escaneo intraoral"),
             T("Open the scanner's STL: Ipê fits it to the CBCT teeth and tells you the fit error.",
               "Abra o STL do scanner: o Ipê encaixa nos dentes da CBCT e diz o erro do encaixe.",
               "Abra el STL del escáner: Ipê lo ajusta a los dientes de la CBCT e indica el error del ajuste."),
             T("Tooth ▸ Overlay the intraoral scan", "Dente ▸ Sobrepor o escaneamento intraoral",
               "Diente ▸ Superponer el escaneo intraoral")),
            (T("Occlusal plane", "Plano oclusal", "Plano oclusal"),
             T("Found automatically from the crowns; the panoramic and cross-sections follow it.",
               "Achado sozinho pelas coroas; a panorâmica e os cortes seguem por ele.",
               "Encontrado solo por las coronas; la panorámica y los cortes lo siguen."),
             T("Tooth ▸ Arch: automatic occlusal plane", "Dente ▸ Arcada: plano oclusal automático",
               "Diente ▸ Arcada: plano oclusal automático")),
        ],
        "videos": [],
    },
    {
        "slug": "orthopedics",
        "icone": "osso",
        "titulo": T("Orthopedic measurements", "Medidas ortopédicas", "Medidas ortopédicas"),
        "frase": T("TT-TG, lower limb axes, Miniaci osteotomy, foot arch and sagittal balance, by guided points.",
                   "TT-TG, eixos do membro inferior, osteotomia de Miniaci, arco do pé e equilíbrio sagital, por pontos "
                   "guiados.",
                   "TT-TG, ejes del miembro inferior, osteotomía de Miniaci, arco del pie y equilibrio sagital, por "
                   "puntos guiados."),
        "clipe": "ortopedia",
        "legenda": "clipe_legenda_desenho",
        "extras": [],
        "passos": [
            T("Open the image: a standing long-leg radiograph, a lateral foot or spine view, or the knee CT/MR for "
              "TT-TG.",
              "Abra a imagem: a panorâmica dos membros inferiores em carga, o perfil do pé ou da coluna, ou a TC/RM "
              "do joelho para o TT-TG.",
              "Abra la imagen: la panorámica de miembros inferiores en carga, el perfil del pie o de la columna, o "
              "la TC/RM de rodilla para el TT-TG."),
            T("<b>Measurements ▸ Orthopedics</b> and choose the measurement.",
              "<b>Medidas ▸ Ortopedia</b> e escolha a medida.",
              "<b>Medidas ▸ Ortopedia</b> y elija la medida."),
            T("Click the points one by one: the label next to the mouse says which point comes next (for TT-TG, "
              "the tibial tuberosity can be on another slice).",
              "Clique os pontos um a um: o rótulo ao lado do mouse diz qual é o próximo (no TT-TG, a tuberosidade "
              "tibial pode estar em outro corte).",
              "Haga clic en los puntos uno a uno: la etiqueta junto al ratón dice cuál sigue (en el TT-TG, la "
              "tuberosidad tibial puede estar en otro corte)."),
            T("The angles and distances appear on the image and in the Measurements panel, ready for the report. "
              "The same tools are in Ipê Web.",
              "Os ângulos e distâncias aparecem na imagem e no painel de Medidas, prontos para o laudo. As mesmas "
              "ferramentas estão no Ipê Web.",
              "Los ángulos y distancias aparecen en la imagen y en el panel de Medidas, listos para el informe. Las "
              "mismas herramientas están en Ipê Web."),
        ],
        "recursos": [
            (T("Lower limb axes", "Eixos do membro inferior", "Ejes del miembro inferior"),
             T("HKA (varus/valgus), mechanical axis deviation, mLDFA, mMPTA, JLCA and lengths.",
               "HKA (varo/valgo), desvio do eixo mecânico, mLDFA, mMPTA, JLCA e comprimentos.",
               "HKA (varo/valgo), desviación del eje mecánico, mLDFA, mMPTA, JLCA y longitudes."),
             T("Measurements ▸ Orthopedics", "Medidas ▸ Ortopedia", "Medidas ▸ Ortopedia")),
            (T("High tibial osteotomy", "Osteotomia tibial alta", "Osteotomía tibial alta"),
             T("Miniaci: where the load line passes today, the correction to reach 62.5% of the plateau and the wedge "
               "opening.",
               "Miniaci: onde passa a linha de carga hoje, a correção para chegar a 62,5% do platô e a abertura da "
               "cunha.",
               "Miniaci: por dónde pasa hoy la línea de carga, la corrección para llegar al 62,5% del platillo y la "
               "apertura de la cuña."),
             T("Measurements ▸ Orthopedics", "Medidas ▸ Ortopedia", "Medidas ▸ Ortopedia")),
            (T("Foot and spine", "Pé e coluna", "Pie y columna"),
             T("Costa-Bartani angle, calcaneal pitch and arch height; SVA, PI, PT and SS.",
               "Ângulo de Costa-Bartani, inclinação do calcâneo e altura do arco; SVA, PI, PT e SS.",
               "Ángulo de Costa-Bartani, inclinación del calcáneo y altura del arco; SVA, PI, PT y SS."),
             T("Measurements ▸ Orthopedics", "Medidas ▸ Ortopedia", "Medidas ▸ Ortopedia")),
            (T("Presenting", "Apresentar", "Presentar"),
             T("Laser pointer, fading stroke and fading arrow, in the colour you choose; nothing is saved.",
               "Laser, traço que some e seta que some, na cor que você escolher; nada é gravado.",
               "Láser, trazo que se borra y flecha que se borra, en el color que elija; nada se guarda."),
             T("Measurements ▸ Presentation", "Medidas ▸ Apresentação", "Medidas ▸ Presentación")),
        ],
        "videos": [],
    },
    {
        "slug": "mammography",
        "icone": "mama",
        "titulo": T("Read mammography", "Ler mamografia", "Leer mamografía"),
        "frase": T("Hanging protocol step by step, tomosynthesis, implant correction, breast density and vascular "
                   "calcifications.",
                   "Protocolo de exibição passo a passo, tomossíntese, correção do implante, densidade mamária e "
                   "calcificações vasculares.",
                   "Protocolo de visualización paso a paso, tomosíntesis, corrección del implante, densidad mamaria y "
                   "calcificaciones vasculares."),
        "clipe": "mamo",
        "extras": [],
        "passos": [
            T("Open the mammogram: it comes up in the breast hanging protocol, with CC and MLO facing each other.",
              "Abra a mamografia: ela já entra no protocolo de mama, com CC e MLO frente a frente.",
              "Abra la mamografía: entra en el protocolo de mama, con CC y MLO enfrentadas."),
            T("The <b>stage</b> list walks through the protocol (4 views, CC, MLO, priors…); the arrows go to the next "
              "stage.",
              "A lista <b>etapa</b> percorre o protocolo (4 incidências, CC, MLO, anteriores…); as setas vão para a "
              "próxima.",
              "La lista <b>etapa</b> recorre el protocolo (4 proyecciones, CC, MLO, previos…); las flechas pasan a la "
              "siguiente."),
            T("With tomosynthesis, switch a viewport to the slices and scroll; the depth indicator shows where you are.",
              "Com tomossíntese, troque o quadro para os cortes e role; o indicador mostra a profundidade.",
              "Con tomosíntesis, cambie el cuadro a los cortes y desplace; el indicador muestra la profundidad."),
            T("<b>Density</b>: the network suggests the category and shows the mask; you confirm or correct.",
              "<b>Densidade</b>: a rede sugere a categoria e mostra a máscara; você confirma ou corrige.",
              "<b>Densidad</b>: la red sugiere la categoría y muestra la máscara; usted confirma o corrige."),
            T("<b>Vessels</b>: vascular calcifications graded with several scales side by side, for you to review.",
              "<b>Vasos</b>: calcificações vasculares graduadas em várias escalas lado a lado, para você revisar.",
              "<b>Vasos</b>: calcificaciones vasculares graduadas con varias escalas lado a lado, para revisar."),
        ],
        "recursos": [
            (T("Quadrant zoom", "Zoom por quadrante", "Zoom por cuadrante"),
             T("Four areas (posterior/anterior × superior/inferior), in all viewports together; also in Ipê Web.",
               "Quatro áreas (posterior/anterior × superior/inferior), em todos os quadros juntos; também no Ipê Web.",
               "Cuatro áreas (posterior/anterior × superior/inferior), en todos los cuadros juntos; también en Ipê Web."),
             T("Q key · Quadrant", "Tecla Q · Quadrante", "Tecla Q · Cuadrante")),
            (T("Two screens", "Duas telas", "Dos pantallas"),
             T("The protocol spreads across monitors, with breast framing and quadrants.",
               "O protocolo se distribui pelos monitores, com enquadramento da mama e quadrantes.",
               "El protocolo se distribuye por los monitores, con encuadre de la mama y cuadrantes."),
             T("Monitor", "Monitor", "Monitor")),
            (T("Batch from a spreadsheet", "Em lote, por planilha", "En lote, desde una hoja"),
             T("Fetch a list of mammograms from the PACS, measure density and calcifications, export to Excel — for "
               "research.",
               "Busca uma lista de mamografias no PACS, mede densidade e calcificações e exporta em Excel — para "
               "pesquisa.",
               "Trae una lista de mamografías del PACS, mide densidad y calcificaciones y exporta a Excel — para "
               "investigación."),
             T("Database ▸ Breast", "Banco ▸ Mama", "Base ▸ Mama")),
            (T("In the browser too", "No navegador também", "También en el navegador"),
             T("Ipê Web shows mammography in the same protocol, on one or two screens.",
               "O Ipê Web mostra a mamografia no mesmo protocolo, em uma ou duas telas.",
               "Ipê Web muestra la mamografía en el mismo protocolo, en una o dos pantallas."),
             T("Ipê Web", "Ipê Web", "Ipê Web")),
        ],
        "videos": [],
    },
    {
        "slug": "breast-mri",
        "icone": "curva",
        "titulo": T("Breast MRI and dynamics", "RM de mama e dinâmica", "RM de mama y dinámica"),
        "frase": T("Synchronized sequences, kinetic map, curves and lesion distances.",
                   "Sequências sincronizadas, mapa cinético, curvas e distâncias da lesão.",
                   "Secuencias sincronizadas, mapa cinético, curvas y distancias de la lesión."),
        "clipe": "rm_mama",
        "extras": [],
        "passos": [
            T("Open the breast MRI: T2, pre-contrast and the phases come up side by side and move together.",
              "Abra a RM de mama: T2, pré-contraste e as fases entram lado a lado e andam juntas.",
              "Abra la RM de mama: T2, precontraste y las fases aparecen lado a lado y se mueven juntas."),
            T("<b>Breast dynamic</b> (in <b>Applications</b>) builds the subtraction, SER/PEI/MSI maps and the 6-colour "
              "kinetic map, in any plane.",
              "<b>Dinâmica da mama</b> (em <b>Aplicações</b>) monta a subtração, os mapas SER/PEI/MSI e o mapa "
              "cinético de 6 cores, em qualquer plano.",
              "<b>Dinámica de mama</b> (en <b>Aplicaciones</b>) arma la sustracción, los mapas SER/PEI/MSI y el mapa "
              "cinético de 6 colores, en cualquier plano."),
            T("Click the lesion for its time-intensity curve; measure it to get the angiovolume and the kinetic "
              "pattern.",
              "Clique na lesão para ver a curva tempo-intensidade; meça para ter o angiovolume e o padrão cinético.",
              "Haga clic en la lesión para ver la curva tiempo-intensidad; mídala para tener el angiovolumen y el "
              "patrón cinético."),
            T("Distances to skin, nipple and pectoralis come with the lesion.",
              "As distâncias à pele, ao mamilo e ao peitoral vêm com a lesão.",
              "Las distancias a la piel, al pezón y al pectoral vienen con la lesión."),
        ],
        "recursos": [
            (T("Your own layouts", "Seus layouts", "Sus diseños"),
             T("Pre-set parameters and layouts (series and colour per viewport) for the dynamic study.",
               "Parâmetros e layouts prontos (séries e cor por quadro) para a dinâmica.",
               "Parámetros y diseños listos (series y color por cuadro) para la dinámica."),
             T("Settings", "Configurações", "Configuración")),
            (T("Diffusion", "Difusão", "Difusión"),
             T("ADC on any MR, not only the breast.", "ADC em qualquer RM, não só na mama.",
               "ADC en cualquier RM, no solo en la mama."),
             T("Applications", "Aplicações", "Aplicaciones")),
        ],
        "videos": [],
    },
    {
        "slug": "liver-mri",
        "icone": "figado",
        "titulo": T("Liver MRI: fat, iron and stiffness", "RM de fígado: gordura, ferro e rigidez",
                    "RM de hígado: grasa, hierro y rigidez"),
        "frase": T("PDFF, R2* and MR elastography stiffness measured automatically, with a review series.",
                   "PDFF, R2* e rigidez da elastografia por RM medidos automaticamente, com série para conferir.",
                   "PDFF, R2* y rigidez de la elastografía por RM medidos automáticamente, con serie para revisar."),
        "clipe": "figado",
        "extras": [],
        "passos": [
            T("Open the liver MRI and press <b>Liver</b>: the AI outlines the liver (TotalSegmentator) and finds the "
              "scanner maps by itself.",
              "Abra a RM de fígado e aperte <b>Fígado</b>: a IA contorna o fígado (TotalSegmentator) e acha sozinha "
              "os mapas do aparelho.",
              "Abra la RM de hígado y pulse <b>Hígado</b>: la IA contornea el hígado (TotalSegmentator) y encuentra "
              "sola los mapas del equipo."),
            T("<b>Fat</b>: PDFF over the whole liver (mean and median; per Couinaud segment if you turn it on), with the steatosis grade "
              "as a suggestion.",
              "<b>Gordura</b>: PDFF no fígado inteiro (média e mediana; por segmento de Couinaud, se ligado), com o grau de "
              "esteatose como sugestão.",
              "<b>Grasa</b>: PDFF en todo el hígado (media y mediana; por segmento de Couinaud, si se activa), con el grado de "
              "esteatosis como sugerencia."),
            T("<b>Iron</b>: R2* and T2* from the scanner map, with the iron overload ranges as text.",
              "<b>Ferro</b>: R2* e T2* do mapa do aparelho, com as faixas de sobrecarga como texto.",
              "<b>Hierro</b>: R2* y T2* del mapa del equipo, con los rangos de sobrecarga como texto."),
            T("<b>Stiffness</b>: on MR elastography, an automatic ROI like the manual one — 5 mm inside the edge, "
              "inside the scanner's confidence area, without large vessels — and a review series with the value "
              "of each slice.",
              "<b>Rigidez</b>: na elastografia por RM, uma ROI automática como a feita à mão — 5 mm para dentro da "
              "borda, dentro da área de confiança do aparelho, sem os vasos grandes — e uma série para conferir com "
              "o valor de cada corte.",
              "<b>Rigidez</b>: en la elastografía por RM, una ROI automática como la manual — 5 mm hacia dentro del "
              "borde, dentro del área de confianza del equipo, sin los vasos grandes — y una serie para revisar con "
              "el valor de cada corte."),
            T("Everything comes as findings to confirm, correct or discard before going to the report.",
              "Tudo vem como achados para confirmar, corrigir ou descartar antes de ir ao laudo.",
              "Todo viene como hallazgos para confirmar, corregir o descartar antes de ir al informe."),
        ],
        "recursos": [
            (T("Dual echo", "Dupla eco", "Doble eco"),
             T("Without a PDFF map, the in-phase/opposed-phase signal fat fraction (marked as not PDFF).",
               "Sem mapa de PDFF, a fração de sinal da gordura em fase / fora de fase (marcada como não PDFF).",
               "Sin mapa de PDFF, la fracción de señal de grasa en fase / fuera de fase (marcada como no PDFF)."),
             T("Liver", "Fígado", "Hígado")),
            (T("Two elastography acquisitions", "Duas aquisições de elastografia", "Dos adquisiciones de elastografía"),
             T("Standard and short-T2* are both measured; the one with more area is the main value.",
               "A Standard e a de T2* curto são medidas; a de mais área é o valor principal.",
               "La Standard y la de T2* corto se miden; la de más área es el valor principal."),
             T("Liver", "Fígado", "Hígado")),
            (T("Not validated for diagnosis", "Não validado para diagnóstico", "No validado para diagnóstico"),
             T("The numbers are a suggestion for the radiologist to review — compare with your own ROIs.",
               "Os números são uma sugestão para o radiologista revisar — compare com as suas ROIs.",
               "Los números son una sugerencia para que el radiólogo revise — compare con sus propias ROI."),
             T("AI findings", "Achados de IA", "Hallazgos de IA")),
        ],
        "videos": [],
    },
    {
        "slug": "pet-oncology",
        "icone": "alvo",
        "titulo": T("PET/CT and oncology", "PET/CT e oncologia", "PET/TC y oncología"),
        "frase": T("Fusion, SUV, MIP in 3D, tumour burden and lesions followed across studies.",
                   "Fusão, SUV, MIP em 3D, carga tumoral e lesões acompanhadas entre exames.",
                   "Fusión, SUV, MIP en 3D, carga tumoral y lesiones seguidas entre estudios."),
        "clipe": "pet",
        "extras": [
            ("pet3d", T("PET MIP in 3D, rotating.", "MIP do PET em 3D, girando.", "MIP del PET en 3D, girando.")),
            ("suv_esfera", T("SUV sphere: click on the lesion for SUVmax, SUVmean, SUVpeak, volume and TLG.",
                             "Esfera de SUV: clique na lesão e veja SUVmáx, SUVmédio, SUVpeak, volume e TLG.",
                             "Esfera de SUV: haga clic en la lesión y vea SUVmáx, SUVmedio, SUVpico, volumen y TLG.")),
        ],
        "passos": [
            T("Open the PET/CT. Drag the PET series onto the CT viewport to fuse them.",
              "Abra o PET/CT. Arraste a série do PET sobre o quadro da TC para fundir.",
              "Abra el PET/TC. Arrastre la serie del PET sobre el cuadro de la TC para fusionar."),
            T("SUV by body weight, lean mass or with glucose correction — the maximum SUV near the cursor is shown.",
              "SUV por peso, massa magra ou com correção de glicose — o SUV máximo perto do cursor aparece na tela.",
              "SUV por peso, masa magra o con corrección de glucosa — el SUV máximo cerca del cursor aparece en "
              "pantalla."),
            T("<b>Ruler ▸ SUV sphere</b>: click on the lesion on the PET and Ipê measures a 3D sphere around the point "
              "(SUVmax, SUVmean, SUVpeak, volume, TLG). The radius is set under <b>Fusion ▸ SUV sphere</b>.",
              "<b>Régua ▸ Esfera de SUV</b>: clique na lesão no PET e o Ipê mede uma esfera 3D em volta do ponto "
              "(SUVmáx, SUVmédio, SUVpeak, volume, TLG). O raio se ajusta em <b>Fusão ▸ Esfera de SUV</b>.",
              "<b>Regla ▸ Esfera de SUV</b>: haga clic en la lesión en el PET y Ipê mide una esfera 3D alrededor del "
              "punto (SUVmáx, SUVmedio, SUVpico, volumen, TLG). El radio se ajusta en <b>Fusión ▸ Esfera de SUV</b>."),
            T("<b>3D</b> ▸ MIP turns the PET into a rotating projection.",
              "<b>3D</b> ▸ MIP transforma o PET numa projeção que gira.",
              "<b>3D</b> ▸ MIP convierte el PET en una proyección que gira."),
            T("<b>Lesions</b> keeps each lesion with its measurements across dates.",
              "<b>Lesões</b> guarda cada lesão com suas medidas ao longo das datas.",
              "<b>Lesiones</b> guarda cada lesión con sus mediciones a lo largo de las fechas."),
        ],
        "recursos": [
            (T("Tumour burden", "Carga tumoral", "Carga tumoral"),
             T("FDG, PSMA and DOTA: MTV, TLG and lesion count, with follow-up.",
               "FDG, PSMA e DOTA: MTV, TLG e número de lesões, com acompanhamento.",
               "FDG, PSMA y DOTA: MTV, TLG y número de lesiones, con seguimiento."),
             T("Applications", "Aplicações", "Aplicaciones")),
            (T("Nuclear medicine", "Medicina nuclear", "Medicina nuclear"),
             T("Renogram, gastric emptying, HIDA, thyroid, parathyroid and more — Ipê returns the numbers.",
               "Renograma, esvaziamento gástrico, HIDA, tireoide, paratireoide e outros — o Ipê dá os números.",
               "Renograma, vaciamiento gástrico, HIDA, tiroides, paratiroides y otros — Ipê da los números."),
             T("Applications", "Aplicações", "Aplicaciones")),
        ],
        "videos": [],
    },
    {
        "slug": "dicom-network",
        "icone": "rede",
        "titulo": T("DICOM network and study management", "Rede DICOM e gestão de exames", "Red DICOM y gestión de estudios"),
        "frase": T("Check that every study of every modality reached the PACS, search and retrieve with C-GET, C-MOVE or DICOMweb, act as another node, and keep the archive compressed.",
                   "Confira se cada exame de cada modalidade chegou ao PACS, busque e baixe com C-GET, C-MOVE ou DICOMweb, passe-se por outro nó e mantenha o acervo comprimido.",
                   "Verifique que cada estudio de cada modalidad llegó al PACS, busque y traiga con C-GET, C-MOVE o DICOMweb, actúe como otro nodo y mantenga el archivo comprimido."),
        "clipe": "gestao",
        "extras": [
            ("pacs", T("Search the PACS: results, the series of a study, retrieve and open.",
                       "Buscar no PACS: resultados, as séries de um exame, baixar e abrir.",
                       "Buscar en el PACS: resultados, las series de un estudio, traer y abrir.")),
        ],
        "passos": [
            T("<b>Network ▸ DICOM management</b>: choose the modalities and the PACS, and the period. Ipê asks each modality what it acquired and compares it with the PACS, study by study and series by series.",
              "<b>Rede ▸ Gestão DICOM</b>: escolha as modalidades, o PACS e o período. O Ipê pergunta a cada modalidade o que foi feito e compara com o PACS, exame a exame e série a série.",
              "<b>Red ▸ Gestión DICOM</b>: elija las modalidades, el PACS y el período. Ipê pregunta a cada modalidad qué adquirió y lo compara con el PACS, estudio por estudio y serie por serie."),
            T("Missing or partial studies are marked; select them and send what is missing. <b>Automatic management</b> runs the same check on a schedule, with retries.",
              "Os exames que faltam ou estão incompletos ficam marcados; selecione e mande o que falta. A <b>Gestão automática</b> faz a mesma conferência com horário, tentando de novo se der erro.",
              "Los estudios que faltan o están incompletos quedan marcados; selecciónelos y envíe lo que falta. La <b>Gestión automática</b> hace la misma verificación con horario, reintentando si hay error."),
            T("<b>Network ▸ PACS query</b> searches any node by name, ID, date and modality; expand a study to see its series, retrieve it and open it, or send it to another node.",
              "<b>Rede ▸ Consulta PACS</b> busca em qualquer nó por nome, ID, data e modalidade; abra o exame para ver as séries, baixe e abra, ou mande para outro nó.",
              "<b>Red ▸ Consulta PACS</b> busca en cualquier nodo por nombre, ID, fecha y modalidad; abra el estudio para ver las series, tráigalo y ábralo, o envíelo a otro nodo."),
            T("Each node is retrieved with C-GET, C-MOVE or DICOMweb. In <b>As</b>, Ipê can use another registered AE title — useful when the PACS only answers to a known workstation.",
              "Cada nó é baixado por C-GET, C-MOVE ou DICOMweb. Em <b>Como</b>, o Ipê usa outro AE title cadastrado — útil quando o PACS só responde a uma estação conhecida.",
              "Cada nodo se trae por C-GET, C-MOVE o DICOMweb. En <b>Como</b>, Ipê usa otro AE title registrado — útil cuando el PACS solo responde a una estación conocida."),
        ],
        "recursos": [
            (T("Lossless compression", "Compressão sem perda", "Compresión sin pérdida"),
             T("The archive keeps images in JPEG-LS; the archive report shows how much would be saved and compresses old studies on its own. Studies sent over the network go as HTJ2K, 2 to 4 times less data, checked pixel by pixel.",
               "O acervo guarda as imagens em JPEG-LS; o relatório do acervo mostra quanto se economiza e comprime sozinho os exames antigos. Os exames vão pela rede em HTJ2K, de 2 a 4 vezes menos dados, conferidos pixel a pixel.",
               "El archivo guarda las imágenes en JPEG-LS; el informe del archivo muestra cuánto se ahorra y comprime solo los estudios antiguos. Los estudios van por la red en HTJ2K, de 2 a 4 veces menos datos, verificados píxel a píxel."),
             T("File ▸ Archive report", "Arquivo ▸ Relatório do acervo", "Archivo ▸ Informe del acervo")),
            (T("Any receiver", "Qualquer destino", "Cualquier destino"),
             T("A node that does not accept the compressed format receives the images decompressed on the fly.",
               "Um nó que não aceita o formato comprimido recebe as imagens descomprimidas na hora.",
               "Un nodo que no acepta el formato comprimido recibe las imágenes descomprimidas al momento."),
             T("Settings ▸ Network", "Configurações ▸ Rede", "Configuración ▸ Red")),
        ],
        "videos": ["v51", "v52", "v56"],
    },
    {
        "slug": "printing",
        "icone": "impressora",
        "titulo": T("DICOM print server", "Servidor de impressão DICOM", "Servidor de impresión DICOM"),
        "frase": T("Modalities print to Ipê; films wait in a list and go out on demand or by rules, to DICOM film printers, computer printers, PDF or PNG.",
                   "As modalidades imprimem no Ipê; os filmes esperam numa lista e saem quando você pede ou por regras, para impressoras DICOM de filme, impressoras do computador, PDF ou PNG.",
                   "Las modalidades imprimen en Ipê; las películas esperan en una lista y salen a pedido o por reglas, a impresoras DICOM de película, impresoras de la computadora, PDF o PNG."),
        "clipe": "impressao",
        "extras": [],
        "passos": [
            T("Point the modality's DICOM printer to Ipê (AE title and port in <b>Printing settings ▸ Servers</b>); you can have one per device or per area.",
              "Aponte a impressora DICOM da modalidade para o Ipê (AE title e porta em <b>Configurações de impressão ▸ Servidores</b>); pode haver um por aparelho ou por área.",
              "Apunte la impresora DICOM de la modalidad a Ipê (AE title y puerto en <b>Configuración de impresión ▸ Servidores</b>); puede haber uno por equipo o por área."),
            T("The first film from a new device waits until you register the source; nothing goes out on its own before that.",
              "O primeiro filme de um aparelho novo espera até a origem ser cadastrada; antes disso nada sai sozinho.",
              "La primera película de un equipo nuevo espera hasta registrar el origen; antes de eso nada sale solo."),
            T("<b>Printing ▸ Prints</b> lists every film with the patient (read from the text on the film), the sheet and the sender. <b>Send to</b> prints it when you want.",
              "<b>Impressão ▸ Impressões</b> lista cada filme com o paciente (lido do texto do filme), a folha e quem mandou. <b>Enviar para</b> imprime quando você quiser.",
              "<b>Impresión ▸ Impresiones</b> lista cada película con el paciente (leído del texto de la película), la hoja y quién la envió. <b>Enviar a</b> la imprime cuando quiera."),
            T("<b>Rules</b> send films on their own by source, modality, film size, number of sheets or time of day.",
              "<b>Regras</b> mandam os filmes sozinhas pela origem, modalidade, tamanho do filme, número de folhas ou horário.",
              "<b>Reglas</b> envían las películas solas por origen, modalidad, tamaño de película, número de hojas u horario."),
        ],
        "recursos": [
            (T("Destinations", "Destinos", "Destinos"),
             T("DICOM film printers, printers of the computer, PDF or PNG in a folder, with sheet templates.",
               "Impressoras DICOM de filme, impressoras do computador, PDF ou PNG numa pasta, com modelos de folha.",
               "Impresoras DICOM de película, impresoras de la computadora, PDF o PNG en una carpeta, con plantillas de hoja."),
             T("Printing settings ▸ Destinations", "Configurações de impressão ▸ Destinos", "Configuración de impresión ▸ Destinos")),
            (T("Dashboard and history", "Painel e histórico", "Panel e historial"),
             T("What was printed, what is stalled and the times from study to film and from film to print; every send recorded.",
               "O que foi impresso, o que está parado e os tempos do exame ao filme e do filme à impressão; cada envio registrado.",
               "Lo que se imprimió, lo que está detenido y los tiempos del estudio a la película y de la película a la impresión; cada envío registrado."),
             T("Prints ▸ Dashboard / History", "Impressões ▸ Painel / Histórico", "Impresiones ▸ Panel / Historial")),
        ],
        "videos": ["v53"],
    },
    {
        "slug": "film",
        "icone": "filme",
        "titulo": T("Film composer", "Compositor de filmes", "Compositor de películas"),
        "frase": T("Build films with your own layout, send series in batch, edit and annotate each image, and print anywhere.",
                   "Monte filmes com o seu layout, mande séries em lote, edite e anote cada imagem e imprima onde quiser.",
                   "Arme películas con su propio layout, envíe series en lote, edite y anote cada imagen e imprima donde quiera."),
        "clipe": "filme",
        "extras": [],
        "passos": [
            T("With a study open, <b>Film</b> (Ctrl+P) opens the film beside the viewports. <b>F1</b> sends the image of the viewport; <b>F2</b> the whole series, an interval or a fixed number of images spread evenly.",
              "Com um exame aberto, <b>Filme</b> (Ctrl+P) abre o filme ao lado dos quadros. <b>F1</b> manda a imagem do quadro; <b>F2</b> a série inteira, um intervalo ou uma quantidade fixa de imagens espalhadas.",
              "Con un estudio abierto, <b>Película</b> (Ctrl+P) abre la película al lado de los cuadros. <b>F1</b> envía la imagen del cuadro; <b>F2</b> la serie entera, un intervalo o una cantidad fija de imágenes repartidas."),
            T("Choose the layout, paper and orientation per sheet, the texts on the images, header, anonymization, ruler and black background.",
              "Escolha layout, papel e orientação por folha, os textos nas imagens, cabeçalho, anonimizar, régua e fundo preto.",
              "Elija layout, papel y orientación por hoja, los textos en las imágenes, encabezado, anonimizar, regla y fondo negro."),
            T("Each image is edited on its own: window, zoom, rotate, flip, swap places; arrow, text and pencil go on the film only.",
              "Cada imagem é editada sozinha: janela, zoom, girar, espelhar, trocar de lugar; seta, texto e lápis ficam só no filme.",
              "Cada imagen se edita sola: ventana, zoom, girar, espejar, cambiar de lugar; flecha, texto y lápiz quedan solo en la película."),
            T("<b>Print</b>: computer printer, PDF, JPG/PNG or a DICOM printer, all sheets or a choice. <b>Save</b> keeps the film, also inside the study.",
              "<b>Imprimir</b>: impressora do computador, PDF, JPG/PNG ou impressora DICOM, todas as folhas ou uma escolha. <b>Salvar</b> guarda o filme, também dentro do exame.",
              "<b>Imprimir</b>: impresora de la computadora, PDF, JPG/PNG o impresora DICOM, todas las hojas o una selección. <b>Guardar</b> conserva la película, también dentro del estudio."),
        ],
        "recursos": [
            (T("Film inside the study", "Filme dentro do exame", "Película dentro del estudio"),
             T("Like an AW workstation: a structured report with the layout, the finished sheets and the images, to open again anywhere.",
               "Como na estação AW: um SR com a montagem, as folhas prontas e as imagens, para abrir de novo em qualquer lugar.",
               "Como en la estación AW: un SR con el montaje, las hojas listas y las imágenes, para abrir de nuevo en cualquier lugar."),
             T("Film ▸ Save", "Filme ▸ Salvar", "Película ▸ Guardar")),
        ],
        "videos": ["v54"],
    },
    {
        "slug": "ai",
        "icone": "faisca",
        "titulo": T("AI and segmentation", "IA e segmentação", "IA y segmentación"),
        "frase": T("Organs, vertebrae, interactive segmentation and findings that you review before they count.",
                   "Órgãos, vértebras, segmentação interativa e achados que você revisa antes de valerem.",
                   "Órganos, vértebras, segmentación interactiva y hallazgos que usted revisa antes de que cuenten."),
        "clipe": "orgaos",
        "extras": [
            ("coluna", T("Vertebrae and discs labelled automatically on spine MRI.",
                         "Vértebras e discos identificados automaticamente na RM de coluna.",
                         "Vértebras y discos identificados automáticamente en la RM de columna.")),
        ],
        "passos": [
            T("Install the AI part once (it is separate and large): the installation window shows the progress.",
              "Instale a parte de IA uma vez (é separada e grande): a janela de instalação mostra o andamento.",
              "Instale la parte de IA una vez (es aparte y grande): la ventana de instalación muestra el avance."),
            T("Open a CT and press <b>AI</b>: choose the task (organs, vertebrae, nodules…). It can also run by itself "
              "when a study arrives.",
              "Abra uma TC e aperte <b>IA</b>: escolha a tarefa (órgãos, vértebras, nódulos…). Também pode rodar "
              "sozinha quando o exame chega.",
              "Abra una TC y pulse <b>IA</b>: elija la tarea (órganos, vértebras, nódulos…). También puede correr "
              "sola cuando llega el estudio."),
            T("<b>AI tasks</b> shows what is running, with cancel.",
              "<b>Tarefas de IA</b> mostra o que está rodando, com cancelar.",
              "<b>Tareas de IA</b> muestra lo que está corriendo, con cancelar."),
            T("Results come as masks you can switch on and off (<b>CAD/AI</b>) and as findings to confirm, correct or "
              "discard.",
              "O resultado vem como máscaras que ligam e desligam (<b>CAD/IA</b>) e achados para confirmar, corrigir "
              "ou descartar.",
              "El resultado viene como máscaras que se encienden y apagan (<b>CAD/IA</b>) y hallazgos para "
              "confirmar, corregir o descartar."),
        ],
        "recursos": [
            (T("Organ volumes", "Volume dos órgãos", "Volumen de los órganos"),
             T("A table of organ volumes, saved with the study.", "Uma tabela com o volume dos órgãos, gravada no "
               "exame.", "Una tabla con el volumen de los órganos, guardada en el estudio."),
             T("AI", "IA", "IA")),
            (T("Interactive segmentation", "Segmentação interativa", "Segmentación interactiva"),
             T("Draw a box around a structure and MedSAM2 segments it; edit with the Structures tools.",
               "Desenhe uma caixa em volta da estrutura e o MedSAM2 segmenta; edite com as ferramentas de Estruturas.",
               "Dibuje una caja alrededor de la estructura y MedSAM2 la segmenta; edite con las herramientas de "
               "Estructuras."),
             T("Structures", "Estruturas", "Estructuras")),
            (T("Neuro", "Neuro", "Neuro"),
             T("Evans index, callosal angle, hippocampal volumes, MRPI, synthetic T1 and FLAIR lesions.",
               "Índice de Evans, ângulo calosal, volume dos hipocampos, MRPI, T1 sintético e lesões em FLAIR.",
               "Índice de Evans, ángulo calloso, volumen de los hipocampos, MRPI, T1 sintético y lesiones en FLAIR."),
             T("Applications", "Aplicações", "Aplicaciones")),
        ],
        "videos": [],
    },
    {
        "slug": "ai-models",
        "icone": "chip",
        "titulo": T("Your own AI models", "Seus modelos de IA", "Sus modelos de IA"),
        "frase": T("Export annotated studies to train AI (nnU-Net and COCO) and bring the trained model back into Ipê.",
                   "Exporte os exames marcados para treinar IA (nnU-Net e COCO) e traga o modelo treinado para dentro "
                   "do Ipê.",
                   "Exporte los estudios marcados para entrenar IA (nnU-Net y COCO) y traiga el modelo entrenado a "
                   "Ipê."),
        "clipe": "ia_modelos",
        "legenda": "clipe_legenda_modelo",
        "extras": [
            ("ia_dataset", T("Export ▸ To train AI: volumes in the nnU-Net layout, 2D images in COCO, measurements in "
                             "JSON — no patient names in the files.",
                             "Exportar ▸ Para treinar IA: volumes no formato do nnU-Net, imagens 2D em COCO, medidas "
                             "em JSON — sem nome do paciente nos arquivos.",
                             "Exportar ▸ Para entrenar IA: volúmenes en el formato de nnU-Net, imágenes 2D en COCO, "
                             "medidas en JSON — sin nombre del paciente en los archivos.")),
        ],
        "passos": [
            T("Mark the studies: segment (Structures, 3D lesions) or draw ROIs; rulers, angles and points also go out, "
              "as coordinates.",
              "Marque os exames: segmente (Estruturas, lesões 3D) ou desenhe ROIs; réguas, ângulos e pontos também "
              "saem, como coordenadas.",
              "Marque los estudios: segmente (Estructuras, lesiones 3D) o dibuje ROI; reglas, ángulos y puntos "
              "también salen, como coordenadas."),
            T("<b>Export ▸ To train AI</b>: Ipê writes <code>nnUNet_raw</code> (images and label maps), "
              "<code>coco/annotations.json</code>, <code>medidas.json</code> and a case table.",
              "<b>Exportar ▸ Para treinar IA</b>: o Ipê grava <code>nnUNet_raw</code> (imagens e mapas de rótulos), "
              "<code>coco/annotations.json</code>, <code>medidas.json</code> e uma tabela de casos.",
              "<b>Exportar ▸ Para entrenar IA</b>: Ipê graba <code>nnUNet_raw</code> (imágenes y mapas de etiquetas), "
              "<code>coco/annotations.json</code>, <code>medidas.json</code> y una tabla de casos."),
            T("Bring the model back: a folder with <code>ipe-modelo.json</code> (a command or a Docker image), or an "
              "HTTPS server. The administrator turns it on and accepts it in <b>Settings ▸ CAD/AI ▸ External "
              "models</b>.",
              "Traga o modelo de volta: uma pasta com <code>ipe-modelo.json</code> (um comando ou uma imagem Docker), "
              "ou um servidor HTTPS. O administrador liga e aceita em <b>Configurações ▸ CAD/IA ▸ Modelos "
              "externos</b>.",
              "Traiga el modelo de vuelta: una carpeta con <code>ipe-modelo.json</code> (un comando o una imagen "
              "Docker), o un servidor HTTPS. El administrador lo enciende y lo acepta en <b>Configuración ▸ CAD/IA ▸ "
              "Modelos externos</b>."),
            T("Run it from the <b>AI</b> button on the series: masks and findings come back as SEG and SR, in the viewer, "
              "in 3D and in Ipê Web.",
              "Rode pelo botão <b>IA</b> na série: máscaras e achados voltam como SEG e SR, no visualizador, no 3D e "
              "no Ipê Web.",
              "Ejecútelo desde el botón <b>IA</b> en la serie: máscaras y hallazgos vuelven como SEG y SR, en el "
              "visor, en el 3D y en Ipê Web."),
        ],
        "recursos": [
            (T("Results made elsewhere", "Resultado feito fora", "Resultado hecho afuera"),
             T("Open a NIfTI/PNG mask and a findings JSON from any model on the active series.",
               "Abra uma máscara NIfTI/PNG e um JSON de achados de qualquer modelo sobre a série ativa.",
               "Abra una máscara NIfTI/PNG y un JSON de hallazgos de cualquier modelo sobre la serie activa."),
             T("AI ▸ Open external model result", "IA ▸ Abrir resultado de modelo externo",
               "IA ▸ Abrir resultado de modelo externo")),
            (T("Safe by default", "Seguro de fábrica", "Seguro de fábrica"),
             T("Off until the administrator turns it on; each model is accepted after showing its command or address; "
               "remote models only receive de-identified NIfTI/PNG over HTTPS, and every sending is logged.",
               "Desligado até o administrador ligar; cada modelo é aceito depois de mostrar o comando ou o endereço; "
               "os remotos só recebem NIfTI/PNG sem identificação, por HTTPS, e cada envio fica registrado.",
               "Apagado hasta que el administrador lo encienda; cada modelo se acepta después de mostrar su comando o "
               "dirección; los remotos solo reciben NIfTI/PNG sin identificación, por HTTPS, y cada envío queda "
               "registrado."),
             T("Settings ▸ CAD/AI ▸ External models", "Configurações ▸ CAD/IA ▸ Modelos externos",
               "Configuración ▸ CAD/IA ▸ Modelos externos")),
            (T("Example model", "Modelo de exemplo", "Modelo de ejemplo"),
             T("Ipê writes a folder with a manifest and a Python model that follows the contract — the starting point "
               "for developers.",
               "O Ipê grava uma pasta com um manifesto e um modelo em Python que segue o contrato — o ponto de partida "
               "para quem desenvolve.",
               "Ipê graba una carpeta con un manifiesto y un modelo en Python que sigue el contrato — el punto de "
               "partida para quien desarrolla."),
             T("External models ▸ Create the example model", "Modelos externos ▸ Criar o modelo de exemplo",
               "Modelos externos ▸ Crear el modelo de ejemplo")),
        ],
        "videos": [],
    },
    {
        "slug": "reports",
        "icone": "folha",
        "titulo": T("Reports and diagrams", "Laudos e esquemas", "Informes y esquemas"),
        "frase": T("Templates, key images, guide diagrams, PDF and DICOM SR.",
                   "Modelos, imagens-chave, esquemas-guia, PDF e DICOM SR.",
                   "Plantillas, imágenes clave, esquemas guía, PDF y DICOM SR."),
        "clipe": "esquema",
        "extras": [],
        "passos": [
            T("<b>Report</b> opens the report window with templates (CT, MG, MR, PET) and BI-RADS.",
              "<b>Laudo</b> abre a janela do laudo com modelos (TC, MG, RM, PET) e BI-RADS.",
              "<b>Informe</b> abre la ventana del informe con plantillas (TC, MG, RM, PET) y BI-RADS."),
            T("Reviewed AI findings and measurements can go into the text.",
              "Achados de IA revisados e medidas podem entrar no texto.",
              "Hallazgos de IA revisados y mediciones pueden entrar en el texto."),
            T("<b>Diagram</b>: draw on a guide drawing (face, thyroid, breasts, prostate sectors…) and save it in the "
              "study.",
              "<b>Esquema</b>: desenhe sobre um desenho-guia (face, tireoide, mamas, setores da próstata…) e grave no "
              "exame.",
              "<b>Esquema</b>: dibuje sobre un dibujo guía (cara, tiroides, mamas, sectores de la próstata…) y "
              "guárdelo en el estudio."),
            T("Tick <b>Diagrams in the report</b> and <b>Key images</b> to include them; sign to produce the PDF and "
              "the DICOM SR.",
              "Marque <b>Esquemas no laudo</b> e <b>Imagens-chave</b> para incluir; assine para gerar o PDF e o "
              "DICOM SR.",
              "Marque <b>Esquemas en el informe</b> e <b>Imágenes clave</b> para incluirlos; firme para generar el "
              "PDF y el DICOM SR."),
        ],
        "recursos": [
            (T("Your own diagrams", "Seus esquemas", "Sus esquemas"),
             T("Upload a drawing and turn it into a template, in Ipê or in the browser.",
               "Envie um desenho e transforme em modelo, no Ipê ou no navegador.",
               "Suba un dibujo y conviértalo en plantilla, en Ipê o en el navegador."),
             T("Settings ▸ Diagrams", "Configurações ▸ Esquemas", "Configuración ▸ Esquemas")),
            (T("PI-RADS for prostate MRI", "PI-RADS na RM de próstata", "PI-RADS en la RM de próstata"),
             T("Volume and PSA density (ellipsoid or automatic), each lesion on the sector map with T2, diffusion, DCE "
               "and ADC, the v2.1 category, report text and SR. Research AI models install separately, after you "
               "accept their license, and their output is marked “not for diagnosis”.",
               "Volume e densidade do PSA (elipsoide ou automático), cada lesão no mapa de setores com T2, difusão, DCE "
               "e ADC, a categoria do v2.1, o texto do laudo e o SR. Os modelos de IA de pesquisa se instalam à parte, "
               "depois de aceita a licença, e o que sai deles vem marcado “não usar para diagnóstico”.",
               "Volumen y densidad del PSA (elipsoide o automático), cada lesión en el mapa de sectores con T2, "
               "difusión, DCE y ADC, la categoría v2.1, el texto del informe y el SR. Los modelos de IA de investigación "
               "se instalan aparte, tras aceptar su licencia, y lo que sale de ellos viene marcado “no usar para "
               "diagnóstico”."),
             T("Viewer ▸ PI-RADS", "Visualizador ▸ PI-RADS", "Visor ▸ PI-RADS")),
            (T("Films and printing", "Filmes e impressão", "Películas e impresión"),
             T("Film composer; print to paper, PDF or a DICOM printer; Ipê can also receive films from modalities.",
               "Compositor de filmes; impressão em papel, PDF ou impressora DICOM; o Ipê também recebe filmes dos "
               "equipamentos.",
               "Compositor de películas; impresión en papel, PDF o impresora DICOM; Ipê también recibe películas de "
               "los equipos."),
             T("Film · Prints", "Filme · Impressões", "Película · Impresiones")),
        ],
        "videos": [],
    },
    {
        "slug": "teaching",
        "icone": "capelo",
        "titulo": T("Teach with cases", "Ensinar com casos", "Enseñar con casos"),
        "frase": T("Case lists, meeting mode and case packs that open in any browser.",
                   "Listas de casos, modo reunião e pacotes de casos que abrem em qualquer navegador.",
                   "Listas de casos, modo reunión y paquetes de casos que abren en cualquier navegador."),
        "clipe": "web_caso",
        "extras": [
            ("casos_rede", T("Case pack on the intranet: “Abrir casos” shows the network address; anyone opens it in the "
                             "browser, with or without a keyword.",
                             "Pacote de casos na intranet: o “Abrir casos” mostra o endereço da rede; qualquer um abre no "
                             "navegador, com ou sem palavra-chave.",
                             "Paquete de casos en la intranet: “Abrir casos” muestra la dirección de la red; cualquiera lo "
                             "abre en el navegador, con o sin palabra clave.")),
            ("casos_servidor", T("Publish on the server: the cases go online at the same address as Ipê Web, in an extra "
                                 "folder (casosmama), open or with a keyword.",
                                 "Publicar no servidor: os casos entram no ar no mesmo endereço do Ipê Web, numa pasta a mais "
                                 "(casosmama), livre ou com palavra-chave.",
                                 "Publicar en el servidor: los casos quedan en línea en la misma dirección del Ipê Web, en una "
                                 "carpeta más (casosmama), libre o con palabra clave.")),
        ],
        "passos": [
            T("Select the studies in the Database (Ctrl+click) ▸ right-click ▸ <b>Organize ▸ Add to list ▸ New "
              "list…</b>",
              "Selecione os exames no Banco (Ctrl+clique) ▸ botão direito ▸ <b>Organizar ▸ Adicionar à lista ▸ Nova "
              "lista…</b>",
              "Seleccione los estudios en la Base (Ctrl+clic) ▸ botón derecho ▸ <b>Organizar ▸ Agregar a la lista ▸ "
              "Nueva lista…</b>"),
            T("Right-click the list ▸ <b>Organize list</b>: case name, history, answer, report, biopsy, teaching notes "
              "and the series to show.",
              "Botão direito na lista ▸ <b>Organizar lista</b>: nome do caso, história, resposta, laudo, biópsia, "
              "notas de ensino e as séries a mostrar.",
              "Botón derecho en la lista ▸ <b>Organizar la lista</b>: nombre del caso, historia, respuesta, informe, "
              "biopsia, notas docentes y las series a mostrar."),
            T("Open each study and mark the findings (arrow, text, ruler): they appear only when the student asks for "
              "the result.",
              "Abra cada exame e marque os achados (seta, texto, régua): eles só aparecem quando o aluno pede o "
              "resultado.",
              "Abra cada estudio y marque los hallazgos (flecha, texto, regla): solo aparecen cuando el alumno pide el "
              "resultado."),
            T("Right-click the list ▸ <b>Export case pack</b>: a folder with the anonymized cases and the viewer "
              "inside. Hand it over on a USB stick, let the intranet open it (with or without a keyword) or publish it on the "
              "Ipê server.",
              "Botão direito na lista ▸ <b>Exportar pacote de casos</b>: uma pasta com os casos anonimizados e o "
              "visualizador dentro. Entregue num pen drive, deixe a intranet abrir (com ou sem palavra-chave) ou publique no "
              "servidor do Ipê.",
              "Botón derecho en la lista ▸ <b>Exportar paquete de casos</b>: una carpeta con los casos anonimizados y "
              "el visor dentro. Entréguela en un pendrive, deje que la intranet la abra (con o sin palabra clave) o publíquela "
              "en el servidor del Ipê."),
        ],
        "recursos": [
            (T("Meeting mode", "Modo reunião", "Modo reunión"),
             T("Present a list case by case, hiding the answer until you reveal it.",
               "Apresente uma lista caso a caso, escondendo a resposta até você revelar.",
               "Presente una lista caso por caso, ocultando la respuesta hasta revelarla."),
             T("Lists ▸ Meeting mode", "Listas ▸ Modo reunião", "Listas ▸ Modo reunión")),
            (T("Smart lists", "Listas inteligentes", "Listas inteligentes"),
             T("Lists that fill themselves by a filter (modality, description, tags…).",
               "Listas que se preenchem sozinhas por um filtro (modalidade, descrição, tags…).",
               "Listas que se llenan solas por un filtro (modalidad, descripción, etiquetas…)."),
             T("Lists", "Listas", "Listas")),
            (T("Opens anywhere", "Abre em qualquer lugar", "Abre en cualquier lugar"),
             T("The pack has launchers for Windows, Mac and Linux; nothing is installed and nothing leaves the "
               "computer.",
               "O pacote tem lançadores para Windows, Mac e Linux; nada é instalado e nada sai do computador.",
               "El paquete tiene lanzadores para Windows, Mac y Linux; no se instala nada y nada sale del equipo."),
             T("“Abrir casos”", "“Abrir casos”", "“Abrir casos”")),
            (T("On the intranet", "Na intranet", "En la intranet"),
             T("“Abrir casos” can serve the pack to everyone on the same network, with no Ipê username and password: "
               "open access or one keyword.",
               "O “Abrir casos” pode servir o pacote a quem estiver na mesma rede, sem usuário e senha do Ipê: acesso livre "
               "ou uma palavra-chave.",
               "“Abrir casos” puede servir el paquete a quien esté en la misma red, sin usuario ni contraseña del Ipê: "
               "acceso libre o una palabra clave."),
             T("Case list ▸ Case pack", "Lista de casos ▸ Pacote de casos", "Lista de casos ▸ Paquete de casos")),
            (T("Published on the server", "Publicado no servidor", "Publicado en el servidor"),
             T("On the server computer, the pack goes online at the Ipê Web address plus a folder you choose "
               "(http://ipe/casosmama). Manage, change the keyword or take it offline in Settings.",
               "No computador servidor, o pacote entra no ar no endereço do Ipê Web mais uma pasta que você escolhe "
               "(http://ipe/casosmama). Gerencie, troque a palavra-chave ou tire do ar nas Configurações.",
               "En el equipo servidor, el paquete queda en línea en la dirección del Ipê Web más una carpeta que usted elige "
               "(http://ipe/casosmama). Gestione, cambie la palabra clave o saque del aire en Configuración."),
             T("Settings ▸ Network ▸ Published cases", "Configurações ▸ Rede ▸ Casos publicados",
               "Configuración ▸ Red ▸ Casos publicados")),
        ],
        "videos": ["curso"],
    },
    {
        "slug": "server-web",
        "icone": "nuvem",
        "titulo": T("Server, PACS and Ipê Web", "Servidor, PACS e Ipê Web", "Servidor, PACS e Ipê Web"),
        "frase": T("One database for the whole team and a viewer in the browser, on a computer or a phone.",
                   "Um banco para a equipe toda e um visualizador no navegador, no computador ou no celular.",
                   "Una base para todo el equipo y un visor en el navegador, en la computadora o el teléfono."),
        "clipe": "web",
        "extras": [
            ("web_celular", T("Ipê Web on a phone.", "O Ipê Web no celular.", "Ipê Web en el teléfono.")),
            ("aovivo", T("Share live: right-click ▸ Share live. Guests follow your screen — slice, zoom, window, laser "
                         "and measurements —, each loading the images from the server (it is not a video).",
                         "Compartilhar ao vivo: botão direito ▸ Compartilhar ao vivo. Os convidados seguem a sua tela "
                         "— corte, zoom, janela, laser e medidas —, cada um carregando as imagens do servidor (não é "
                         "vídeo).",
                         "Compartir en vivo: clic derecho ▸ Compartir en vivo. Los invitados siguen su pantalla — "
                         "corte, zoom, ventana, láser y medidas —, cada uno cargando las imágenes del servidor (no es "
                         "video).")),
        ],
        "passos": [
            T("Run Ipê as the central server on one machine (Windows or Linux; <code>ipe server</code> runs without a "
              "window).",
              "Rode o Ipê como servidor central numa máquina (Windows ou Linux; <code>ipe server</code> roda sem "
              "janela).",
              "Ejecute Ipê como servidor central en una máquina (Windows o Linux; <code>ipe server</code> corre sin "
              "ventana)."),
            T("On each workstation, point Ipê to the server: same database, users and settings for everyone.",
              "Em cada estação, aponte o Ipê para o servidor: mesmo banco, usuários e configurações para todos.",
              "En cada estación, apunte Ipê al servidor: misma base, usuarios y configuración para todos."),
            T("In any browser, open <code>https://&lt;server&gt;:8043/web</code> and log in with the Ipê user — "
              "measurements made there show up in Ipê and vice versa.",
              "Em qualquer navegador, abra <code>https://&lt;servidor&gt;:8043/web</code> e entre com o usuário do "
              "Ipê — as medidas feitas lá aparecem no Ipê e vice-versa.",
              "En cualquier navegador, abra <code>https://&lt;servidor&gt;:8043/web</code> e ingrese con el usuario "
              "de Ipê — las mediciones hechas allí aparecen en Ipê y viceversa."),
            T("Add your PACS and modalities as DICOM nodes (<b>PACS</b>): search, download, and send.",
              "Cadastre o PACS e os equipamentos como nós DICOM (<b>PACS</b>): buscar, baixar e enviar.",
              "Registre el PACS y los equipos como nodos DICOM (<b>PACS</b>): buscar, descargar y enviar."),
        ],
        "recursos": [
            (T("DICOM management", "Gestão DICOM", "Gestión DICOM"),
             T("Checks that the studies from the modalities reached the PACS and sends what is missing.",
               "Confere se os exames dos equipamentos chegaram ao PACS e envia o que faltou.",
               "Verifica que los estudios de los equipos llegaron al PACS y envía lo que falta."),
             T("Management", "Gestão", "Gestión")),
            (T("Users and permissions", "Usuários e permissões", "Usuarios y permisos"),
             T("Profiles for doctors, technicians and administrators; HTTPS with Ipê's own certificate.",
               "Perfis para médicos, técnicos e administradores; HTTPS com certificado próprio do Ipê.",
               "Perfiles para médicos, técnicos y administradores; HTTPS con certificado propio de Ipê."),
             T("Users", "Usuários", "Usuarios")),
            (T("Automation", "Automação", "Automatización"),
             T("Routing, scheduled queries, rules by modality and AI on arrival.",
               "Roteamento, buscas agendadas, regras por modalidade e IA na chegada.",
               "Enrutamiento, búsquedas programadas, reglas por modalidad e IA a la llegada."),
             T("Settings ▸ Network", "Configurações ▸ Rede", "Configuración ▸ Red")),
            (T("Share live", "Compartilhar ao vivo", "Compartir en vivo"),
             T("Invite colleagues with a login, or a view-only guest link (4 hours, revoked when you end); they can "
               "follow you, look around on their own or take the floor. Everything goes to the access log.",
               "Convide colegas com login, ou um link de convidado só de ver (4 horas, cancelado quando você "
               "encerra); eles seguem você, andam sozinhos ou pedem a palavra. Tudo vai para o registro de acesso.",
               "Invite a colegas con usuario, o un enlace de invitado solo para ver (4 horas, revocado cuando usted "
               "termina); lo siguen, recorren solos o piden la palabra. Todo va al registro de acceso."),
             T("Ipê Web ▸ right-click ▸ Share live", "Ipê Web ▸ botão direito ▸ Compartilhar ao vivo",
               "Ipê Web ▸ clic derecho ▸ Compartir en vivo")),
            (T("Dentistry in the browser", "Odontologia no navegador", "Odontología en el navegador"),
             T("Arch, panoramic, cross-sections, canal and implants in Ipê Web, computed on the server; the plan opens "
               "the same in desktop Ipê.",
               "Arcada, panorâmica, cortes, canal e implantes no Ipê Web, calculados no servidor; o planejamento abre "
               "igual no Ipê de mesa.",
               "Arcada, panorámica, cortes, canal e implantes en Ipê Web, calculados en el servidor; la planificación "
               "abre igual en Ipê de escritorio."),
             T("Ipê Web ▸ right-click ▸ Dentistry", "Ipê Web ▸ botão direito ▸ Odontologia",
               "Ipê Web ▸ clic derecho ▸ Odontología")),
        ],
        "videos": [],
    },
    {
        "slug": "advanced-tools",
        "icone": "faisca",
        "titulo": T("Advanced tools (0.100.183)", "Ferramentas avançadas (0.100.183)",
                    "Herramientas avanzadas (0.100.183)"),
        "frase": T("Perfusion, DTI and tractography, flow, virtual endoscopy, bone removal, stitching, ECG, "
                   "annotation for AI, protocols as files and video of the viewport.",
                   "Perfusão, DTI e tratografia, fluxo, endoscopia virtual, tirar o osso, emenda, ECG, anotação para "
                   "IA, protocolos em arquivo e vídeo do quadro.",
                   "Perfusión, DTI y tractografía, flujo, endoscopia virtual, quitar el hueso, unión, ECG, anotación "
                   "para IA, protocolos en archivo y vídeo del cuadro."),
        "clipe": "n183_dti",
        "legenda": "clipe_legenda_n183",
        "extras": [
            ("n183_perfusao", T('Brain perfusion: Ipê finds the artery and the vein and makes CBF, CBV, MTT, Tmax and TTP maps.',
                'Perfusão de crânio: o Ipê acha a artéria e a veia e faz os mapas de CBF, CBV, MTT, Tmax e TTP.',
                'Perfusión cerebral: Ipê encuentra la arteria y la vena y hace los mapas de CBF, CBV, MTT, Tmax y TTP.')),
            ("n183_endoscopia", T('Virtual endoscopy from the 3D cursor, with an autopilot that follows the lumen.',
                'Endoscopia virtual a partir do cursor 3D, com piloto que segue a luz.',
                'Endoscopia virtual desde el cursor 3D, con piloto que sigue la luz.')),
            ("n183_fluxo", T('Phase-contrast flow: velocity, flow rate, volumes and regurgitant fraction in an ROI.',
                'Fluxo por contraste de fase: velocidade, vazão, volumes e fração regurgitante numa ROI.',
                'Flujo por contraste de fase: velocidad, caudal, volúmenes y fracción regurgitante en una ROI.')),
            ("n183_osso", T('Remove bone in CT angiography 3D: the vessels stay.',
                'Tirar o osso no 3D da angio-TC: ficam os vasos.',
                'Quitar el hueso en el 3D de la angio-TC: quedan los vasos.')),
            ("n183_emenda", T('Stitch whole-spine stations or radiographs in parts into one series.',
                'Emendar as estações da coluna total, ou radiografias em partes, numa série só.',
                'Unir las estaciones de la columna total, o radiografías en partes, en una sola serie.')),
            ("n183_ecg", T('DICOM ECG on grid paper, with speed, gain, filter and heart rate.',
                'ECG em DICOM no papel milimetrado, com velocidade, ganho, filtro e frequência.',
                'ECG en DICOM en papel milimetrado, con velocidad, ganancia, filtro y frecuencia.')),
            ("n183_anotacao", T('Annotate to train AI: a class tree, ROIs that get the class, JSON in and out.',
                'Anotar para treinar IA: árvore de classes, ROIs que recebem a classe, JSON de ida e volta.',
                'Anotar para entrenar IA: árbol de clases, ROIs que reciben la clase, JSON de ida y vuelta.')),
            ("n183_protocolos", T('Hanging protocols exported to a file and imported on another computer.',
                'Protocolos de exibição exportados num arquivo e importados em outro computador.',
                'Protocolos de visualización exportados en un archivo e importados en otro equipo.')),
            ("n183_video", T('Record the viewport as MP4: slices, phases, a 3D turn or live.',
                'Gravar o quadro em MP4: cortes, fases, uma volta no 3D ou ao vivo.',
                'Grabar el cuadro en MP4: cortes, fases, una vuelta en 3D o en vivo.')),
        ],
        "passos": [
            T("Open the study. The button for each tool appears on the toolbar when the study calls for it (Settings ▸ "
              "Extra toolbar buttons shows or hides them).",
              "Abra o exame. O botão de cada ferramenta aparece na barra quando o exame pede (Configurações ▸ Botões "
              "extras na barra mostra ou esconde).",
              "Abra el estudio. El botón de cada herramienta aparece en la barra cuando el estudio lo pide "
              "(Configuración ▸ Botones extra en la barra los muestra u oculta)."),
            T("<b>Perfusion</b>, <b>DTI</b>, <b>Flow</b>, <b>ECG</b> and <b>Stitch</b> open a window that finds the "
              "series by itself; click <b>Calculate</b>.",
              "<b>Perfusão</b>, <b>DTI</b>, <b>Fluxo</b>, <b>ECG</b> e <b>Emendar</b> abrem uma janela que acha a "
              "série sozinha; clique em <b>Calcular</b>.",
              "<b>Perfusión</b>, <b>DTI</b>, <b>Flujo</b>, <b>ECG</b> y <b>Unir</b> abren una ventana que encuentra "
              "la serie sola; haga clic en <b>Calcular</b>."),
            T("For <b>virtual endoscopy</b>, first mark a point inside the lumen with the 3D cursor (X key).",
              "Na <b>endoscopia virtual</b>, marque antes um ponto dentro da luz com o cursor 3D (tecla X).",
              "En la <b>endoscopia virtual</b>, marque antes un punto dentro de la luz con el cursor 3D (tecla X)."),
            T("Maps and stitched images are saved as new series of the study: they measure, print and go to PACS.",
              "Mapas e imagens emendadas são salvos como séries novas do exame: medem, imprimem e vão para o PACS.",
              "Mapas e imágenes unidas se guardan como series nuevas del estudio: se miden, imprimen y van al PACS."),
        ],
        "recursos": [
            (T("Brain perfusion", "Perfusão de crânio", "Perfusión cerebral"),
             T("CT or DSC MR; SVD deconvolution (oSVD by default); research tool, no core/penumbra thresholds.",
               "TC ou RM DSC; deconvolução SVD (oSVD de fábrica); ferramenta de pesquisa, sem limiares de núcleo/penumbra.",
               "TC o RM DSC; deconvolución SVD (oSVD de fábrica); herramienta de investigación, sin umbrales de núcleo/penumbra."),
             T("Perfusion button", "Botão Perfusão", "Botón Perfusión")),
            (T("DTI and tractography", "DTI e tratografia", "DTI y tractografía"),
             T("FA, MD, color FA; tracts from an ROI or the whole brain; TrackVis .trk export.",
               "FA, MD, FA colorido; tratos de uma ROI ou do cérebro inteiro; exporta .trk do TrackVis.",
               "FA, MD, FA color; tractos desde una ROI o el cerebro entero; exporta .trk de TrackVis."),
             T("DTI button", "Botão DTI", "Botón DTI")),
            (T("Phase-contrast flow", "Fluxo por contraste de fase", "Flujo por contraste de fase"),
             T("VENC from the header (standard, GE, Philips, Siemens); background correction; aliasing warning.",
               "VENC do cabeçalho (padrão, GE, Philips, Siemens); correção de fundo; aviso de aliasing.",
               "VENC de la cabecera (estándar, GE, Philips, Siemens); corrección de fondo; aviso de aliasing."),
             T("Flow button", "Botão Fluxo", "Botón Flujo")),
            (T("Virtual endoscopy", "Endoscopia virtual", "Endoscopia virtual"),
             T("Air or contrast lumen, adjustable threshold and field of view, autopilot, 2D viewports in sync.",
               "Luz com ar ou contraste, limiar e campo de visão ajustáveis, piloto, quadros 2D sincronizados.",
               "Luz con aire o contraste, umbral y campo de visión ajustables, piloto, cuadros 2D sincronizados."),
             T("Endoscopy button", "Botão Endoscopia", "Botón Endoscopia")),
            (T("Bone removal", "Tirar o osso", "Quitar el hueso"),
             T("Cortical bone found, grown into trabecular bone and removed; “Whole volume” undoes it.",
               "Osso cortical achado, crescido para o trabecular e tirado; “Volume inteiro” desfaz.",
               "Hueso cortical encontrado, crecido al trabecular y quitado; “Volumen entero” lo deshace."),
             T("3D ▸ Sculpt", "3D ▸ Esculpir", "3D ▸ Esculpir")),
            (T("Stitching", "Emenda", "Unión"),
             T("MR/CT stations by position with brightness matching; radiographs by the overlapping region.",
               "Estações de RM/TC pela posição, com o brilho igualado; radiografias pela região em comum.",
               "Estaciones de RM/TC por la posición, con el brillo igualado; radiografías por la región en común."),
             T("Stitch button", "Botão Emendar", "Botón Unir")),
            (T("ECG", "ECG", "ECG"),
             T("12 leads and rhythm strip on grid paper; 12.5/25/50 mm/s; 5/10/20 mm/mV; heart rate.",
               "12 derivações e ritmo no papel milimetrado; 12,5/25/50 mm/s; 5/10/20 mm/mV; frequência.",
               "12 derivaciones y ritmo en papel milimetrado; 12,5/25/50 mm/s; 5/10/20 mm/mV; frecuencia."),
             T("ECG button", "Botão ECG", "Botón ECG")),
            (T("Annotation for AI", "Anotação para IA", "Anotación para IA"),
             T("Class tree with color and label; contours as anonymous JSON; the AI export uses the classes.",
               "Árvore de classes com cor e rótulo; contornos em JSON anônimo; a exportação para IA usa as classes.",
               "Árbol de clases con color y etiqueta; contornos en JSON anónimo; la exportación para IA usa las clases."),
             T("Annotate for AI button", "Botão Anotar p/ IA", "Botón Anotar p/ IA")),
            (T("Protocols as files", "Protocolos em arquivo", "Protocolos en archivo"),
             T("Export and import .ipeprot.json, mammography included; nothing you have is deleted.",
               "Exportar e importar .ipeprot.json, mamografia inclusive; nada do que você tem é apagado.",
               "Exportar e importar .ipeprot.json, mamografía incluida; nada de lo que tiene se borra."),
             T("Settings ▸ Hanging protocols", "Configurações ▸ Protocolos de exibição",
               "Configuración ▸ Protocolos de visualización")),
            (T("Video of the viewport", "Vídeo do quadro", "Vídeo del cuadro"),
             T("Slices, phases, a 3D turn or live; MP4 or PNG; with Hide on, no patient data.",
               "Cortes, fases, uma volta no 3D ou ao vivo; MP4 ou PNG; com Ocultar, sem os dados do paciente.",
               "Cortes, fases, una vuelta en 3D o en vivo; MP4 o PNG; con Ocultar, sin los datos del paciente."),
             T("Scroll menu", "Menu da rolagem", "Menú del desplazamiento")),
        ],
        "videos": ["n183"],
    },
]

# ------------------------------------------------------------------------------------------------- tutoriais
# arquivo: site/media/tutoriais/<id>-<lingua>.mp4 (e o pôster .jpg); youtube: {lingua: código} quando publicado
TUTORIAIS = {
    "n183": {
        "titulo": T("What's new in 0.100.183: ten advanced tools", "Novidades da 0.100.183: dez ferramentas avançadas",
                    "Novedades de la 0.100.183: diez herramientas avanzadas"),
        "texto": T("Each tool explained on screen: video of the viewport, stitching, protocols as files, brain "
                   "perfusion, bone removal, annotation for AI, phase-contrast flow, ECG, DTI and virtual endoscopy. "
                   "Recorded with synthetic studies.",
                   "Cada ferramenta explicada na tela: vídeo do quadro, emenda, protocolos em arquivo, perfusão de "
                   "crânio, tirar o osso, anotação para IA, fluxo por contraste de fase, ECG, DTI e endoscopia "
                   "virtual. Gravado com exames sintéticos.",
                   "Cada herramienta explicada en pantalla: vídeo del cuadro, unión, protocolos en archivo, perfusión "
                   "cerebral, quitar el hueso, anotación para IA, flujo por contraste de fase, ECG, DTI y endoscopia "
                   "virtual. Grabado con estudios sintéticos."),
        "duracao": "2:52",
        "youtube": {},
    },
    "curso": {
        "titulo": T("How to build a course with cases", "Como montar um curso com casos",
                    "Cómo armar un curso con casos"),
        "texto": T("Select studies, add history, answer, biopsy and teaching notes, mark the images and export a case "
                   "pack that opens in the browser.",
                   "Selecionar exames, colocar história, resposta, biópsia e notas de ensino, marcar as imagens e "
                   "exportar um pacote de casos que abre no navegador.",
                   "Seleccionar estudios, poner historia, respuesta, biopsia y notas docentes, marcar las imágenes y "
                   "exportar un paquete de casos que abre en el navegador."),
        "duracao": "3:01",
        "youtube": {},
    },
    # 0.100.91: os tutoriais em vídeo (em inglês, com o texto na tela; a narração vem depois)
    "v01": {
        "grupo": "ia",
        "titulo": T('Abdominal organ segmentation (AI)', 'Segmentação de órgãos abdominais (IA)', 'Segmentación de órganos abdominales (IA)'),
        "texto": T('This video shows abdominal organ segmentation in Ipê: the AI outlines the liver with its eight Couinaud segments, the spleen, kidneys, pancreas, adrenals and gallbladder, with the volume of each one.',
                   'Este vídeo mostra a segmentação dos órgãos abdominais no Ipê: a IA contorna o fígado com os oito segmentos de Couinaud, o baço, os rins, o pâncreas, as adrenais e a vesícula, com o volume de cada um.',
                   'Este video muestra la segmentación de órganos abdominales en Ipê: la IA contornea el hígado con sus ocho segmentos de Couinaud, el bazo, los riñones, el páncreas, las suprarrenales y la vesícula, con el volumen de cada uno.'),
        "duracao": "1:39",
        "youtube": {},
    },
    "v05": {
        "grupo": "ia",
        "titulo": T('Body composition at L3 (AI)', 'Composição corporal em L3 (IA)', 'Composición corporal en L3 (IA)'),
        "texto": T('This video shows body composition in Ipê: on an abdominal CT, the AI finds the L3 vertebra and measures skeletal muscle and visceral, subcutaneous and intermuscular fat, plus the attenuation of the liver and spleen.',
                   'Este vídeo mostra a composição corporal no Ipê: numa TC de abdome, a IA acha a vértebra L3 e mede o músculo esquelético e a gordura visceral, subcutânea e intermuscular, além da atenuação do fígado e do baço.',
                   'Este video muestra la composición corporal en Ipê: en una TC de abdomen, la IA encuentra la vértebra L3 y mide el músculo esquelético y la grasa visceral, subcutánea e intermuscular, además de la atenuación del hígado y del bazo.'),
        "duracao": "1:52",
        "youtube": {},
    },
    "v10": {
        "grupo": "ia",
        "titulo": T('Spine levels and the transitional vertebra (AI)', 'Níveis da coluna e vértebra de transição (IA)', 'Niveles de la columna y vértebra de transición (IA)'),
        "texto": T('This video shows how Ipê names the vertebrae and the discs on a spine CT or MR, and how to adjust the numbering when there is a transitional vertebra.',
                   'Este vídeo mostra como o Ipê dá nome às vértebras e aos discos numa TC ou RM de coluna, e como ajustar a numeração quando há uma vértebra de transição.',
                   'Este video muestra cómo Ipê nombra las vértebras y los discos en una TC o RM de columna, y cómo ajustar la numeración cuando hay una vértebra de transición.'),
        "duracao": "1:31",
        "youtube": {},
    },
    "v19": {
        "grupo": "ia",
        "titulo": T('Reviewing AI findings and sending them to the report', 'Revisar os achados de IA e mandar ao laudo', 'Revisar los hallazgos de IA y enviarlos al informe'),
        "texto": T('Every AI in Ipê leaves its results as suggestions. This video shows how to review them: go to the image, confirm, correct or discard each finding, and send what you confirmed to the report.',
                   'Toda IA do Ipê deixa os resultados como sugestões. Este vídeo mostra como revisar: ir até a imagem, confirmar, corrigir ou descartar cada achado, e mandar ao laudo o que você confirmou.',
                   'Cada IA de Ipê deja sus resultados como sugerencias. Este video muestra cómo revisarlos: ir a la imagen, confirmar, corregir o descartar cada hallazgo, y enviar al informe lo que confirmó.'),
        "duracao": "1:40",
        "youtube": {},
    },
    "v23": {
        "grupo": "mama",
        "titulo": T('Mammography display protocols', 'Protocolos de exibição da mamografia', 'Protocolos de visualización de la mamografía'),
        "texto": T('This video shows how Ipê displays a mammogram: the protocol with its stages, the comparison with priors, the quadrant zoom, tomosynthesis with slab and MIP, and the use of two monitors.',
                   'Este vídeo mostra como o Ipê apresenta uma mamografia: o protocolo com as etapas, a comparação com os anteriores, o zoom por quadrante, a tomossíntese com espessura e MIP, e o uso de dois monitores.',
                   'Este video muestra cómo Ipê presenta una mamografía: el protocolo con sus etapas, la comparación con los anteriores, el zoom por cuadrante, la tomosíntesis con espesor y MIP, y el uso de dos monitores.'),
        "duracao": "2:12",
        "youtube": {},
    },
    "v24": {
        "grupo": "mama",
        "titulo": T('Breast density', 'Densidade mamária', 'Densidad mamaria'),
        "texto": T('This video shows breast density in Ipê: a neural network suggests the BI-RADS category from the four views, you confirm it or change it, send it to the report, and review many exams in a queue.',
                   'Este vídeo mostra a densidade mamária no Ipê: uma rede neural sugere a categoria BI-RADS a partir das quatro incidências, você confirma ou troca, manda ao laudo e revisa muitos exames numa fila.',
                   'Este video muestra la densidad mamaria en Ipê: una red neuronal sugiere la categoría BI-RADS a partir de las cuatro incidencias, usted la confirma o la cambia, la envía al informe y revisa muchos estudios en una fila.'),
        "duracao": "1:57",
        "youtube": {},
    },
    "v35": {
        "grupo": "pet",
        "titulo": T('PET/CT reading', 'Leitura do PET/CT', 'Lectura del PET/CT'),
        "texto": T('This video shows how to read a PET/CT in Ipê: the PET reading layout, jumping from the MIP to the slices, finding the maximum SUV, measuring a region, and the liver and mediastinum references.',
                   'Este vídeo mostra como ler um PET/CT no Ipê: o arranjo da leitura do PET, pular do MIP para os cortes, achar o SUV máximo, medir uma região e as referências de fígado e mediastino.',
                   'Este video muestra cómo leer un PET/CT en Ipê: el arreglo de lectura del PET, saltar del MIP a los cortes, buscar el SUV máximo, medir una región y las referencias de hígado y mediastino.'),
        "duracao": "2:01",
        "youtube": {},
    },
    "v38": {
        "grupo": "pet",
        "titulo": T('Fusion: PET over CT', 'Fusão: PET sobre a TC', 'Fusión: PET sobre la TC'),
        "texto": T('This video shows how to overlay one series on another in Ipê, such as PET on CT: choosing the series, adjusting opacity, color and window, and carrying the fusion to the three planes.',
                   'Este vídeo mostra como sobrepor uma série a outra no Ipê, como o PET sobre a TC: escolher a série, ajustar opacidade, cor e janela, e levar a fusão aos três planos.',
                   'Este video muestra cómo superponer una serie sobre otra en Ipê, como el PET sobre la TC: elegir la serie, ajustar la opacidad, el color y la ventana, y llevar la fusión a los tres planos.'),
        "duracao": "1:28",
        "youtube": {},
    },
    "v39": {
        "grupo": "vis",
        "titulo": T('MPR, oblique and curved reformats', 'MPR, oblíquo e curvo', 'MPR, reformateo oblicuo y curvo'),
        "texto": T('This video shows multiplanar reformats in Ipê: the three planes, the crosshair, slab thickness with MIP, an oblique plane, and a curved plane along a structure.',
                   'Este vídeo mostra as reconstruções multiplanares no Ipê: os três planos, a cruz, a espessura com MIP, um plano oblíquo e um plano curvo ao longo de uma estrutura.',
                   'Este video muestra las reconstrucciones multiplanares en Ipê: los tres planos, la cruz, el espesor con MIP, un plano oblicuo y un plano curvo a lo largo de una estructura.'),
        "duracao": "1:47",
        "youtube": {},
    },
    "v40": {
        "grupo": "vis",
        "titulo": T('3D: volume rendering, cutting and presets', '3D: renderização de volume, cortes e presets', '3D: renderizado de volumen, cortes y presets'),
        "texto": T('This video shows the 3D in Ipê: opening a volume, rotating it, choosing a preset, cutting the volume to look inside, and the surface and MIP modes.',
                   'Este vídeo mostra o 3D no Ipê: abrir um volume, girar, escolher um preset, cortar o volume para ver por dentro, e os modos superfície e MIP.',
                   'Este video muestra el 3D en Ipê: abrir un volumen, girarlo, elegir un preset, cortar el volumen para ver por dentro, y los modos superficie y MIP.'),
        "duracao": "1:47",
        "youtube": {},
    },
    "v41": {
        "grupo": "vis",
        "titulo": T('Structures: editing segmentation masks', 'Estruturas: editar máscaras de segmentação', 'Estructuras: editar máscaras de segmentación'),
        "texto": T('This video shows the Structures window in Ipê, where you correct segmentation masks: importing the AI masks, painting with the brush, correcting, the extra tools, and saving as DICOM SEG or RTSTRUCT.',
                   'Este vídeo mostra a janela Estruturas do Ipê, onde se corrigem as máscaras de segmentação: importar as máscaras da IA, pintar com o pincel, corrigir, as ferramentas extras e gravar como DICOM SEG ou RTSTRUCT.',
                   'Este video muestra la ventana Estructuras de Ipê, donde se corrigen las máscaras de segmentación: importar las máscaras de la IA, pintar con el pincel, corregir, las herramientas extra y guardar como DICOM SEG o RTSTRUCT.'),
        "duracao": "1:58",
        "youtube": {},
    },
    "v42": {
        "grupo": "vis",
        "titulo": T('3D segmentation by click', 'Segmentação 3D por clique', 'Segmentación 3D con un clic'),
        "texto": T('This video shows the 3D segmentation by click in Ipê: one click on a lesion grows the region in three dimensions and gives volume, SUV and TLG, ready for the report and for follow-up.',
                   'Este vídeo mostra a segmentação 3D por clique no Ipê: um clique numa lesão faz a região crescer em três dimensões e dá volume, SUV e TLG, prontos para o laudo e o seguimento.',
                   'Este video muestra la segmentación 3D con un clic en Ipê: un clic en una lesión hace crecer la región en tres dimensiones y da volumen, SUV y TLG, listos para el informe y el seguimiento.'),
        "duracao": "1:41",
        "youtube": {},
    },
    "v43": {
        "grupo": "vis",
        "titulo": T('Export a 3D model (STL, OBJ, GLB, 3MF)', 'Exportar um modelo 3D (STL, OBJ, GLB, 3MF)', 'Exportar un modelo 3D (STL, OBJ, GLB, 3MF)'),
        "texto": T('This video shows how to turn what you see into a 3D model in Ipê, for 3D printing, Blender, PowerPoint or the browser: from the 3D view, with the AI segmentations as colored parts.',
                   'Este vídeo mostra como transformar o que você vê num modelo 3D no Ipê, para impressão 3D, Blender, PowerPoint ou o navegador: a partir do 3D, com as segmentações da IA como peças coloridas.',
                   'Este video muestra cómo convertir lo que ve en un modelo 3D en Ipê, para impresión 3D, Blender, PowerPoint o el navegador: desde la vista 3D, con las segmentaciones de la IA como piezas de colores.'),
        "duracao": "1:31",
        "youtube": {},
    },
    "v44": {
        "grupo": "vis",
        "titulo": T('3D ruler, intensity profile and calibration', 'Régua 3D, perfil de intensidade e calibração', 'Regla 3D, perfil de intensidad y calibración'),
        "texto": T('This video shows three measuring tools in Ipê: the 3D ruler between two slices, the intensity profile along a line, the pixel value, and calibration for images without a known scale.',
                   'Este vídeo mostra ferramentas de medida do Ipê: a régua 3D entre dois cortes, o perfil de intensidade ao longo de uma linha, o valor do pixel e a calibração para imagens sem escala conhecida.',
                   'Este video muestra herramientas de medición de Ipê: la regla 3D entre dos cortes, el perfil de intensidad a lo largo de una línea, el valor del píxel y la calibración para imágenes sin escala conocida.'),
        "duracao": "1:50",
        "youtube": {},
    },
    "v51": {
        "grupo": "rede",
        "titulo": T('DICOM management: modality studies on the PACS', 'Gestão DICOM: os exames das modalidades no PACS', 'Gestión DICOM: los estudios de las modalidades en el PACS'),
        "texto": T('This video shows DICOM management in Ipê: it asks each modality what it acquired, checks whether every study and every series is on the PACS, and sends what is missing, by hand or on a schedule.',
                   'Este vídeo mostra a gestão DICOM do Ipê: ela pergunta a cada modalidade o que foi feito, confere se cada exame e cada série estão no PACS e manda o que falta, à mão ou com horário.',
                   'Este video muestra la gestión DICOM de Ipê: pregunta a cada modalidad qué adquirió, verifica si cada estudio y cada serie están en el PACS y envía lo que falta, a mano o con horario.'),
        "duracao": "2:50",
        "youtube": {},
    },
    "v52": {
        "grupo": "rede",
        "titulo": T('Search and retrieve studies from the PACS', 'Buscar e baixar exames do PACS', 'Buscar y traer estudios del PACS'),
        "texto": T('This video shows how to search the PACS or any other DICOM node from Ipê, look at the series of a study, retrieve it and open it, and send it on to other nodes.',
                   'Este vídeo mostra como buscar no PACS ou em qualquer outro nó DICOM pelo Ipê, ver as séries de um exame, baixar e abrir, e mandar para outros nós.',
                   'Este video muestra cómo buscar en el PACS o en cualquier otro nodo DICOM desde Ipê, ver las series de un estudio, traerlo y abrirlo, y enviarlo a otros nodos.'),
        "duracao": "2:08",
        "youtube": {},
    },
    "v53": {
        "grupo": "rede",
        "titulo": T('Printing: Ipê as a DICOM print server', 'Impressão: o Ipê como servidor de impressão DICOM', 'Impresión: Ipê como servidor de impresión DICOM'),
        "texto": T('This video shows printing in Ipê. Ipê is a DICOM printer on the network: modalities print to it, the films wait in a list, and they go out on demand or by rules, to a DICOM film printer, a computer printer, PDF or PNG.',
                   'Este vídeo mostra a impressão no Ipê. O Ipê é uma impressora DICOM na rede: as modalidades imprimem nele, os filmes esperam numa lista e saem quando você pede ou por regras, para uma impressora DICOM de filme, uma impressora do computador, PDF ou PNG.',
                   'Este video muestra la impresión en Ipê. Ipê es una impresora DICOM en la red: las modalidades imprimen en él, las películas esperan en una lista y salen a pedido o por reglas, a una impresora DICOM de película, una impresora de la computadora, PDF o PNG.'),
        "duracao": "2:56",
        "youtube": {},
    },
    "v54": {
        "grupo": "rede",
        "titulo": T('Film composer: build, edit and print films', 'Compositor de filmes: montar, editar e imprimir', 'Compositor de películas: armar, editar e imprimir'),
        "texto": T('This video shows the film composer in Ipê. You build films with your own layout, send whole series in batch, edit each image, write on it, and print to a DICOM film printer, a computer printer, PDF or images.',
                   'Este vídeo mostra o compositor de filmes do Ipê. Você monta filmes com o seu layout, manda séries inteiras em lote, edita cada imagem, escreve sobre ela e imprime numa impressora DICOM de filme, numa impressora do computador, em PDF ou em imagens.',
                   'Este video muestra el compositor de películas de Ipê. Usted arma películas con su propio layout, envía series enteras en lote, edita cada imagen, escribe sobre ella e imprime en una impresora DICOM de película, una impresora de la computadora, PDF o imágenes.'),
        "duracao": "3:04",
        "youtube": {},
    },
    "v56": {
        "grupo": "rede",
        "titulo": T('External call: open studies from the RIS, a link or the command line', 'Chamada externa: abrir exames pelo RIS, por link ou pela linha de comando', 'Llamada externa: abrir estudios desde el RIS, un enlace o la línea de comandos'),
        "texto": T('How a RIS, a web page, a script or the command line opens the right study in Ipê: ipe-cli, the local HTTP API (also IHE Invoke Image Display), ipe:// links, OsiriX aliases and encrypted links. If the study is not here, Ipê searches a DICOM node, downloads it and opens it.',
                   'Como um RIS, uma página web, um script ou a linha de comando abre o exame certo no Ipê: ipe-cli, a API HTTP local (também IHE Invoke Image Display), links ipe://, apelidos do OsiriX e link cifrado. Se o exame não está aqui, o Ipê busca num nó DICOM, baixa e abre.',
                   'Cómo un RIS, una página web, un script o la línea de comandos abre el estudio correcto en Ipê: ipe-cli, la API HTTP local (también IHE Invoke Image Display), enlaces ipe://, alias de OsiriX y enlace cifrado. Si el estudio no está aquí, Ipê lo busca en un nodo DICOM, lo trae y lo abre.'),
        "duracao": "4:02",
        "youtube": {},
    },
    "v55": {
        "grupo": "mama",
        "titulo": T('Mammography with breast implants: erasing the silicone', 'Mamografia com implante: apagar o silicone', 'Mamografía con implantes: borrar la silicona'),
        "texto": T('This video shows how Ipê handles mammograms with silicone implants: the very bright implant is brought down to the level of the breast tissue, so the window shows the tissue around it, and the corrected copy can be ready when the study arrives.',
                   'Este vídeo mostra como o Ipê trata a mamografia com implante de silicone: o implante, muito claro, desce ao nível do tecido da mama, a janela passa a mostrar o tecido em volta, e a cópia corrigida pode ficar pronta quando o exame chega.',
                   'Este video muestra cómo Ipê trata las mamografías con implantes de silicona: el implante, muy brillante, baja al nivel del tejido mamario, así la ventana muestra el tejido alrededor, y la copia corregida puede estar lista cuando llega el estudio.'),
        "duracao": "2:15",
        "youtube": {},
    },
}

#: os grupos da página de vídeos, na ordem
GRUPOS_DE_TUTORIAIS = [
    ("ia", T("Artificial intelligence", "Inteligência artificial", "Inteligencia artificial")),
    ("mama", T("Breast imaging", "Mama", "Mama")),
    ("pet", T("PET/CT and oncology", "PET/CT e oncologia", "PET/CT y oncología")),
    ("rede", T("Network, printing and film", "Rede, impressão e filme", "Red, impresión y película")),
    ("vis", T("Viewer: MPR, 3D and segmentation", "Visualizador: MPR, 3D e segmentação",
              "Visor: MPR, 3D y segmentación")),
]

# --------------------------------------------------------------------------------------------------- começar
COMECAR = {
    "titulo": T("Get started", "Começar", "Empezar"),
    "texto": T("Install, choose how Ipê will be used and bring in your studies.",
               "Instale, escolha como o Ipê será usado e traga seus exames.",
               "Instale, elija cómo se usará Ipê y traiga sus estudios."),
    "sistemas": [
        ("Windows", T("<code>Ipe-&lt;version&gt;-windows-installer.exe</code>: installs in your user profile, no administrator "
                      "rights. The first screen asks for the language.",
                      "<code>Ipe-&lt;versão&gt;-windows-installer.exe</code>: instala no seu perfil, sem pedir administrador. A "
                      "primeira tela pergunta o idioma.",
                      "<code>Ipe-&lt;versión&gt;-windows-installer.exe</code>: instala en su perfil, sin pedir administrador. "
                      "La primera pantalla pregunta el idioma.")),
        ("macOS", T("<code>.dmg</code> for Apple silicon or Intel, signed and notarized by Apple. Experimental.",
                    "<code>.dmg</code> para chip Apple ou Intel, assinado e notarizado pela Apple. Experimental.",
                    "<code>.dmg</code> para chip Apple o Intel, firmado y notarizado por Apple. Experimental.")),
        ("Linux", T("<code>.deb</code> for Debian/Ubuntu (<code>sudo apt install ./Ipe-…deb</code>) or the portable "
                    "<code>.tar.gz</code> for any distribution.",
                    "<code>.deb</code> para Debian/Ubuntu (<code>sudo apt install ./Ipe-…deb</code>) ou o "
                    "<code>.tar.gz</code> portátil para qualquer distribuição.",
                    "<code>.deb</code> para Debian/Ubuntu (<code>sudo apt install ./Ipe-…deb</code>) o el "
                    "<code>.tar.gz</code> portátil para cualquier distribución.")),
    ],
    "passos": [
        T("On the first run, choose: <b>one user</b>, <b>several users on this computer</b> or <b>central server</b>. "
          "You can change it later.",
          "Na primeira vez, escolha: <b>um usuário</b>, <b>vários usuários neste computador</b> ou <b>servidor "
          "central</b>. Dá para mudar depois.",
          "La primera vez, elija: <b>un usuario</b>, <b>varios usuarios en esta computadora</b> o <b>servidor "
          "central</b>. Se puede cambiar después."),
        T("Bring studies in: <b>Import</b> (folder, CD/DVD, ZIP — or drag onto the window) or <b>PACS</b> to search "
          "and download.",
          "Traga exames: <b>Importar</b> (pasta, CD/DVD, ZIP — ou arraste para a janela) ou <b>PACS</b> para buscar "
          "e baixar.",
          "Traiga estudios: <b>Importar</b> (carpeta, CD/DVD, ZIP — o arrástrelos a la ventana) o <b>PACS</b> para "
          "buscar y descargar."),
        T("No studies at hand? <b>Help ▸ Generate test studies</b> creates phantoms to try everything.",
          "Sem exames à mão? <b>Ajuda ▸ Gerar exames de teste</b> cria fantomas para testar tudo.",
          "¿Sin estudios a mano? <b>Ayuda ▸ Generar estudios de prueba</b> crea fantomas para probarlo todo."),
        T("Updates: <b>Help ▸ Check for updates</b>, straight from GitHub or through your server.",
          "Atualizações: <b>Ajuda ▸ Procurar atualizações</b>, direto do GitHub ou pelo seu servidor.",
          "Actualizaciones: <b>Ayuda ▸ Buscar actualizaciones</b>, directo de GitHub o por su servidor."),
    ],
    "ia": T("The AI part (organ segmentation and other models) is optional and installed separately, from inside Ipê.",
            "A parte de IA (segmentação de órgãos e outros modelos) é opcional e instalada à parte, de dentro do Ipê.",
            "La parte de IA (segmentación de órganos y otros modelos) es opcional y se instala aparte, desde Ipê."),
}


# --------------------------------------------------------------------------------------------------- baixar
# `sufixo` casa com o fim do nome do arquivo no release (os nomes levam a versão: Ipe-<v>-windows-installer.exe).
BAIXAR = {
    "titulo": T("Download Ipê", "Baixar o Ipê", "Descargar Ipê"),
    "texto": T("Free. Pick your system and click the big button. Nothing to create, no account.",
               "Grátis. Escolha o seu sistema e clique no botão grande. Sem cadastro, sem conta.",
               "Gratis. Elija su sistema y haga clic en el botón grande. Sin registro, sin cuenta."),
    "versao": T("Latest version", "Última versão", "Última versión"),
    "aviso_titulo": T("Read this first if you use Windows: it will show a security warning",
                      "Leia antes, se usa Windows: ele vai mostrar um aviso de segurança",
                      "Lea esto primero si usa Windows: mostrará un aviso de seguridad"),
    "aviso_texto": T(
        "On <b>macOS</b> Ipê is signed and notarized by Apple, and on <b>Linux</b> there is no warning: just "
        "install. The <b>Windows</b> installer is not digitally signed yet (the certificate is on its way), so "
        "Windows and some browsers will say the file is \"unknown\" or \"unsafe\". <b>This is expected.</b> You "
        "have to allow it yourself, once; the steps are below. Every release also publishes a <b>signed</b> list "
        "of checksums (SHA-256), and Ipê checks that signature itself before installing an update.",
        "No <b>macOS</b> o Ipê é assinado e notarizado pela Apple, e no <b>Linux</b> não há aviso: é só instalar. "
        "O instalador do <b>Windows</b> ainda não é assinado digitalmente (o certificado está a caminho), por isso "
        "o Windows e alguns navegadores vão dizer que o arquivo é \"desconhecido\" ou \"não seguro\". <b>Isso é "
        "esperado.</b> Você precisa liberar sozinho, uma vez; os passos estão abaixo. Cada versão também publica "
        "a lista das somas de verificação (SHA-256) <b>assinada</b>, e o próprio Ipê confere essa assinatura antes "
        "de instalar uma atualização.",
        "En <b>macOS</b> Ipê está firmado y notarizado por Apple, y en <b>Linux</b> no hay aviso: basta con "
        "instalar. El instalador de <b>Windows</b> aún no está firmado digitalmente (el certificado está en "
        "camino), por eso Windows y algunos navegadores dirán que el archivo es \"desconocido\" o \"no "
        "seguro\". <b>Es lo esperado.</b> Debe permitirlo usted mismo, una vez; los pasos están abajo. Cada "
        "versión también publica la lista de sumas de verificación (SHA-256) <b>firmada</b>, y el propio Ipê "
        "comprueba esa firma antes de instalar una actualización."),
    "sugerido": T("Recommended for your system", "Recomendado para o seu sistema", "Recomendado para su sistema"),
    "baixar": T("Download", "Baixar", "Descargar"),
    "abrir_release": T("Download page on GitHub", "Página de download no GitHub", "Página de descarga en GitHub"),
    "liberar": T("How to allow it", "Como liberar", "Cómo permitirlo"),
    "carregando": T("checking the latest version…", "verificando a última versão…", "comprobando la última versión…"),
    "sistemas": [
        {"id": "windows", "nome": "Windows", "req": T("Windows 10 or 11, 64-bit", "Windows 10 ou 11, 64 bits",
                                                       "Windows 10 u 11, 64 bits"),
         "botoes": [
             ("windows-installer.exe", T("Installer", "Instalador", "Instalador"),
              T("Recommended. Installs for your user, no administrator needed.",
                "Recomendado. Instala só para você, sem pedir administrador.",
                "Recomendado. Se instala solo para usted, sin pedir administrador."), True),
             ("windows-portable.zip", T("Portable", "Portátil", "Portátil"),
              T("No installation: extract the ZIP and run Ipe.exe. Good for a USB drive.",
                "Sem instalar: extraia o ZIP e abra o Ipe.exe. Bom para pen drive.",
                "Sin instalar: extraiga el ZIP y abra Ipe.exe. Bueno para una memoria USB."), False)],
         "passos": [
             T("Open the downloaded file. A blue window says <b>\"Windows protected your PC\"</b>.",
               "Abra o arquivo baixado. Uma janela azul diz <b>\"O Windows protegeu o computador\"</b>.",
               "Abra el archivo descargado. Una ventana azul dice <b>\"Windows protegió su PC\"</b>."),
             T("Click <b>More info</b> (small link in the text), then <b>Run anyway</b>.",
               "Clique em <b>Mais informações</b> (link pequeno no texto) e depois em <b>Executar assim mesmo</b>.",
               "Haga clic en <b>Más información</b> (enlace pequeño en el texto) y luego en <b>Ejecutar de todas "
               "formas</b>."),
             T("Edge or Chrome may say the file \"is not commonly downloaded\": choose <b>Keep</b> (in the "
               "downloads list, the three dots ▸ Keep ▸ Keep anyway).",
               "O Edge ou o Chrome podem dizer que o arquivo \"não é baixado com frequência\": escolha "
               "<b>Manter</b> (na lista de downloads, os três pontinhos ▸ Manter ▸ Manter mesmo assim).",
               "Edge o Chrome pueden decir que el archivo \"no se descarga habitualmente\": elija <b>Conservar</b> "
               "(en la lista de descargas, los tres puntos ▸ Conservar ▸ Conservar de todas formas)."),
             T("Portable ZIP: right-click the ZIP ▸ <b>Properties</b> ▸ tick <b>Unblock</b> ▸ OK, and only then "
               "extract.",
               "ZIP portátil: botão direito no ZIP ▸ <b>Propriedades</b> ▸ marque <b>Desbloquear</b> ▸ OK, e só "
               "depois extraia.",
               "ZIP portátil: clic derecho en el ZIP ▸ <b>Propiedades</b> ▸ marque <b>Desbloquear</b> ▸ Aceptar, y "
               "solo después extraiga."),
             T("An antivirus may also complain. If it blocks the file, add an exception for it.",
               "Um antivírus também pode reclamar. Se ele bloquear o arquivo, crie uma exceção para ele.",
               "Un antivirus también puede quejarse. Si bloquea el archivo, cree una excepción para él.")]},
        {"id": "macos", "nome": "macOS", "req": T("macOS 12 or newer", "macOS 12 ou mais novo",
                                                   "macOS 12 o más nuevo"),
         "botoes": [
             ("macos-arm64.dmg", T("Apple Silicon (M1, M2, M3, M4…)", "Apple Silicon (M1, M2, M3, M4…)",
                                   "Apple Silicon (M1, M2, M3, M4…)"),
              T("Macs from 2020 onwards.", "Macs de 2020 em diante.", "Macs de 2020 en adelante."), True),
             ("macos-x86_64.dmg", T("Intel", "Intel", "Intel"),
              T("Older Macs.", "Macs mais antigos.", "Macs más antiguos."), False)],
         "dica": T("Not sure which one? Apple menu ▸ <b>About This Mac</b>. \"Chip: Apple M…\" is Apple Silicon; "
                   "\"Processor: Intel…\" is Intel.",
                   "Não sabe qual? Menu Apple ▸ <b>Sobre Este Mac</b>. \"Chip: Apple M…\" é Apple Silicon; "
                   "\"Processador: Intel…\" é Intel.",
                   "¿No sabe cuál? Menú Apple ▸ <b>Acerca de este Mac</b>. \"Chip: Apple M…\" es Apple Silicon; "
                   "\"Procesador: Intel…\" es Intel."),
         "passos": [
             T("Open the <code>.dmg</code> and drag <b>Ipe</b> to the <b>Applications</b> folder.",
               "Abra o <code>.dmg</code> e arraste o <b>Ipe</b> para a pasta <b>Aplicativos</b>.",
               "Abra el <code>.dmg</code> y arrastre <b>Ipe</b> a la carpeta <b>Aplicaciones</b>."),
             T("Double-click <b>Ipe</b> in Applications. The first time, macOS asks whether to open an app "
               "downloaded from the internet and shows that Apple checked it: click <b>Open</b>.",
               "Dê duplo clique no <b>Ipe</b> em Aplicativos. Na primeira vez, o macOS pergunta se quer abrir um app "
               "baixado da internet e mostra que a Apple o verificou: clique em <b>Abrir</b>.",
               "Haga doble clic en <b>Ipe</b> en Aplicaciones. La primera vez, macOS pregunta si desea abrir una app "
               "descargada de internet y muestra que Apple la verificó: haga clic en <b>Abrir</b>."),
             T("After this, it opens normally. The macOS version is still experimental.",
               "Depois disso, abre normalmente. A versão para macOS ainda é experimental.",
               "Después de esto, abre con normalidad. La versión para macOS aún es experimental.")]},
        {"id": "linux", "nome": "Linux", "req": T("64-bit (x86_64)", "64 bits (x86_64)", "64 bits (x86_64)"),
         "botoes": [
             ("linux-amd64.deb", T(".deb package", "Pacote .deb", "Paquete .deb"),
              T("Debian, Ubuntu, Mint and relatives. Recommended.",
                "Debian, Ubuntu, Mint e parentes. Recomendado.",
                "Debian, Ubuntu, Mint y afines. Recomendado."), True),
             ("linux-portable.tar.gz", T("Portable", "Portátil", "Portátil"),
              T("Any distribution. Extract and run.", "Qualquer distribuição. Extraia e execute.",
                "Cualquier distribución. Extraiga y ejecute."), False)],
         "passos": [
             T("Linux shows no warning, but the file must be opened with a command. Open the <b>Terminal</b> in the "
               "folder where you saved it (usually Downloads).",
               "O Linux não mostra aviso, mas o arquivo precisa ser aberto por um comando. Abra o <b>Terminal</b> "
               "na pasta onde salvou (normalmente Downloads).",
               "Linux no muestra aviso, pero el archivo debe abrirse con un comando. Abra la <b>Terminal</b> en la "
               "carpeta donde lo guardó (normalmente Descargas)."),
             T(".deb: <code>sudo apt install ./Ipe-*-linux-amd64.deb</code> (asks your password). Then start "
               "<b>Ipê</b> from the applications menu, or run <code>ipe-viewer</code>.",
               ".deb: <code>sudo apt install ./Ipe-*-linux-amd64.deb</code> (pede a sua senha). Depois abra o "
               "<b>Ipê</b> pelo menu de aplicativos, ou rode <code>ipe-viewer</code>.",
               ".deb: <code>sudo apt install ./Ipe-*-linux-amd64.deb</code> (pide su contraseña). Luego abra "
               "<b>Ipê</b> desde el menú de aplicaciones, o ejecute <code>ipe-viewer</code>."),
             T("Portable: <code>tar xzf Ipe-*-linux-portable.tar.gz</code>, then <code>cd Ipe &amp;&amp; ./install.sh</code> "
               "(installs for your user, no administrator) — or just run <code>./Ipe/Ipe</code>.",
               "Portátil: <code>tar xzf Ipe-*-linux-portable.tar.gz</code>, depois <code>cd Ipe &amp;&amp; ./install.sh</code> "
               "(instala para o seu usuário, sem administrador) — ou só execute <code>./Ipe/Ipe</code>.",
               "Portátil: <code>tar xzf Ipe-*-linux-portable.tar.gz</code>, luego <code>cd Ipe &amp;&amp; ./install.sh</code> "
               "(se instala para su usuario, sin administrador) — o solo ejecute <code>./Ipe/Ipe</code>.")]},
    ],
    "sha_titulo": T("Check the file (optional)", "Conferir o arquivo (opcional)", "Comprobar el archivo (opcional)"),
    "sha_texto": T(
        "Every version has a <a href=\"{sha}\">SHA256SUMS.txt</a> file. Windows: <code>certutil -hashfile file SHA256</code>. "
        "macOS/Linux: <code>sha256sum file</code> (macOS: <code>shasum -a 256 file</code>). The result must match the line "
        "for your file. "
        "<br>From version 0.100.177 on, the list is also <b>signed</b>: Linux/macOS, with "
        "<a href=\"{chave}\">the Ipê key</a> (fingerprint <code>{impressao}</code>): "
        "<code>gpg --import ipe-releases.asc &amp;&amp; gpg --verify SHA256SUMS.txt.asc SHA256SUMS.txt</code>. "
        "Ipê itself checks this signature before installing an update.",
        "Cada versão tem um arquivo <a href=\"{sha}\">SHA256SUMS.txt</a>. Windows: <code>certutil -hashfile arquivo SHA256</code>. "
        "macOS/Linux: <code>sha256sum arquivo</code> (macOS: <code>shasum -a 256 arquivo</code>). O resultado deve ser "
        "igual à linha do seu arquivo. "
        "<br>Da versão 0.100.177 em diante, a lista também é <b>assinada</b>: no Linux/macOS, com "
        "<a href=\"{chave}\">a chave do Ipê</a> (impressão digital <code>{impressao}</code>): "
        "<code>gpg --import ipe-releases.asc &amp;&amp; gpg --verify SHA256SUMS.txt.asc SHA256SUMS.txt</code>. "
        "O próprio Ipê confere essa assinatura antes de instalar uma atualização.",
        "Cada versión tiene un archivo <a href=\"{sha}\">SHA256SUMS.txt</a>. Windows: <code>certutil -hashfile archivo SHA256</code>. "
        "macOS/Linux: <code>sha256sum archivo</code> (macOS: <code>shasum -a 256 archivo</code>). El resultado debe "
        "coincidir con la línea de su archivo. "
        "<br>Desde la versión 0.100.177, la lista también está <b>firmada</b>: en Linux/macOS, con "
        "<a href=\"{chave}\">la clave de Ipê</a> (huella <code>{impressao}</code>): "
        "<code>gpg --import ipe-releases.asc &amp;&amp; gpg --verify SHA256SUMS.txt.asc SHA256SUMS.txt</code>. "
        "El propio Ipê comprueba esta firma antes de instalar una actualización."),
    "depois_titulo": T("After installing", "Depois de instalar", "Después de instalar"),
    "depois_texto": T("Next: choose how Ipê will be used and bring in your studies.",
                      "Próximo passo: escolher como o Ipê será usado e trazer seus exames.",
                      "Siguiente: elegir cómo se usará Ipê y traer sus estudios."),
    "depois_botao": T("Get started", "Começar", "Empezar"),
}
