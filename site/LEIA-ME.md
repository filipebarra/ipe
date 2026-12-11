# Site do Ipê

Publicado pelo GitHub Pages em <https://filipebarra.github.io/ipe/> (inglês), `/pt/` e `/es/`.

- **Textos:** `conteudo.py` — cada texto é `T(en, pt, es)`. O site é organizado por **tarefa do dia**
  (`TAREFAS`): cada tarefa tem um clipe principal, clipes extras, passos e "o que mais tem aqui".
- **Gerar:** `python site/gerar.py` (só a biblioteca padrão) → `_site/`. O workflow `.github/workflows/site.yml`
  faz isso e publica a cada mudança em `site/` na `main`.
- **Clipes** (curtos, sem som, em laço): `media/clipes/<en|pt|es>/<nome>.mp4` e o pôster `<nome>.jpg`, gravados do
  próprio Ipê com exames de exemplo **anonimizados** (EXEMPLO^…). Falta o de um idioma? O site usa o inglês.
- **Clipes da odontologia:** `python tools/videos/gravar_odonto.py en|pt|es [clipe…]` grava sozinho, do Ipê sem janela, com
  uma CBCT **sintética** (`tools/videos/fantoma_cbct.py`, um fantoma desenhado — não é paciente; a legenda diz isso).
  A janela é gravada em 1600×960 (o botão Dente cabe na barra) e reduzida a 1280×768.
- **Clipes das novidades da 0.100.178–179** (ortopedia, dataset para IA, modelos externos, compartilhar ao vivo):
  `python tools/videos/gravar_novidades.py en|pt|es [clipe…]` — exames de exemplo do Ipê (nome EXEMPLO^…), uma
  panorâmica sintética (`tools/videos/fantoma_membro.py`) e, no ao vivo, dois navegadores sem tela lado a lado
  (Playwright). As figuras do guia saem de `tools/guia/capturas_novidades.py`.
- **Vídeos das novidades da 0.100.183** (perfusão, DTI, fluxo, endoscopia, osso, emenda, ECG, anotação para IA,
  protocolos em arquivo, vídeo do quadro), com legenda na tela que explica cada passo:
  `python tools/videos/gravar_novidades_183.py en|pt|es [clipe…]` → `media/clipes/<língua>/n183_<clipe>.mp4`;
  depois `python tools/videos/gravar_novidades_183.py tutorial en|pt|es` junta os dez num tutorial
  (`media/tutoriais/n183-<língua>.mp4`). Os exames são fantomas desenhados (`tools/videos/fantomas_183.py`).
- **Tutoriais** (longos, com legenda): `media/tutoriais/<id>-<lingua>.mp4` e `.jpg`, listados em `TUTORIAIS`.
  Publicou no YouTube? Ponha o código do vídeo em `"youtube": {"pt": "…", "en": "…"}` e o site passa a mostrar o
  YouTube (sem cookies, `youtube-nocookie.com`), com o link "Ver no YouTube".
- **Nunca** pôr no site imagem ou vídeo com dado de paciente real.

Primeira vez: no GitHub, **Settings ▸ Pages ▸ Build and deployment ▸ Source: GitHub Actions**.
