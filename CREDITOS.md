# Créditos e licenças

O Ipê só existe porque muita gente compartilhou seu trabalho em código aberto. Esta é a lista do
que ele usa, para quê, com qual licença e onde encontrar. O Ipê é distribuído sob
[GPL-3.0-or-later](LICENSE).

*Arquivo gerado por `tools/gerar_creditos.py` a partir de `src/ipe/creditos.py` — não edite à mão.*

## Vai com o programa

| Ferramenta | Para que serve | Licença |
|---|---|---|
| [Python](https://www.python.org) | a linguagem do programa | PSF License |
| [Qt / PySide6](https://www.qt.io/qt-for-python) | a interface: janelas, quadros, menus, rede local | LGPL-3.0 (ou GPL-2.0/3.0) |
| [pydicom](https://github.com/pydicom/pydicom) | leitura e gravação dos arquivos DICOM | MIT |
| [pynetdicom](https://github.com/pydicom/pynetdicom) | rede DICOM: C-ECHO, C-FIND, C-MOVE, C-GET, C-STORE, impressora DICOM | MIT |
| [pylibjpeg](https://github.com/pydicom/pylibjpeg) | decodificação de imagens comprimidas no DICOM | MIT |
| [pylibjpeg-libjpeg](https://github.com/pydicom/pylibjpeg-libjpeg) | JPEG e JPEG-LS (biblioteca libjpeg de Thomas Richter) | GPL-3.0 |
| [pylibjpeg-openjpeg](https://github.com/pydicom/pylibjpeg-openjpeg) | JPEG 2000 (OpenJPEG) | MIT (OpenJPEG: BSD-2-Clause) |
| [pyjpegls](https://github.com/pydicom/pyjpegls) | gravação em JPEG-LS (CharLS) na compressão sem perda | MIT (CharLS: BSD-3-Clause) |
| [imagecodecs (OpenJPH, CharLS)](https://github.com/cgohlke/imagecodecs) | HTJ2K sem perda na cópia de envio do visualizador web e do modo cliente (menos bytes na rede, carga progressiva no navegador) e a leitura das imagens em HTJ2K e JPEG-LS no visualizador, em paralelo | BSD-3-Clause (OpenJPH: BSD-2-Clause; CharLS: BSD-3-Clause) |
| [OpenCV](https://opencv.org) | regiões conectadas das máscaras (o contorno da mama, as segmentações num corte); vem com o leitor de texto das folhas de impressão | Apache-2.0 |
| [certifi](https://github.com/certifi/python-certifi) | certificados das autoridades (lista da Mozilla) para o HTTPS onde o sistema não os entrega | MPL-2.0 |
| [NumPy](https://numpy.org) | todas as contas com as imagens (janela, MPR, 3D, mapas, medidas) | BSD-3-Clause |
| [psycopg 3](https://www.psycopg.org/psycopg3/) | a conexão com o PostgreSQL, o banco de dados do Ipê (o pacote binário traz a libpq do PostgreSQL, licença PostgreSQL) | LGPL-3.0 |
| [fasteners](https://github.com/harlowja/fasteners) | a trava entre programas na migração do banco antigo e na preparação do PostgreSQL do Ipê | Apache-2.0 |
| [pixeltable-pgserver](https://github.com/pixeltable/pixeltable-pgserver) | o PostgreSQL que vem dentro do Ipê (liga, desliga e guarda os dados na pasta do Ipê, sem instalar nada à parte) | Apache-2.0 |
| [PostgreSQL](https://www.postgresql.org) | o servidor de banco de dados (o embutido, versão 16, e o próprio, quando escolhido) | PostgreSQL |
| [SQLAlchemy](https://www.sqlalchemy.org) | o banco de dados dos exames (PostgreSQL) | MIT |
| [SQLite](https://www.sqlite.org) | leitura dos bancos das versões antigas, para migrar para o PostgreSQL | domínio público |
| [platformdirs](https://github.com/tox-dev/platformdirs) | as pastas de dados e de configuração de cada sistema | MIT |
| [RapidOCR](https://github.com/RapidAI/RapidOCR) | OCR das folhas de impressão recebidas (identificar o paciente) | Apache-2.0 |
| [ONNX Runtime](https://onnxruntime.ai) | roda as redes neurais na CPU (OCR, densidade mamária) | MIT |
| [cryptography](https://cryptography.io) | a AC interna e os certificados HTTPS da rede (0.99.74) | Apache-2.0 ou BSD-3-Clause |
| [Cornerstone3D](https://github.com/cornerstonejs/cornerstone3D) | o visualizador web do servidor central: quadros, janela, rolagem, cine (e, nas próximas fases, MPR, MIP, fusão e medidas) | MIT |
| [vtk.js (Kitware)](https://github.com/Kitware/vtk-js) | o desenho em WebGL por baixo do Cornerstone3D | BSD-3-Clause |
| [dicomParser](https://github.com/cornerstonejs/dicomParser) | leitura de DICOM no navegador | MIT |
| [CharLS (WebAssembly)](https://github.com/team-charls/charls) | JPEG-LS no navegador | BSD-3-Clause |
| [OpenJPEG e OpenJPH (WebAssembly)](https://github.com/uclouvain/openjpeg) | JPEG 2000 e HTJ2K no navegador | BSD-2-Clause |
| [libjpeg-turbo e libjxl (WebAssembly)](https://github.com/libjpeg-turbo/libjpeg-turbo) | JPEG e JPEG XL no navegador | IJG/BSD-3-Clause/zlib e BSD-3-Clause |

## Opcional, instalado à parte

| Ferramenta | Para que serve | Licença |
|---|---|---|
| [Pillow](https://python-pillow.org) | imagens comuns (PNG/JPG) no OCR de reserva | MIT-CMU |
| [Tesseract / pytesseract](https://github.com/tesseract-ocr/tesseract) | OCR de reserva, quando instalado no computador | Apache-2.0 |
| [Ollama](https://ollama.com) | modelo de linguagem local para a IA no texto do laudo (0.99.54), se instalado à parte | MIT |
| [API compatível com OpenAI (LM Studio, vLLM, llama.cpp)](https://platform.openai.com/docs/api-reference) | servidor de modelo de linguagem para a IA no texto do laudo, se o serviço tiver um | conforme o servidor |
| [API da Anthropic (Claude)](https://docs.claude.com) | modelo de linguagem para a IA no texto do laudo, com chave própria do serviço | serviço da Anthropic |
| [7-Zip](https://www.7-zip.org) | abrir RAR, 7z, ISO e ZIP em Deflate64 na importação (0.99.66), se instalado no computador | LGPL-2.1 (código do unRAR com restrição própria) |
| [libarchive (bsdtar, o tar.exe do Windows 10/11)](https://www.libarchive.org) | abrir RAR, 7z e ISO na importação (0.99.66) quando não há 7-Zip | BSD-2-Clause |
| [UnRAR (WinRAR)](https://www.rarlab.com) | abrir RAR na importação (0.99.66), se o WinRAR estiver instalado | licença freeware do UnRAR |
| [elastix / itk-elastix](https://github.com/InsightSoftwareConsortium/ITKElastix) | alinhamento das fases da dinâmica da mama (registro conjunto e deformável, 0.100.119), no ambiente próprio venv_dce | Apache-2.0 |
| [faster-whisper (SYSTRAN)](https://github.com/SYSTRAN/faster-whisper) | ditado do laudo: transcreve a fala na CPU (int8), sem internet | MIT |
| [CTranslate2 (OpenNMT)](https://github.com/OpenNMT/CTranslate2) | o motor que roda o Whisper do ditado na CPU | MIT |
| [python-sounddevice e PortAudio](https://github.com/spatialaudio/python-sounddevice) | a gravação do microfone no ditado do laudo | MIT |
| [Hugging Face Hub (huggingface_hub)](https://github.com/huggingface/huggingface_hub) | baixa o modelo do Whisper do ditado | Apache-2.0 |

## Ambiente da segmentação, baixado à parte

| Ferramenta | Para que serve | Licença |
|---|---|---|
| [TotalSegmentator](https://github.com/wasserth/TotalSegmentator) | segmentação de órgãos abdominais, vértebras e discos (TC e RM) e das estruturas da cefalometria — palato, faringe, hioide, mandíbula e língua (TC; tarefas abertas head_glands_cavities, headneck_bones_vessels, craniofacial_structures, head_muscles e headneck_muscles), dos marcos dos níveis linfonodais cervicais e dos nódulos pulmonares (tarefa aberta lung_nodules, modelo da BLUEMIND AI treinado em parte com o LIDC-IDRI) e da composição corporal (vértebras, órgãos e a cavidade abdominal da tarefa aberta trunk_cavities) e do fígado, do baço e dos segmentos de Couinaud na RM (total_mr e liver_segments_mr) | Apache-2.0 (algumas tarefas pedem licença, gratuita para uso não comercial) |
| [nnU-Net](https://github.com/MIC-DKFZ/nnUNet) | a rede por trás do TotalSegmentator e do autoPET | Apache-2.0 |
| [PyTorch](https://pytorch.org) | a biblioteca de redes neurais da segmentação | BSD-3-Clause |
| [MONAI](https://monai.io) | o SegResNet do glioma (BraTS) — parte captante, necrose e edema (modelo extra) | Apache-2.0 |
| [DIPY](https://dipy.org) | a versão em PyTorch do SynthSeg, no ambiente da segmentação | BSD-3-Clause |
| [psutil](https://github.com/giampaolo/psutil) | encerrar os processos filhos que sobram de uma segmentação interrompida, quando instalado | BSD-3-Clause |
| [h5py](https://www.h5py.org) | leitura dos pesos originais do SynthSR (arquivo HDF5 do Keras), no ambiente da segmentação | BSD-3-Clause |
| [SciPy](https://scipy.org) | reamostragem a 1 mm antes do SynthSR, no ambiente da segmentação; regiões conectadas em volume, quando instalado | BSD-3-Clause |
| [NiBabel](https://nipy.org/nibabel) | troca de volumes (NIfTI) com o ambiente da segmentação | MIT |

## Modelo de IA, baixado à parte

| Ferramenta | Para que serve | Licença |
|---|---|---|
| [PaddleOCR (modelos)](https://github.com/PaddlePaddle/PaddleOCR) | os modelos de leitura de texto que o RapidOCR usa | Apache-2.0 |
| [MedSAM2](https://github.com/bowang-lab/MedSAM2) | segmentar qualquer lesão por uma caixa, propagada aos cortes vizinhos (modelo extra) | Apache-2.0 (código); CC BY-SA 4.0 (pesos) |
| [autoPET II (nnU-Net)](https://zenodo.org/records/8362371) | lesões ávidas no PET-FDG, para o MTV e a TLG (modelo extra) | conferir no registro do Zenodo 8362371 (nnU-Net: Apache-2.0) |
| [TotalSpineSeg](https://github.com/neuropoly/totalspineseg) | medula, canal, discos e vértebras na RM da coluna — área e índices de compressão por nível (modelo extra, num ambiente próprio) | LGPL-3.0 |
| [FLAMeS](https://zenodo.org/records/17955359) | lesões de substância branca no FLAIR — número, volume e regiões (modelo extra, nnU-Net) | CC BY 4.0 |
| [MONAI prostate_mri_anatomy](https://github.com/Project-MONAI/model-zoo/tree/dev/models/prostate_mri_anatomy) | zonas da próstata (transição e periférica) na RM — MODELO DE PESQUISA, instalado à parte com a licença aceita (treinado no Prostate158) | Apache-2.0 (código); dados de pesquisa |
| [PI-CAI baseline nnU-Net](https://github.com/DIAGNijmegen/picai_nnunet_semi_supervised_gc_algorithm) | lesões da próstata na RM biparamétrica — MODELO DE PESQUISA, instalado à parte com a licença aceita; não usar para diagnóstico | CC BY-NC-SA 4.0 (pesos); Apache-2.0 (código) |
| [SimpleITK](https://github.com/SimpleITK/SimpleITK) | leitura e reamostragem das imagens no ambiente do PI-CAI (modelo de pesquisa) | Apache-2.0 |
| [SynthSeg](https://github.com/BBillot/SynthSeg) | segmentação do encéfalo em RM de qualquer contraste e resolução e em TC — índices do crânio (Evans, 3º ventrículo, ângulo calosal) e volumes dos hipocampos | Apache-2.0 |
| [SynthSR](https://github.com/BBillot/SynthSR) | T1 sintético de 1 mm a partir de uma série 2D do crânio, para o MPR e os índices quando não há T1 3D (rede reescrita em PyTorch no Ipê, com os pesos originais da versão 1.0) | Apache-2.0 |
| [Classificador de densidade da NYU](https://github.com/nyukat/breast_density_classifier) | categoria de densidade mamária (BI-RADS a–d) | BSD-2-Clause |
| [SCU-Net (Emory HITI)](https://github.com/Emory-HITI/BAC_segmentation) | calcificações vasculares da mama na mamografia | MIT |
| [Whisper (OpenAI): small e large-v3-turbo](https://github.com/openai/whisper) | os modelos de reconhecimento de fala do ditado, convertidos para o CTranslate2 (Systran/faster-whisper-small; mobiuslabsgmbh/faster-whisper-large-v3-turbo) | MIT |
| [NMAR — MAR normalizado (método)](https://doi.org/10.1118/1.3484090) | redução de artefato metálico reprojetando a CBCT reconstruída | método publicado |

## Só para gerar o instalador

| Ferramenta | Para que serve | Licença |
|---|---|---|
| [PyInstaller](https://pyinstaller.org) | empacota o programa para Windows | GPL-2.0 com exceção do bootloader |
| [Inno Setup](https://jrsoftware.org/isinfo.php) | o instalador do Windows | Inno Setup License (gratuita) |

## Desenvolvimento

| Ferramenta | Para que serve | Licença |
|---|---|---|
| [ReportLab](https://www.reportlab.com/opensource/) | o guia do usuário em PDF | BSD |
| [Vite, TypeScript e Terser](https://vite.dev) | constroem o visualizador web (src/ipe/web_dist) | MIT, Apache-2.0 e BSD-2-Clause |
| [pytest](https://pytest.org) | os testes automáticos | MIT |
| [Claude (Anthropic)](https://www.anthropic.com/claude) | escreve o código a partir dos pedidos do autor, testa e documenta | serviço da Anthropic |

## Como citar

Os autores destas ferramentas pedem que trabalhos que as usam citem:

- **TotalSegmentator:** Wasserthal J, et al. TotalSegmentator: robust segmentation of 104 anatomic structures in CT images. Radiology: Artificial Intelligence. 2023;5(5):e230024.
- **nnU-Net:** Isensee F, et al. nnU-Net: a self-configuring method for deep learning-based biomedical image segmentation. Nature Methods. 2021;18:203–211.
- **MedSAM2:** Ma J, et al. MedSAM2: Segment Anything in 3D Medical Images and Videos. arXiv 2504.03600; 2025.
- **autoPET II (nnU-Net):** Isensee F, et al. Look Ma, no code: fine tuning nnU-Net for the AutoPET II challenge by only adjusting its JSON plans. arXiv 2309.13747; 2023.
- **MONAI:** Myronenko A. 3D MRI brain tumor segmentation using autoencoder regularization. BrainLes (MICCAI) 2018.
- **TotalSpineSeg:** Warszawer Y, Molinier N, Valošek J, et al. TotalSpineSeg: Robust Spine Segmentation with Landmark-Based Labeling in MRI. arXiv 2411.09344 (2024).
- **FLAMeS:** Dereskewicz E, La Rosa F, et al. FLAMeS: A Robust Deep Learning Model for Automated Multiple Sclerosis Lesion Segmentation. Journal of Neuroimaging. 2025;35(5):e70085.
- **MONAI prostate_mri_anatomy:** Adams LC, Makowski MR, Engel G, et al. Prostate158 — An expert-annotated 3T MRI dataset and algorithm for prostate cancer detection. Computers in Biology and Medicine. 2022;148:105817.
- **PI-CAI baseline nnU-Net:** Saha A, Bosma JS, Twilt JJ, et al. Artificial intelligence and radiologists in prostate cancer detection on MRI (PI-CAI): an international, paired, non-inferiority, confirmatory study. Lancet Oncol. 2024;25(7):879-887.
- **SynthSeg:** Billot B, et al. SynthSeg: Segmentation of brain MRI scans of any contrast and resolution without retraining. Medical Image Analysis. 2023;86:102789.
- **SynthSR:** Iglesias JE, et al. Joint super-resolution and synthesis of 1 mm isotropic MP-RAGE volumes from clinical MRI exams with scans of different orientation, resolution and contrast. NeuroImage. 2021;237:118206. Iglesias JE, et al. SynthSR: A public AI tool to turn heterogeneous clinical brain scans into high-resolution T1-weighted images for 3D morphometry. Science Advances. 2023;9(5):eadd3607.
- **DIPY:** Garyfallidis E, et al. Dipy, a library for the analysis of diffusion MRI data. Frontiers in Neuroinformatics. 2014;8:8.
- **SciPy:** Virtanen P, et al. SciPy 1.0: fundamental algorithms for scientific computing in Python. Nature Methods. 2020;17:261-272.
- **Classificador de densidade da NYU:** Wu N, et al. Breast density classification with deep convolutional neural networks. ICASSP 2018.
- **SCU-Net (Emory HITI):** Guo X, et al. SCU-Net: A deep learning method for segmentation and quantification of breast arterial calcifications on mammograms. Med Phys 2021;48:5851-61.
- **elastix / itk-elastix:** Klein S, et al. elastix: a toolbox for intensity-based medical image registration. IEEE Trans Med Imaging 2010;29(1):196-205.
- **Whisper (OpenAI): small e large-v3-turbo:** Radford A, et al. Robust speech recognition via large-scale weak supervision. ICML 2023.
- **NMAR — MAR normalizado (método):** Meyer E, Raupach R, Lell M, Schmidt B, Kachelriess M. Normalized metal artifact reduction (NMAR) in computed tomography. Med Phys 2010;37(10):5482-93.

## Inspiração

Programas que inspiraram o Ipê. Nenhum código deles está aqui; os nomes são marcas dos donos.

- [OsiriX](https://www.osirix-viewer.com)
- [Horos](https://horosproject.org)
- [Weasis](https://weasis.org)
- [GE AW Server (manuais)](https://www.gehealthcare.com)
