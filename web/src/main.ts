// Ipê Web (0.99.91, fase W0): login, lista de exames, tira de séries e quadros 2D.
// Rotas pelo endereço depois do # (#/lista, #/exame/<StudyInstanceUID>): o servidor só serve o index.

import { parametros as parametrosAbrir, telaAbrir } from "./abrir";
import { painelLinkExame } from "./linkexame";
import "./estilo.css";
import * as API from "./api";
import { setLang, tr } from "./i18n";
import * as csTools from "@cornerstonejs/tools";
import {
  aoMudarMedidas, apagarMedida, apagarMedidasDaImagem, copiarValor, editarTexto, listarMedidas, medidaNoPonto,
  medidaPorUid, type ResumoMedida,
} from "./medidas";
import { Overlay } from "./overlay";
import * as CASO from "./caso";
import { carregarMedidas, recarregarMedidas, copiarRoi, propagarRoi, propagacaoAtiva, pararPropagacao, type AlvoRoi } from "./medidas";
import { CORES, Extras, NOMES_COR, corAtual, mudarCor } from "./extras";
import { abrirOdonto } from "./odonto";
import { AoVivo, type Palco, conviteGuardado, esquecerConvite, guardarConvite, infoDaSala, salasDoExame } from "./aovivo";
import * as REU from "./reuniao";
import { abrirMenu, abrirPainel, fecharMenus, icone, type ItemMenu } from "./menu";
import { META, partesDoImageId } from "./meta";
import { COR_PADRAO, SUV_PADRAO, registrarCores } from "./pet";
import { Cronometro } from "./carga";
import { Disponiveis } from "./disponiveis";
import { ModoMamografia, pedirToken } from "./mamografia";
import { type Dinamica, ModoDinamica, dinamicaDoExame, escolhaDeSeries, guardarTabelas } from "./dinamica";
import { PainelLaudo } from "./laudo";
import { PainelDensidade } from "./densidade";
import { PainelCalcVascular } from "./calcvasc";
import { barraComTransbordo } from "./transborda";
import { ListaEnvios, painelEnvio } from "./envio";
import { AbaIA, TarefasIA } from "./ia";
import * as JAN from "./janelas";
import { PainelDocumentos, anexar as anexarArquivos } from "./anexos";
import { PainelFilme } from "./filme";
import { nosDoServidor, telaPacs as montarTelaPacs } from "./pacs";
import { telaGestao } from "./gestao";
import { telaImpressoes } from "./impressoes";
import { telaCadastros, trocarSenha } from "./cadastros";
import { abrirEsquemasDoExame } from "./esquemas";
import { abrirPirads } from "./pirads";
import {
  Grade, TIPO_ARRASTO, TIPO_ARRASTO_ESTUDO, aplicarBotoes, botoes, carregarSerie, iniciar, type Botoes, type Ferramenta, type Projecao,
  ARRANJO_PET_PADRAO, type ConteudoPet, type VistaPet,
  type Sinc,
} from "./visor";

const app = document.getElementById("app")!;
let config: API.Config | null = null;
let grade: Grade | null = null;
let disp: Disponiveis | null = null;

let cronometro: Cronometro | null = null;
let mg: ModoMamografia | null = null;
let din: ModoDinamica | null = null;
let painelLaudo: PainelLaudo | null = null;
let tarefasIA: TarefasIA | null = null;   // 0.100.10

function pararDisponiveis(): void {
  disp?.parar();
  disp = null;
  cronometro?.parar();
  cronometro = null;
}
const NAO_MOSTRA = new Set(["SR", "KO", "PR", "DOC", "RTSTRUCT", "RTPLAN", "SEG", "REG", "OT_PDF"]);

function el<K extends keyof HTMLElementTagNameMap>(tag: K, props: Record<string, unknown> = {},
  ...filhos: (Node | string)[]): HTMLElementTagNameMap[K] {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") e.className = String(v);
    else if (k.startsWith("on") && typeof v === "function") (e as unknown as Record<string, unknown>)[k] = v;
    else if (v !== undefined && v !== null && v !== false) e.setAttribute(k, String(v));
  }
  e.append(...filhos);
  return e;
}

function tarja(): HTMLElement {
  return el("div", { class: "tarja" }, tr("Não destinado a uso diagnóstico"));
}

// ------------------------------------------------------------------ login
function telaLogin(msg = ""): void {
  pararDisponiveis();
  soltarArquivos = null;
  mg?.encerrar();
  mg = null;
  din?.encerrar();
  din = null;
  void painelLaudo?.fechar();
  painelLaudo = null;
  tarefasIA?.parar();
  tarefasIA = null;
  grade?.encerrar();
  grade = null;
  const u = el("input", { id: "usuario", autocomplete: "username", required: true, autocapitalize: "none",
    autocorrect: "off", spellcheck: "false" }) as HTMLInputElement;     // o teclado do celular punha maiúscula e corrigia
  const s = el("input", { id: "senha", type: "password", autocomplete: "current-password", required: true }) as HTMLInputElement;
  const erro = el("div", { class: "erro", role: "alert" }, msg);
  // 0.100.104: manter conectado por 1 dia neste computador (vale nas outras abas e nos links de abertura)
  const lembrar = el("input", { id: "lembrar", type: "checkbox" }) as HTMLInputElement;
  const lbLembrar = el("label", { class: "lembrar", for: "lembrar",
    title: tr("O login vale por 1 dia neste navegador, também nas outras abas e nos links que abrem exames. Não marque em computador compartilhado.") },
    lembrar, ` ${tr("Manter conectado neste computador (1 dia)")}`);
  const form = el("form", { class: "login" },
    el("h1", {}, tr("Ipê Web")),
    el("label", { for: "usuario" }, tr("Usuário")), u,
    el("label", { for: "senha" }, tr("Senha")), s, lbLembrar,
    el("button", { type: "submit" }, tr("Entrar")), erro, tarja());
  form.onsubmit = async (ev) => {
    ev.preventDefault();
    erro.textContent = "";
    try {
      await API.entrar(u.value.trim(), s.value, lembrar.checked);
      config = await API.configuracao();
      setLang(config.lang);
    } catch (e) {
      const m = String((e as Error).message);
      erro.textContent = m === "401" ? tr("Usuário ou senha incorretos.")
        : m === "429" ? tr("Muitas tentativas: espere alguns minutos.") : tr("Não foi possível falar com o servidor.");
      if (m !== "401" && m !== "429") API.relatarErro("login", e);
      return;
    }
    await prepararVisor();
    rota();
    void senhaProvisoria();
  };
  app.replaceChildren(form);
  u.focus();
}

API.quandoEncerrar(() => telaLogin(tr("Sessão encerrada: entre de novo.")));

/** 0.100.18: o motor de imagens (Cornerstone3D) não pode impedir a entrada: se ele não iniciar neste navegador, a
 *  lista abre do mesmo jeito e o motivo aparece ao abrir um exame (e vai para o registro do servidor). */
let erroDoVisor = "";
async function prepararVisor(): Promise<void> {
  try {
    await iniciar();
    if (config) registrarCores(config);
    erroDoVisor = "";
  } catch (e) {
    erroDoVisor = String((e as Error)?.message || e);
    API.relatarErro("iniciar", e);
  }
}

/** A página foi recarregada (ou é uma janela de visualização aberta pela lista) com a sessão ainda válida. */
let retomando = false;
let painelCaso: CASO.PainelCaso | null = null;   // 0.100.56: o painel do caso aberto (pacote de casos)

// 0.100.55: arrastar PDF/imagens do computador para o exame aberto anexa ao exame (como no Ipê de mesa)
let soltarArquivos: ((fs: File[]) => void) | null = null;
let capaSoltar: HTMLElement | null = null;
// 0.100.70: só o que vem de fora da página é arquivo para anexar. Arrastar a miniatura de uma série também chega com
// "Files" (o navegador põe a imagem da miniatura no arrasto), e o aviso de anexar tomava a tela no lugar de a série
// ir para o quadro. Fica de fora: o arrasto que começou nesta página e o que traz uma série (de outra janela do Ipê).
let arrastoDaPagina = false;
document.addEventListener("dragstart", () => { arrastoDaPagina = true; }, true);
document.addEventListener("dragend", () => { arrastoDaPagina = false; }, true);
const temArquivos = (e: DragEvent) => {
  const tipos = e.dataTransfer?.types;
  return !!tipos && tipos.includes("Files") && !arrastoDaPagina
    && !tipos.includes(TIPO_ARRASTO) && !tipos.includes(TIPO_ARRASTO_ESTUDO);
};
const tirarCapa = () => { capaSoltar?.remove(); capaSoltar = null; };
document.addEventListener("dragover", (e) => {
  if (!temArquivos(e)) return;
  e.preventDefault();                       // soltar um arquivo nunca troca a página pelo arquivo
  if (e.dataTransfer) e.dataTransfer.dropEffect = soltarArquivos ? "copy" : "none";
  if (soltarArquivos && !capaSoltar) {
    capaSoltar = el("div", { class: "capa-soltar" }, el("div", {}, tr("Solte para anexar ao exame (PDF ou imagens)")));
    document.body.append(capaSoltar);
  }
});
document.addEventListener("dragleave", (e) => { if (!e.relatedTarget) tirarCapa(); });
document.addEventListener("drop", (e) => {
  tirarCapa();
  const eArquivo = temArquivos(e);
  arrastoDaPagina = false;                  // soltar fora da página não manda "dragend" em todo navegador
  if (!eArquivo) return;
  e.preventDefault();
  const fs = [...(e.dataTransfer?.files || [])];
  if (soltarArquivos && fs.length) soltarArquivos(fs);
});
async function retomar(): Promise<void> {
  if (retomando) return;
  retomando = true;
  app.replaceChildren(el("div", { class: "estado" }, tr("Carregando…")));
  try {
    config = await API.configuracao();
    setLang(config.lang);
  } catch (e) {
    retomando = false;
    if (!(e instanceof API.SessaoEncerrada)) { API.usarToken(""); telaLogin(tr("Não foi possível falar com o servidor.")); }
    return;
  }
  await prepararVisor();
  retomando = false;
  rota();
  void senhaProvisoria();
}

/** 0.100.71: a senha provisória (dada pelo administrador) pede a troca antes de qualquer outra coisa. */
async function senhaProvisoria(): Promise<void> {
  if (!config?.usuario.must_change) return;
  if (await trocarSenha(true)) config.usuario.must_change = false;
}
window.addEventListener("error", (e) => API.relatarErro("janela", e.error ?? e.message));
window.addEventListener("unhandledrejection", (e) => {
  // a sessão terminou (link revogado, reunião encerrada): o que ainda estava a caminho cai aqui — não é erro
  if (e.reason instanceof API.SessaoEncerrada) { e.preventDefault(); return; }
  API.relatarErro("promessa", e.reason);
});

/** A segunda tela da mamografia recebeu o token: lê a configuração e abre o exame. */
async function entrouNaSegunda(): Promise<void> {
  try {
    config = await API.configuracao();
    setLang(config.lang);
  } catch {
    telaLogin();
    return;
  }
  await prepararVisor();
  rota();
}

function cabecalho(...extra: Node[]): HTMLElement {
  app.classList.remove("leitura");
  const quem = config?.usuario.full_name || config?.usuario.username || "";
  // 0.100.5: com um exame aberto, "Sair" fecha o exame e volta à lista; na lista, sai do Ipê Web
  const noExame = /^#\/(exame|mg|caso)\//.test(location.hash) && !API.linkExame();
  const b = el("button", { class: "sair", title: noExame ? tr("Fechar o exame e voltar à lista") : quem,
    onclick: async () => {
      if (API.linkExame()) {                         // 0.100.108: link de exame — sai e não volta a lista nenhuma
        JAN.sairDasJanelas();
        await API.sair();
        config = null;
        telaLinkEncerrado();
        return;
      }
      if (noExame || CASO.emModoCaso()) { voltarALista(); return; }
      JAN.sairDasJanelas();
      await API.sair();
      try { sessionStorage.removeItem(CHAVE_BUSCA); } catch { /* sem armazenamento */ }
      config = null;
      telaLogin();
    } }, noExame ? tr("Fechar") : tr("Sair"));     // 0.100.15: no exame, "Fechar" (Close / Cerrar)
  return el("header", {}, el("strong", {}, tr("Ipê Web")), ...extra, el("span", { class: "quem" }, quem), b);
}

// ------------------------------------------------------------------ 0.100.18: janelas de visualização (uma por monitor)
/** Fechar o exame: na janela comum, volta à lista; numa janela de visualização, fecha o exame em todas e elas ficam à
 *  espera do próximo (a lista está na outra janela). */
function voltarALista(): void {
  soltarArquivos = null;
  if (CASO.emModoCaso()) { location.hash = "#/casos"; return; }     // 0.100.56: pacote de casos
  const noCasoDaReuniao = location.hash.match(/^#\/exame\/([0-9.]+)$/);              // 0.100.179: reunião
  if (REU.ativa() && noCasoDaReuniao && REU.noCaso(noCasoDaReuniao[1]) >= 0) { void REU.abrir(-1); return; }
  const k = JAN.estaJanela();
  if (!k) { location.hash = "#/lista"; return; }
  JAN.fecharNasJanelas();
  location.hash = `#/espera/j${k}`;
}

function telaEspera(): void {
  pararDisponiveis();
  mg?.encerrar(); mg = null;
  din?.encerrar(); din = null;
  void painelLaudo?.fechar(); painelLaudo = null;
  tarefasIA?.parar(); tarefasIA = null;
  grade?.encerrar(); grade = null;
  document.title = `${tr("Ipê Web")} — ${tr("visualização")} ${JAN.estaJanela()}`;
  app.replaceChildren(el("div", { class: "espera" }, el("strong", {}, tr("Ipê Web")),
    el("div", {}, `${tr("Janela de visualização")} ${JAN.estaJanela()}`),
    el("div", { class: "dica" }, tr("Escolha um exame na lista (na outra janela): ele abre aqui."))), tarja());
}

JAN.canalJanelas()?.addEventListener("message", (e) => {
  const m = e.data as JAN.Recado;
  const k = JAN.estaJanela();
  if (!k) return;                               // a janela da lista não obedece a recados
  if (m.tipo === "abrir" && m.study) {
    const alvo = `#/exame/${m.study}/j${k}`;
    if (location.hash !== alvo) location.hash = alvo;
  } else if (m.tipo === "fechar") {
    if (!/^#\/espera\//.test(location.hash)) location.hash = `#/espera/j${k}`;
  } else if (m.tipo === "sair") {
    API.usarToken("");
    window.close();
  }
});
JAN.lembrarPosicao();

// ------------------------------------------------------------------ 0.100.18: celular e tablet
/** Tela de celular (estreita, ou baixa e de toque): os painéis viram gavetas, a barra rola, a lista vira cartões. */
const consultaCel = window.matchMedia("(max-width: 760px), (max-height: 520px) and (pointer: coarse)");
const consultaToque = window.matchMedia("(pointer: coarse)");
function celular(): boolean { return consultaCel.matches; }
function toque(): boolean { return consultaToque.matches; }
function marcarAparelho(): void {
  document.documentElement.classList.toggle("cel", celular());
  document.documentElement.classList.toggle("toque", toque());
}
marcarAparelho();
consultaCel.addEventListener?.("change", marcarAparelho);
consultaToque.addEventListener?.("change", marcarAparelho);

// ------------------------------------------------------------------ lista
/** 0.100.15: a busca da lista volta quando o exame é fechado (nesta aba do navegador) */
const CHAVE_BUSCA = "ipe.web.busca";
type Busca = { texto: string; de: string; ate: string; mod: string; ultimo?: string; periodo?: string; situacao?: string };
type Situacao = { laudo: string; achados: number; revisar: number };
type Previa = { study: string; paciente: string; id: string; idade: string; sexo: string; data: string; descricao: string; acesso: string;
  series: { uid: string; numero: number; modalidade: string; descricao: string; imagens: number; ia: boolean }[];
  ia: { ferramentas: string[]; contagem: Record<string, number> };
  laudo: { estado: string; quando: string; quem: string; trecho: string } | null;
  anteriores: { uid: string; data: string; descricao: string; modalidades: string }[] };
function diaIso(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}
function lerBusca(): Busca | null {
  try { const v = sessionStorage.getItem(CHAVE_BUSCA); return v ? (JSON.parse(v) as Busca) : null; } catch { return null; }
}
function gravarBusca(b: Busca): void {
  try { sessionStorage.setItem(CHAVE_BUSCA, JSON.stringify(b)); } catch { /* sem armazenamento */ }
}

const MODALIDADES = ["", "CT", "MR", "MG", "US", "PT", "NM", "CR", "DX", "XA", "RF"];

function dataBr(d: string): string {
  return d && d.length === 8 ? `${d.slice(6, 8)}/${d.slice(4, 6)}/${d.slice(0, 4)}` : d;
}

async function telaLista(): Promise<void> {
  pararDisponiveis();
  mg?.encerrar();
  mg = null;
  din?.encerrar();
  din = null;
  void painelLaudo?.fechar();
  painelLaudo = null;
  grade?.encerrar();
  grade = null;
  const busca = el("input", { placeholder: tr("Nome, ID ou acesso"), id: "busca" }) as HTMLInputElement;
  const de = el("input", { type: "date", title: tr("De") }) as HTMLInputElement;
  const ate = el("input", { type: "date", title: tr("Até") }) as HTMLInputElement;
  const mod = el("select", { title: tr("Modalidade") },
    ...MODALIDADES.map((m) => el("option", { value: m }, m || tr("Todas")))) as HTMLSelectElement;
  const corpo = el("tbody");
  const estado = el("div", { class: "estado" });
  // 0.100.19: monitores e janelas (onde os exames abrem, a ordem, o que cada janela apresenta)
  const bMon = el("button", { type: "button", class: "janelas" }) as HTMLButtonElement;
  const rotuloMon = () => {
    const n = JAN.quantasJanelas();
    bMon.textContent = n ? `${tr("Monitores")}: ${n} ${tr(n === 1 ? "janela" : "janelas")}` : `${tr("Monitores")}…`;
  };
  rotuloMon();
  bMon.onclick = () => abrirPainel(JAN.painelMonitores(rotuloMon), bMon, tr("Monitores e janelas"));
  // 0.100.37: buscar no PACS pelo servidor (só aparece se o servidor compartilha algum nó com esta pessoa)
  const bPacs = el("button", { type: "button", class: "pacs-busca", hidden: true,
    title: tr("Buscar exames no PACS e baixar para o servidor") }, tr("Buscar no PACS…")) as HTMLButtonElement;
  bPacs.onclick = () => { location.hash = "#/pacs"; };
  void nosDoServidor().then((r) => { bPacs.hidden = !r.nos.length; });
  // 0.100.63: a Gestão DICOM (modalidades × PACS) — só para administradores
  const bGestao = el("button", { type: "button", class: "gestao-abrir", hidden: true,
    title: tr("Conferir se os exames das modalidades estão no PACS e mandar o que falta") }, tr("Gestão DICOM…")) as HTMLButtonElement;
  bGestao.hidden = config?.usuario.role !== "admin";
  bGestao.onclick = () => { location.hash = "#/gestao"; };
  // 0.100.68: Impressões e Painel de filmes — para administradores e técnicos
  const bImp = el("button", { type: "button", class: "impressoes-abrir", hidden: true,
    title: tr("Os filmes recebidos e montados: ver, identificar o paciente, enviar para as impressoras e o painel") }, tr("Impressões…")) as HTMLButtonElement;
  bImp.hidden = !["admin", "tecnico"].includes(config?.usuario.role ?? "");
  bImp.onclick = () => { location.hash = "#/impressoes"; };
  // 0.100.71: Cadastros (usuários, nós, impressoras, automações de IA) — só para administradores
  const bCad = el("button", { type: "button", class: "cadastros-abrir", hidden: true,
    title: tr("Usuários e perfis, nós DICOM, impressoras DICOM, automações de IA e o registro de acesso") }, tr("Cadastros…")) as HTMLButtonElement;
  bCad.hidden = config?.usuario.role !== "admin";
  bCad.onclick = () => { location.hash = "#/cadastros"; };
  // 0.100.179: listas de casos e modo reunião
  const bListas = el("button", { type: "button", class: "listas-abrir", hidden: true,
    title: tr("Listas de casos, modo reunião e reunião ao vivo (anonimizada ou não)") }, tr("Listas de casos…")) as HTMLButtonElement;
  bListas.hidden = !config?.usuario.perms?.includes("case_lists");
  bListas.onclick = () => { location.hash = "#/listas"; };
  const form = el("form", { class: "filtros" }, busca, el("button", { type: "submit" }, tr("Buscar")), bListas, bPacs, bGestao, bImp, bCad, bMon);
  const antes = lerBusca();
  if (antes) {
    busca.value = antes.texto || "";
    de.value = antes.de || "";
    ate.value = antes.ate || "";
    mod.value = antes.mod || "";
  }
  // 0.100.20: filtros rápidos — período, modalidade e situação, um clique cada
  let periodo = antes?.periodo ?? (antes?.de || antes?.ate ? "outro" : "tudo");
  let situacao = antes?.situacao ?? "";
  let situacoes: Record<string, Situacao> = {};
  const pilulas = (rotulo: string, opcoes: [string, string][], atual: () => string, escolher: (v: string) => void, ...extra: Node[]) => {
    const grupo = el("div", { class: "pilulas", role: "group", "aria-label": tr(rotulo) }, el("span", { class: "rot" }, tr(rotulo)));
    const bs = opcoes.map(([v, nome]) => {
      const b = el("button", { type: "button", class: "pil", "data-valor": v }, tr(nome)) as HTMLButtonElement;
      b.onclick = () => { escolher(v); marcar(); };
      return b;
    });
    const marcar = () => bs.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.valor === atual())));
    marcar();
    grupo.append(...bs, ...extra);
    return { grupo, marcar };
  };
  const datas = el("span", { class: "outro-periodo" }, de, ate);
  const aplicarPeriodo = () => {
    const hoje = new Date();
    const menos = (n: number) => { const d = new Date(hoje); d.setDate(d.getDate() - n); return diaIso(d); };
    if (periodo === "hoje") { de.value = ate.value = diaIso(hoje); }
    else if (periodo === "ontem") { de.value = ate.value = menos(1); }
    else if (periodo === "7") { de.value = menos(6); ate.value = diaIso(hoje); }
    else if (periodo === "30") { de.value = menos(29); ate.value = diaIso(hoje); }
    else if (periodo === "tudo") { de.value = ate.value = ""; }
    datas.hidden = periodo !== "outro";
  };
  aplicarPeriodo();
  de.onchange = ate.onchange = () => void procurar();
  const pPeriodo = pilulas("Período", [["hoje", "Hoje"], ["ontem", "Ontem"], ["7", "7 dias"], ["30", "30 dias"], ["tudo", "Tudo"], ["outro", "Outro período…"]],
    () => periodo, (v) => { periodo = v; aplicarPeriodo(); if (v !== "outro" || de.value || ate.value) void procurar(); }, datas);
  const pMod = pilulas("Modalidade", [["", "Todas"], ...["CT", "MR", "MG", "US", "PT", "CR", "DX", "NM", "XA"].map((m) => [m, m] as [string, string])],
    () => mod.value, (v) => { mod.value = v; void procurar(); });
  const pSit = pilulas("Situação", [["", "Todos"], ["sem", "Sem laudo"], ["draft", "Rascunho"], ["final", "Assinado"], ["ia", "Com IA para revisar"]],
    () => situacao, (v) => { situacao = v; guardar(); desenhar(); });
  const rapidos = el("div", { class: "filtros-rapidos" }, pPeriodo.grupo, pMod.grupo, pSit.grupo);
  const contagem = el("div", { class: "contagem-lista" });
  const guardar = (ultimo = lerBusca()?.ultimo) =>
    gravarBusca({ texto: busca.value, de: de.value, ate: ate.value, mod: mod.value, ultimo, periodo, situacao });
  // 0.100.20: a prévia do exame selecionado, à direita (um clique seleciona; dois abrem)
  const previa = el("aside", { class: "previa", "aria-label": tr("Exame selecionado") });
  previa.hidden = true;
  let selecionado = "";
  const mostrarPrevia = async (uid: string) => {
    selecionado = uid;
    corpo.querySelectorAll("tr.sel").forEach((x) => x.classList.remove("sel"));
    corpo.querySelector(`tr[data-uid="${uid}"]`)?.classList.add("sel");
    if (celular()) return;
    previa.hidden = false;
    previa.replaceChildren(el("div", { class: "dica" }, tr("Carregando…")));
    let p: Previa;
    try {
      const r = await API.pedir(`${location.origin}/api/web/lista/previa?study=${encodeURIComponent(uid)}`);
      if (!r.ok) throw new Error(String(r.status));
      p = (await r.json()) as Previa;
    } catch {
      if (selecionado === uid) previa.replaceChildren(el("div", { class: "dica" }, tr("Não foi possível ler o exame.")));
      return;
    }
    if (selecionado !== uid) return;
    const minis = el("div", { class: "previa-series" });
    for (const se of p.series.slice(0, 12)) {
      const img = el("img", { alt: "" }) as HTMLImageElement;
      void API.miniatura(uid, se.uid).then((u) => { if (u) img.src = u; }).catch(() => undefined);
      minis.append(el("figure", { title: `${se.numero} · ${se.modalidade} · ${se.descricao} · ${se.imagens} ${tr("im")}` }, img,
        ...(se.ia ? [el("em", { class: "selo-ia" }, "IA")] : []),
        el("figcaption", {}, `${se.numero || "–"} · ${se.descricao || se.modalidade}`)));
    }
    const c = p.ia.contagem;
    const totalAch = Object.values(c).reduce((a, b) => a + b, 0);
    const linhaIA = p.ia.ferramentas.length || totalAch
      ? el("div", {}, p.ia.ferramentas.map((f) => tr(f)).join(" · "),
        ...(totalAch ? [el("div", { class: c.sugerido ? "a-revisar" : "" },
          `${totalAch} ${tr("achado(s)")}: ${c.sugerido || 0} ${tr("sugerido(s)")}, ${(c.confirmado || 0) + (c.corrigido || 0)} ${tr("revisado(s)")}`)] : []))
      : el("div", { class: "dica" }, tr("Nenhuma IA neste exame."));
    const estados: Record<string, string> = { draft: "Rascunho", final: "Assinado", amended: "Retificado" };
    const linhaLaudo = p.laudo
      ? el("div", {}, el("b", {}, tr(estados[p.laudo.estado] || p.laudo.estado)), ` · ${p.laudo.quando}${p.laudo.quem ? ` · ${p.laudo.quem}` : ""}`,
        el("div", { class: "trecho" }, p.laudo.trecho))
      : el("div", { class: "dica" }, tr("Sem laudo."));
    const ants = el("div", { class: "previa-anteriores" });
    for (const a of p.anteriores) {
      const b = el("button", { type: "button", class: "link", title: tr("Abrir este exame") }, `${dataBr(a.data)} · ${a.descricao || a.modalidades}`);
      b.onclick = () => abrir(a.uid);
      ants.append(b);
    }
    if (!p.anteriores.length) ants.append(el("div", { class: "dica" }, tr("Nenhum.")));
    const bAbrir = el("button", { type: "button", class: "primario" }, tr("Abrir o exame")) as HTMLButtonElement;
    bAbrir.onclick = () => abrir(uid);
    previa.replaceChildren(
      el("div", { class: "previa-cabeca" }, el("strong", {}, p.paciente),
        el("div", { class: "suave" }, [p.id, p.idade, p.descricao, dataBr(p.data)].filter(Boolean).join(" · "))),
      el("div", { class: "titulo-painel" }, `${tr("Séries")} (${p.series.length})`), minis,
      el("div", { class: "titulo-painel" }, tr("IA neste exame")), linhaIA,
      el("div", { class: "titulo-painel" }, tr("Laudo")), linhaLaudo,
      el("div", { class: "titulo-painel" }, tr("Exames anteriores")), ants,
      el("div", { class: "previa-acoes" }, bAbrir));
  };
  const abrir = (uid: string) => {
    guardar(uid);
    const n = celular() ? 0 : JAN.quantasJanelas();
    if (!n) { location.hash = `#/exame/${uid}`; return; }
    // 0.100.18: a lista continua aqui; o exame abre nas janelas de visualização (uma por monitor)
    estado.textContent = "";
    JAN.abrirNasJanelas(uid, n, () => {
      estado.textContent = tr("O navegador bloqueou a janela de visualização: permita os pop-ups deste endereço (ícone na barra de endereço) e abra o exame de novo.");
    });
    corpo.querySelectorAll("tr.ultimo").forEach((x) => x.classList.remove("ultimo"));
    corpo.querySelector(`tr[data-uid="${uid}"]`)?.classList.add("ultimo");
  };
  // 0.100.2: cada coluna ordena a lista (clicar no título: crescente; de novo: decrescente), e a escolha fica lembrada
  const COLUNAS: { nome: string; valor: (r: API.DicomJson) => string | number; num?: boolean }[] = [
    { nome: "Data", valor: (r) => `${API.texto(r, "00080020")}${API.texto(r, "00080030")}` },
    { nome: "Paciente", valor: (r) => API.texto(r, "00100010").toLocaleLowerCase() },
    { nome: "ID", valor: (r) => API.texto(r, "00100020") },
    { nome: "Descrição", valor: (r) => API.texto(r, "00081030").toLocaleLowerCase() },
    { nome: "Modalidade", valor: (r) => ((r["00080061"]?.Value as string[]) || []).join(", ") },
    { nome: "Imagens", valor: (r) => Number(API.texto(r, "00201208")) || 0, num: true },
  ];
  let ordem = lerPreferencia<{ col: string; desc: boolean }>("ordemLista", { col: "Data", desc: true });
  if (!COLUNAS.some((c) => c.nome === ordem.col)) ordem = { col: "Data", desc: true };
  let linhas: API.DicomJson[] = [];
  const titulos = COLUNAS.map((c) => {
    const b = el("button", { type: "button", class: "ordenar", "data-coluna": c.nome,
      title: tr("Ordenar (clique de novo para inverter)") }, tr(c.nome), el("span", { class: "seta-ordem", "aria-hidden": "true" }));
    b.onclick = () => {
      ordem = { col: c.nome, desc: ordem.col === c.nome ? !ordem.desc : c.nome === "Data" || !!c.num };
      gravarPreferencia("ordemLista", ordem);
      desenhar();
    };
    return el("th", { class: c.num ? "num" : "" }, b);
  });
  const tabela = el("table", { class: "lista" }, el("thead", {}, el("tr", {}, ...titulos)), corpo);
  app.replaceChildren(cabecalho(), el("main", { class: "telalista" },
    el("div", { class: "lista-esq" }, form, rapidos, contagem, estado, tabela), previa), tarja());
  const desenhar = () => {
    const col = COLUNAS.find((c) => c.nome === ordem.col)!;
    titulos.forEach((th, i) => {
      const sel = COLUNAS[i].nome === ordem.col;
      th.setAttribute("aria-sort", sel ? (ordem.desc ? "descending" : "ascending") : "none");
      th.querySelector(".seta-ordem")!.textContent = sel ? (ordem.desc ? " ▼" : " ▲") : "";
    });
    const k = (r: API.DicomJson) => col.valor(r);
    const ordenadas = linhas.map((r, i) => ({ r, i, v: k(r) })).sort((a, b) => {
      const c = typeof a.v === "number" && typeof b.v === "number" ? a.v - b.v
        : String(a.v).localeCompare(String(b.v), undefined, { numeric: true, sensitivity: "base" });
      return (ordem.desc ? -c : c) || a.i - b.i;
    });
    corpo.replaceChildren();
    const passa = (uid: string) => {
      const st = situacoes[uid];
      if (!situacao) return true;
      if (!st) return false;
      return situacao === "sem" ? !st.laudo : situacao === "draft" ? st.laudo === "draft"
        : situacao === "final" ? !!st.laudo && st.laudo !== "draft" : st.revisar > 0;
    };
    let mostrados = 0;
    for (const { r } of ordenadas) {
      const uid = API.texto(r, "0020000D");
      if (!passa(uid)) continue;
      mostrados++;
      const tr_ = el("tr", { tabindex: 0, "data-uid": uid },
        el("td", {}, dataBr(API.texto(r, "00080020"))),
        el("td", {}, API.texto(r, "00100010"),
          ...(situacoes[uid]?.achados ? [el("em", { class: `selo-ia${situacoes[uid].revisar ? " revisar" : ""}`,
            title: situacoes[uid].revisar ? `${situacoes[uid].revisar} ${tr("achado(s) de IA para revisar")}` : tr("Achados de IA revisados") }, "IA")] : []),
          ...(situacoes[uid]?.laudo ? [el("em", { class: `selo-laudo ${situacoes[uid].laudo === "draft" ? "rascunho" : "assinado"}`,
            title: tr(situacoes[uid].laudo === "draft" ? "Laudo em rascunho" : "Laudo assinado") }, tr(situacoes[uid].laudo === "draft" ? "R" : "L"))] : [])),
        el("td", {}, API.texto(r, "00100020")), el("td", {}, API.texto(r, "00081030")),
        el("td", {}, ((r["00080061"]?.Value as string[]) || []).join(", ")),
        el("td", { class: "num" }, API.texto(r, "00201208")));
      tr_.ondblclick = () => abrir(uid);
      tr_.onclick = () => { if (toque() || celular()) abrir(uid); else void mostrarPrevia(uid); };   // no toque não há duplo clique
      tr_.onfocus = () => { if (!celular() && selecionado !== uid && document.activeElement === tr_ && teclou) void mostrarPrevia(uid); };
      if (uid === selecionado) tr_.classList.add("sel");
      for (const [i, c] of [...tr_.children].entries()) c.setAttribute("data-col", tr(COLUNAS[i].nome));
      tr_.onkeydown = (e) => { if ((e as KeyboardEvent).key === "Enter") abrir(uid); };
      if (antes?.ultimo === uid) tr_.classList.add("ultimo");      // o exame que estava aberto
      corpo.append(tr_);
    }
    const ult = corpo.querySelector<HTMLElement>("tr.ultimo");
    if (ult) { ult.scrollIntoView({ block: "center" }); ult.focus({ preventScroll: true }); }
    contagem.textContent = linhas.length ? `${mostrados} ${tr(mostrados === 1 ? "exame" : "exames")}${mostrados < linhas.length ? ` ${tr("de")} ${linhas.length}` : ""}` : "";
    estado.textContent = linhas.length && !mostrados ? tr("Nenhum exame com esta situação.") : (linhas.length ? "" : estado.textContent);
  };
  // as setas andam pela lista e a prévia acompanha
  let teclou = false;
  corpo.addEventListener("keydown", (e) => {
    const k = (e as KeyboardEvent).key;
    if (k !== "ArrowDown" && k !== "ArrowUp") return;
    const atual = document.activeElement as HTMLElement | null;
    const alvo = (k === "ArrowDown" ? atual?.nextElementSibling : atual?.previousElementSibling) as HTMLElement | null;
    if (alvo) { e.preventDefault(); teclou = true; alvo.focus(); teclou = false; }
  });
  const procurar = async () => {
    estado.textContent = tr("Carregando…");
    corpo.replaceChildren();
    const q = new URLSearchParams();
    const t = busca.value.trim();
    if (t) q.set("PatientName", `*${t}*`);
    const d1 = de.value.replace(/-/g, ""), d2 = ate.value.replace(/-/g, "");
    if (d1 || d2) q.set("StudyDate", `${d1}-${d2}`);
    if (mod.value) q.set("ModalitiesInStudy", mod.value);
    q.set("limit", "300");
    guardar();
    pMod.marcar();
    linhas = await API.qido(`/studies?${q}`);
    estado.textContent = linhas.length ? "" : tr("Nenhum exame encontrado.");
    situacoes = {};
    desenhar();
    // a situação (laudo, IA) chega em seguida: os selos e o filtro de situação
    if (linhas.length) {
      try {
        const r = await API.pedir(`${location.origin}/api/web/lista/situacoes`, { method: "POST",
          headers: { "Content-Type": "application/json" }, body: JSON.stringify({ studies: linhas.map((x) => API.texto(x, "0020000D")) }) });
        if (r.ok) { situacoes = ((await r.json()) as { estudos: Record<string, Situacao> }).estudos; desenhar(); }
      } catch { /* sem a situação: a lista continua */ }
    }
    if (antes?.ultimo && !selecionado && !celular() && linhas.some((x) => API.texto(x, "0020000D") === antes.ultimo)) void mostrarPrevia(antes.ultimo);
  };
  form.onsubmit = (e) => { e.preventDefault(); void procurar(); };
  if (!antes?.ultimo) busca.focus();
  await procurar();
}

// ------------------------------------------------------------------ exame
// 0.99.97: interface no estilo do Weasis — uma barra de ícones; cada botão do mouse com a sua função (clicar no
// ícone com o botão que deve fazê-la, como no Ipê; a marca embaixo do ícone diz qual); painéis laterais
// recolhíveis (séries à esquerda; Imagem, Medidas, DICOM e PET à direita); menu do botão direito na imagem.

const NOMES_FERRAMENTAS: Record<Ferramenta, string> = {
  janela: "Janela/nível", mover: "Mover", zoom: "Zoom", rolar: "Rolar cortes", linhas: "Linhas de referência",
  regua: "Régua", angulo: "Ângulo", cobb: "Ângulo de Cobb", elipse: "ROI elíptica", retangulo: "ROI retangular",
  poligono: "ROI livre", pixel: "Valor do pixel", seta: "Seta", calibracao: "Calibração",
  suvmax: "SUV máximo perto do cursor", lupa: "Lupa",
  // 0.100.178
  laser: "Apresentação: laser", traco: "Apresentação: traço que some", setatemp: "Apresentação: seta que some",
  tarja: "Tarja (esconde texto gravado na imagem)",
  tttg: "TT-TG", membro: "Eixos do membro inferior", hto: "Osteotomia tibial alta (Miniaci)",
  arcope: "Arco do pé (pé plano)", balanco: "Equilíbrio sagital da coluna",
};

/** Ícones (24×24, traço). */
const IC: Record<string, string> = {
  ia: "M9 3v3M15 3v3M9 18v3M15 18v3M3 9h3M3 15h3M18 9h3M18 15h3M6 6h12v12H6zM10 10h4v4h-4z",
  enviar: "M3 11l18-8-8 18-2-8-8-2zM11 13l10-10",
  link: "M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1",
  overlay: "M12 3l9 5-9 5-9-5 9-5zM3 13l9 5 9-5M3 17.5l9 5 9-5",
  voltar: "M10 6l-6 6 6 6M4 12h16",
  janela: "M12 3a9 9 0 1 0 0.01 0M12 3v18M12 8h5M12 13h7",
  mover: "M12 2v20M2 12h20M9 5l3-3 3 3M9 19l3 3 3-3M5 9l-3 3 3 3M19 9l3 3-3 3",
  zoom: "M11 4a7 7 0 1 0 0.01 0M20 20l-4.2-4.2M11 8v6M8 11h6",
  rolar: "M4 7l8-4 8 4-8 4zM4 12l8 4 8-4M4 17l8 4 8-4",
  linhas: "M12 2v7M12 15v7M2 12h7M15 12h7M12 9a3 3 0 1 0 0.01 0",
  regua: "M3 17L17 3l4 4L7 21zM7 13l2 2M10 10l2 2M13 7l2 2",
  angulo: "M4 20h16M4 20L16 6M9.5 20a6 6 0 0 0-1.6-4.4",
  cobb: "M3 6l18 3M3 18l18-3M8 7v10",
  elipse: "M12 6c5 0 9 2.7 9 6s-4 6-9 6-9-2.7-9-6 4-6 9-6z",
  retangulo: "M4 6h16v12H4z",
  poligono: "M5 8l6-4 8 4-2 10-9 2z",
  pixel: "M12 3v6M12 15v6M3 12h6M15 12h6",
  seta: "M5 19L19 5M19 5h-8M19 5v8",
  calibracao: "M3 12h18M3 8v8M21 8v8M8 10v4M13 10v4",
  suvmax: "M12 3v4M12 17v4M3 12h4M17 12h4M12 9a3 3 0 1 0 0.01 0",
  lupa: "M10.5 4a6.5 6.5 0 1 0 0 13a6.5 6.5 0 1 0 0-13zM15.5 15.5L21 21M8 10.5h5M10.5 8v5",
  laser: "M12 9a3 3 0 1 0 0.01 0M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2",
  traco: "M3 17c3-6 6 2 9-4s6-2 9-6",
  setatemp: "M5 19L19 5M19 5h-7M19 5v7M4 8h0M8 4h0",
  tarja: "M3 8h18v8H3z",
  tttg: "M4 18h16M8 18V7M16 18v-8M8 7h8",
  membro: "M12 2v7M12 9l-2 13M12 9l2 13M9 9h6",
  hto: "M6 3l3 9-3 9M14 3l2 18M9 12h7",
  arcope: "M3 18h18M4 18c3-10 9-10 16 0M11 11v7",
  balanco: "M12 3v18M12 3c-4 5 4 9 0 14M9 21h6",
  aovivo: "M12 10a2 2 0 1 0 0.01 0M8.5 7.5a5 5 0 0 0 0 7M15.5 7.5a5 5 0 0 1 0 7M5.6 4.6a9 9 0 0 0 0 12.8M18.4 4.6a9 9 0 0 1 0 12.8",
  odonto: "M7 3c-2 0-3 2-3 5 0 3 1 5 2 8 1 3 1 5 3 5s2-4 3-6c1 2 1 6 3 6s2-2 3-5c1-3 2-5 2-8 0-3-1-5-3-5-2 0-3 1-5 1S9 3 7 3z",
  layout: "M3 3h8v8H3zM13 3h8v8h-8zM3 13h8v8H3zM13 13h8v8h-8z",
  mpr: "M12 3l8 4.5v9L12 21l-8-4.5v-9zM12 12l8-4.5M12 12v9M12 12L4 7.5",
  espessura: "M4 6h16M4 10h16M4 14h16M4 18h16",
  obliquo: "M4 20L20 4M8 4h12v12",
  girar: "M20 12a8 8 0 1 1-2.3-5.7M20 4v5h-5",
  dinamica: "M3 20h18M4 17l4-8 3 4 4-9 5 13",
  vasos: "M3 19c4-9 7 4 10-4s5-9 8-12M5 15c1-2 2.5-3 4-1M14 9c1-2 2-3 3.5-4",
  densidade: "M12 3c-4 5-7 8.5-7 12a7 7 0 0 0 14 0c0-3.5-3-7-7-12zM8.5 15.5a3.5 3.5 0 0 0 3.5 3.5",
  laudo: "M6 3h9l4 4v14H6zM14 3v5h5M9 12h7M9 16h7",
  pirads: "M3 12a9 7 0 1 0 18 0 9 7 0 1 0-18 0M8 10.5a4 3.5 0 1 0 8 0 4 3.5 0 1 0-8 0M5 15l4-2",
  esquema: "M7 5a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0M9.5 7.5v8M4 10.5l5.5-1.5 5.5 1.5M6 21l3.5-5.5L13 21M15.5 16a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0",
  petct: "M8 12a4 4 0 1 0 8 0 4 4 0 1 0-8 0M3 12a9 9 0 1 0 18 0 9 9 0 1 0-18 0",
  seg: "M4 4h7v7H4zM13 13h7v7h-7zM11 7.5h5.5V13",
  cine: "M7 4l13 8-13 8z",
  parar: "M6 5h4v14H6zM14 5h4v14h-4z",
  inverter: "M12 3a9 9 0 1 0 0.01 0M12 3v18M7 8l3 4-3 4",
  restaurar: "M4 12a8 8 0 1 0 2.3-5.7M4 4v5h5",
  carga: "M4 20V10M10 20V4M16 20v-7M2 20h20",
  painel: "M3 4h18v16H3zM9 4v16",
  copiar: "M8 8h12v12H8zM4 16V4h12",
  lixo: "M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13",
  texto: "M4 20h4L19 9l-4-4L4 16zM14 6l4 4",
  girar90: "M4 12a8 8 0 0 1 14-5.3M18 3v4h-4",
  espelhar: "M12 3v18M8 7l-5 5 5 5M16 7l5 5-5 5",
  serie: "M4 7l8-4 8 4-8 4zM4 12l8 4 8-4",
  botoes: "M7 3h10a4 4 0 0 1 4 4v10a8 8 0 0 1-16 0V7a4 4 0 0 1 2-3.5M12 3v7",
};

/** Algumas tags DICOM com nome, para a aba DICOM (as outras aparecem só pelo número). */
const NOMES_TAGS: Record<string, string> = {
  "00080008": "ImageType", "00080016": "SOPClassUID", "00080018": "SOPInstanceUID", "00080020": "StudyDate",
  "00080021": "SeriesDate", "00080030": "StudyTime", "00080031": "SeriesTime", "00080050": "AccessionNumber",
  "00080060": "Modality", "00080070": "Manufacturer", "00080080": "InstitutionName", "00081030": "StudyDescription",
  "0008103E": "SeriesDescription", "00081090": "ManufacturerModelName", "00100010": "PatientName",
  "00100020": "PatientID", "00100030": "PatientBirthDate", "00100040": "PatientSex", "00101010": "PatientAge",
  "00101030": "PatientWeight", "00180050": "SliceThickness", "00180060": "KVP", "00180088": "SpacingBetweenSlices",
  "00181150": "ExposureTime", "00181151": "XRayTubeCurrent", "00181164": "ImagerPixelSpacing",
  "00185101": "ViewPosition", "0020000D": "StudyInstanceUID", "0020000E": "SeriesInstanceUID",
  "00200011": "SeriesNumber", "00200013": "InstanceNumber", "00200032": "ImagePositionPatient",
  "00200037": "ImageOrientationPatient", "00200052": "FrameOfReferenceUID", "00201041": "SliceLocation",
  "00280002": "SamplesPerPixel", "00280004": "PhotometricInterpretation", "00280008": "NumberOfFrames",
  "00280010": "Rows", "00280011": "Columns", "00280030": "PixelSpacing", "00280100": "BitsAllocated",
  "00280101": "BitsStored", "00280103": "PixelRepresentation", "00281050": "WindowCenter",
  "00281051": "WindowWidth", "00281052": "RescaleIntercept", "00281053": "RescaleSlope", "00281056": "VOILUTFunction",
  "00020010": "TransferSyntaxUID", "00540016": "RadiopharmaceuticalInformationSequence", "00541001": "Units",
};

const LAYOUTS_PRONTOS: [number, number][] = [[1, 1], [1, 2], [2, 1], [1, 3], [2, 2], [2, 3]];

function janelasProntas(modalidade: string): [string, number, number][] {
  const porMod = config?.["viewer.wl_presets_mod"]?.[modalidade.toUpperCase()];
  const d = (porMod && Object.keys(porMod).length ? porMod : config?.["viewer.wl_presets"]) || {};
  return Object.keys(d).sort().map((k) => d[k]).filter((x) => Array.isArray(x) && x.length >= 3);
}

function lerPreferencia<T>(chave: string, padrao: T): T {
  try {
    const v = localStorage.getItem(`ipe.web.${chave}`);
    return v === null ? padrao : (JSON.parse(v) as T);
  } catch {
    return padrao;
  }
}

function gravarPreferencia(chave: string, valor_: unknown): void {
  try { localStorage.setItem(`ipe.web.${chave}`, JSON.stringify(valor_)); } catch { /* sem armazenamento */ }
}

function botaoIcone(rotulo: string, d: string, extra: Record<string, unknown> = {}): HTMLButtonElement {
  const b = el("button", { type: "button", class: "ic", "aria-label": tr(rotulo), title: tr(rotulo), ...extra }) as HTMLButtonElement;
  b.append(icone(d, 20));
  return b;
}

function seta(): SVGSVGElement {
  const s = icone("M6 9l6 6 6-6", 10);
  s.classList.add("caret");
  return s;
}

async function telaExame(study: string, tela: 1 | 2 = 1, janela = 0, anteriorDe = ""): Promise<void> {
  if (janela) document.title = `${tr("Ipê Web")} — ${tr("visualização")} ${janela}`;
  pararDisponiveis();
  mg?.encerrar();
  mg = null;
  din?.encerrar();
  din = null;
  void painelLaudo?.fechar();
  painelLaudo = null;
  grade?.encerrar();
  fecharMenus();
  if (erroDoVisor) await prepararVisor();
  if (erroDoVisor) {
    app.replaceChildren(cabecalho(), el("div", { class: "estado" },
      `${tr("Este navegador não conseguiu iniciar o visualizador de imagens")}: ${erroDoVisor}`));
    return;
  }
  // 0.100.60: o tempo de abertura (até a primeira imagem na tela e até tudo disponível) vai para o registro do servidor
  const tAbrir = performance.now();
  const etapasAbrir: Record<string, number> = {};
  let marcaAbrir = tAbrir;
  const marcarAbrir = (nome: string) => {
    const agora = performance.now();
    etapasAbrir[nome] = (etapasAbrir[nome] || 0) + (agora - marcaAbrir) / 1000;
    marcaAbrir = agora;
  };
  const todas = await API.qido(`/studies/${study}/series`);
  marcarAbrir("series");
  const segs = todas.filter((s) => API.texto(s, "00080060") === "SEG");
  const series = todas
    .filter((s) => !NAO_MOSTRA.has(API.texto(s, "00080060")))
    .sort((a, b) => Number(API.texto(a, "00200011") || 0) - Number(API.texto(b, "00200011") || 0));
  const estudo = (await API.qido(`/studies?StudyInstanceUID=${study}`))[0];
  if (!estudo) {
    app.replaceChildren(cabecalho(), el("div", { class: "estado" }, tr("Sem permissão para ver este exame.")));
    return;
  }
  marcarAbrir("exame");
  void API.avisarAbertura(study);
  const caso = CASO.casoDoExame(study);   // 0.100.56: aberto de um pacote de casos
  painelCaso?.encerrar();
  painelCaso = caso ? new CASO.PainelCaso(caso, (n) => { location.hash = `#/caso/${n}`; }) : null;
  const nomePac = API.texto(estudo, "00100010");
  const idPac = API.texto(estudo, "00100020");
  // 0.100.19: a janela de comparação mostra o exame anterior mais recente do paciente (se houver)
  const confJanela = janela ? JAN.configDaJanela(janela) : null;
  if (confJanela?.papel === "compare" && !anteriorDe && idPac) {
    const data = API.texto(estudo, "00080020");
    const outros = (await API.qido(`/studies?PatientID=${encodeURIComponent(idPac)}&limit=50`).catch(() => []))
      .filter((x) => API.texto(x, "00100020") === idPac && API.texto(x, "0020000D") !== study && API.texto(x, "00080020") <= data)
      .sort((a, b) => API.texto(b, "00080020").localeCompare(API.texto(a, "00080020")));
    if (outros.length) return telaExame(API.texto(outros[0], "0020000D"), 1, janela, study);
  }
  const paciente = `${nomePac}  ${idPac}\n${dataBr(API.texto(estudo, "00080020"))}  ${API.texto(estudo, "00081030")}`;

  // ---------------------------------------------------------------- barra de ícones
  const aviso = el("div", { class: "estado", role: "status" });
  const voltar = botaoIcone("Voltar à lista", IC.voltar, { onclick: () => voltarALista() });
  const chip = el("div", { class: "paciente" }, el("strong", {}, nomePac),
    el("span", {}, `${anteriorDe ? `${tr("ANTERIOR")} · ` : ""}${idPac} · ${API.texto(estudo, "00081030")} · ${dataBr(API.texto(estudo, "00080020"))}`));
  if (anteriorDe) chip.classList.add("anterior-de");

  // ferramentas que vão para um botão do mouse (com famílias: o ícone mostra a escolhida; a setinha troca)
  type Grupo = { nome: string; membros: Ferramenta[] };
  const GRUPOS: Grupo[][] = [
    [{ nome: "Janela/nível", membros: ["janela"] }, { nome: "Mover", membros: ["mover"] },
      { nome: "Zoom e lupa", membros: ["zoom", "lupa"] }, { nome: "Rolar cortes", membros: ["rolar"] },
      { nome: "Linhas de referência", membros: ["linhas"] }],
    [{ nome: "Régua", membros: ["regua"] }, { nome: "Ângulos e ortopedia", membros: ["angulo", "cobb", "tttg", "membro", "hto", "arcope", "balanco"] },
      { nome: "ROIs", membros: ["elipse", "retangulo", "poligono"] }, { nome: "Valor do pixel", membros: ["pixel"] },
      // 0.100.178: a seta com o que também só desenha — a tarja e as de apresentação (somem sozinhas)
      { nome: "Seta, tarja e apresentação", membros: ["seta", "tarja", "laser", "traco", "setatemp"] },
      { nome: "Calibração", membros: ["calibracao"] },
      { nome: "SUV máximo perto do cursor", membros: ["suvmax"] }],
  ];
  const BOTAO_DO_EVENTO: Record<number, keyof Botoes> = { 0: "esq", 1: "meio", 2: "dir" };
  const NOME_BOTAO: Record<keyof Botoes, string> = { esq: "botão esquerdo", meio: "botão do meio", dir: "botão direito" };
  const escolhida = new Map<Grupo, Ferramenta>();
  const iconesFerr: { g: Grupo; b: HTMLButtonElement; marcas: HTMLElement[] }[] = [];
  const rodapeBotoes = el("span", { class: "botoes-mouse" });
  const atualizarMarcas = () => {
    const bs = botoes();
    for (const { g, b, marcas } of iconesFerr) {
      const f = escolhida.get(g) ?? g.membros[0];
      const quais = (["esq", "meio", "dir"] as (keyof Botoes)[]).filter((k) => g.membros.includes(bs[k]));
      (["esq", "meio", "dir"] as (keyof Botoes)[]).forEach((k, n) => marcas[n].classList.toggle("on", g.membros.includes(bs[k])));
      b.classList.toggle("ativo", quais.length > 0);
      b.dataset.ferramenta = f;
      b.replaceChildren(icone(IC[f], 20), ...(g.membros.length > 1 ? [seta()] : []), b.querySelector(".marcas") || el("span"));
      const nome = tr(NOMES_FERRAMENTAS[f]);
      const titulo = `${nome}${quais.length ? ` — ${quais.map((k) => tr(NOME_BOTAO[k])).join(", ")}` : ""}. ` +
        tr("Clique com o botão do mouse que deve fazer esta função.");
      b.title = titulo;
      b.setAttribute("aria-label", titulo);
    }
    rodapeBotoes.textContent = `${tr("Esquerdo")}: ${tr(NOMES_FERRAMENTAS[bs.esq])} · ${tr("Meio")}: ${tr(NOMES_FERRAMENTAS[bs.meio])} · ` +
      `${tr("Direito")}: ${tr(NOMES_FERRAMENTAS[bs.dir])} (${tr("segurar")}) / ${tr("menu")} (${tr("clicar")}) · ${tr("Roda")}: ${tr("cortes")}`;
  };
  const escolher = (f: Ferramenta, botao: keyof Botoes = "esq") => {
    for (const linha of GRUPOS) for (const g of linha) if (g.membros.includes(f)) escolhida.set(g, f);
    aplicarBotoes({ [botao]: f });
    gravarPreferencia("botoes", botoes());
    atualizarMarcas();
  };
  (window as unknown as Record<string, unknown>).__ipeEscolher = escolher; // testes
  (window as unknown as Record<string, unknown>).__ipeBotoes = botoes; // testes
  const ferramentas = el("div", { class: "grupo" });
  const medicao = el("div", { class: "grupo" });
  GRUPOS.forEach((linha, n) => {
    for (const g of linha) {
      const b = el("button", { type: "button", class: "ic ferr" }) as HTMLButtonElement;
      b.dataset.idBarra = tr(g.nome);
      const marcas = [el("span"), el("span"), el("span")];
      const caixa = el("span", { class: "marcas", "aria-hidden": "true" }, ...marcas);
      b.append(caixa);
      b.oncontextmenu = (e) => e.preventDefault();
      b.onmousedown = (e) => {
        const botao = BOTAO_DO_EVENTO[e.button];
        if (!botao) return;
        e.preventDefault();
        const f = escolhida.get(g) ?? g.membros[0];
        // famílias: clicar na setinha (o canto direito do ícone) abre a escolha
        const r = b.getBoundingClientRect();
        if (g.membros.length > 1 && e.button === 0 && e.clientX > r.right - 12) {
          abrirMenu(g.membros.map((m) => ({ rotulo: tr(NOMES_FERRAMENTAS[m]), icone: IC[m], marcado: m === f,
            acao: () => escolher(m, "esq") })), 0, 0, tr(g.nome), b);
          return;
        }
        escolher(f, botao);
      };
      b.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); escolher(escolhida.get(g) ?? g.membros[0], "esq"); } };
      iconesFerr.push({ g, b, marcas });
      (n === 0 ? ferramentas : medicao).append(b);
    }
  });

  const bLayout = botaoIcone("Layout dos quadros", IC.layout);
  bLayout.append(seta());
  const bMpr = botaoIcone("MPR", IC.mpr);
  const bEspessura = botaoIcone("Espessura e projeção", IC.espessura);
  bEspessura.append(seta());
  const bObliquo = botaoIcone("Oblíquo", IC.obliquo);
  const bGirar = botaoIcone("Girar MIP", IC.girar, { "aria-pressed": "false" });
  const bPet = botaoIcone("PET/CT", IC.petct);
  const bDin = botaoIcone("Dinâmica da mama", IC.dinamica, { "aria-pressed": "false" });
  if (!todas.some((s) => API.texto(s, "00080060") === "MR")) bDin.disabled = true;
  // 0.100.50: densidade mamária (a rede da NYU, medida no servidor) — só em exame com mamografia
  const bDens = botaoIcone("Densidade mamária", IC.densidade);
  if (!todas.some((s) => API.texto(s, "00080060") === "MG")) bDens.style.display = "none";
  // 0.100.51: calcificações vasculares da mama (SCU-Net, no servidor)
  const bVasos = botaoIcone("Calcificações vasculares", IC.vasos);
  if (!todas.some((s) => API.texto(s, "00080060") === "MG")) bVasos.style.display = "none";
  const bSeg = botaoIcone("Segmentação (SEG)", IC.seg);
  bSeg.append(seta());
  if (!segs.length) bSeg.disabled = true;
  const bCine = botaoIcone("Cine", IC.cine, { "aria-pressed": "false" });
  const bCineMenu = el("button", { type: "button", class: "ic estreito", "aria-label": tr("Velocidade do cine"),
    title: tr("Velocidade do cine") }, seta());
  const bLaudo = botaoIcone("Laudo", IC.laudo, { "aria-pressed": "false" });
  // 0.100.74: os esquemas-guia do exame (fora do laudo)
  const bEsquema = botaoIcone("Esquema", IC.esquema);
  // 0.100.79: PI-RADS (RM de próstata) — só em RM com próstata/pelve na descrição do exame ou das séries
  const bPirads = botaoIcone("PI-RADS (RM de próstata)", IC.pirads);
  const ehProstata = /PROSTAT|PI-?RADS|PELV/i.test(`${estudo ? API.texto(estudo, "00081030") : ""} ${todas.map((x) => API.texto(x, "0008103E")).join(" ")}`);
  if (!todas.some((x) => API.texto(x, "00080060") === "MR") || !ehProstata) bPirads.style.display = "none";
  // 0.100.9: enviar ao PACS (só com a permissão de enviar)
  const podeEnviar = !!config?.usuario.perms?.includes("send");
  const bEnviar = botaoIcone("Enviar a um destino DICOM", IC.enviar);
  if (!podeEnviar) bEnviar.style.display = "none";      // (o estilo do botão de ícone venceria o hidden)
  // 0.100.109: link do exame (sem senha) — quem pode exportar; nunca dentro de uma sessão aberta por link
  // 0.100.112: o "Link do exame" (0.100.109) vai no mesmo botão do envio — um botão a mais na barra empurrava outros
  // para o "»" já em 1920 px. Com as duas permissões, o botão abre um menu; com uma só, vai direto.
  const podeLink = !!config?.usuario.perms?.includes("export") && !API.linkExame() && !caso;
  if (podeLink) {
    bEnviar.style.display = "";
    const t = podeEnviar ? tr("Enviar ou criar link do exame") : tr("Link do exame (sem senha)");
    bEnviar.title = t;
    bEnviar.setAttribute("aria-label", t);
  }
  const abrirLink = async () => abrirPainel(await painelLinkExame(study), bEnviar, tr("Link do exame"));
  const listaEnvios = new ListaEnvios();
  // 0.100.10: CAD/IA pelo navegador (só com a permissão de pedir CAD/IA)
  const podeIA = !!config?.usuario.perms?.includes("ai");
  // 0.100.16: a aba IA também para quem revisa achados (escreve laudos), mesmo sem pedir IA
  const abaIAVisivel = podeIA || !!config?.usuario.perms?.includes("report");
  const bIA = botaoIcone("CAD/IA neste exame", IC.ia);
  if (!podeIA) bIA.style.display = "none";
  const listaIA = new TarefasIA(study);
  tarefasIA = listaIA;
  const bTarefasIA = el("button", { type: "button", class: "link", style: "display: none",
    title: tr("As tarefas de IA deste exame e o andamento") }, tr("IA")) as HTMLButtonElement;
  const bEnvios = el("button", { type: "button", class: "link", style: "display: none",
    title: tr("Os envios que você pediu e o andamento") }, tr("Envios")) as HTMLButtonElement;
  const bOverlay = botaoIcone("Overlay (CAD/IA, textos, medidas)", IC.overlay, { "aria-pressed": "true" });
  const bOverlayMenu = el("button", { type: "button", class: "ic estreito", "aria-label": tr("Opções do overlay"),
    title: tr("Opções do overlay") }, seta()) as HTMLButtonElement;
  const bInverter = botaoIcone("Inverter", IC.inverter);
  const bRestaurar = botaoIcone("Restaurar", IC.restaurar);
  const bCarga = el("button", { type: "button", class: "link", "aria-pressed": "false",
    title: tr("Quanto veio pela rede, em quanto tempo, e quanto levou para decodificar") }, tr("Carga")) as HTMLButtonElement;
  const bPainelEsq = botaoIcone("Recolher o painel de séries", "M15 6l-6 6 6 6", { class: "ic recolher" });
  const bPainelDir = botaoIcone("Recolher o painel de ferramentas", "M9 6l6 6-6 6", { class: "ic recolher" });
  const trilhoEsq = el("div", { class: "trilho" }, botaoIcone("Abrir o painel de séries", "M9 6l6 6-6 6"));
  const trilhoDir = el("div", { class: "trilho" }, botaoIcone("Abrir o painel de ferramentas", "M15 6l-6 6 6 6"));
  // 0.100.19: a aparência é do usuário — onde ficam as séries e os botões, e o modo leitura
  // 0.100.20: janelas ligadas — rolar, janela e zoom desta janela seguem para as outras janelas de visualização
  // 0.100.55: ligar vale também para os quadros desta janela (com um monitor só), não só entre janelas
  const bLigar = botaoIcone("Ligar os quadros e as janelas: rolagem, janela e zoom juntos", "M9 15l6-6M10 6l2-2a4 4 0 0 1 6 6l-2 2M14 18l-2 2a4 4 0 0 1-6-6l2-2");
  const bLeitura = botaoIcone("Modo leitura (só as imagens) — tecla F", "M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5");
  const bAparencia = botaoIcone("Aparência: posição das séries e dos botões", "M4 5h16v14H4zM9 5v14M4 10h5");
  const bGavetaEsq = botaoIcone("Séries", "M4 5h16v4H4zM4 11h16v4H4zM4 17h16v2H4z");
  const bGavetaDir = botaoIcone("Painel de ferramentas", "M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0M16 4v4M10 10v4M18 16v4");
  const nav = el("nav", { class: "barra", "aria-label": tr("Ferramentas") },
    el("div", { class: "grupo" }, voltar), el("div", { class: "grupo so-cel" }, bGavetaEsq, bGavetaDir), ferramentas, medicao,
    el("div", { class: "grupo" }, bLayout, bMpr, bEspessura, bObliquo, bGirar),
    el("div", { class: "grupo" }, bPet, bDin, bDens, bVasos, bSeg, bCine, bCineMenu),
    el("div", { class: "grupo" }, bInverter, bRestaurar, bOverlay, bOverlayMenu),
    el("div", { class: "grupo" }, bLaudo, bEsquema, bPirads, bEnviar, bIA),
    el("div", { class: "grupo" }, bLigar, bLeitura, bAparencia));
  const transbordo = barraComTransbordo(nav);   // 0.100.53: o que não cabe vai para o "»"
  // 0.100.178: botão direito na barra — tamanho dos ícones e quais aparecem (lembrado neste navegador)
  const idDoBotao = (b: HTMLButtonElement) => b.dataset.idBarra || b.getAttribute("aria-label") || b.title || "";
  const botoesDaBarra = () => [...nav.querySelectorAll<HTMLButtonElement>("button")].filter((b) =>
    !b.classList.contains("mais") && !b.closest(".so-cel") && !b.classList.contains("estreito") && idDoBotao(b));
  const aplicarBarra = () => {
    const fora = new Set(lerPreferencia<string[]>("barraEscondidos", []));
    for (const b of botoesDaBarra()) {
      b.classList.toggle("escondido-usuario", fora.has(idDoBotao(b)));
      // a setinha que abre o menu do botão (o "estreito" logo depois) vai junto
      const prox = b.nextElementSibling;
      if (prox instanceof HTMLButtonElement && prox.classList.contains("estreito")) prox.classList.toggle("escondido-usuario", fora.has(idDoBotao(b)));
    }
    const tam = lerPreferencia<string>("barraTamanho", "medio");
    nav.classList.toggle("icones-p", tam === "pequeno");
    nav.classList.toggle("icones-g", tam === "grande");
    transbordo.ajustar();
  };
  nav.addEventListener("contextmenu", (e) => {
    e.preventDefault();
    if ((e.target as HTMLElement).closest("button.ferr")) return;     // nas ferramentas, o direito escolhe o botão do mouse
    const fora = new Set(lerPreferencia<string[]>("barraEscondidos", []));
    const tam = lerPreferencia<string>("barraTamanho", "medio");
    const mudar = (novo: Set<string>) => { gravarPreferencia("barraEscondidos", [...novo]); aplicarBarra(); };
    const todos = botoesDaBarra();
    abrirMenu([
      { titulo: tr("Tamanho dos ícones") },
      ...([["pequeno", "Pequeno"], ["medio", "Médio"], ["grande", "Grande"]] as const).map(([k, n]) => ({
        rotulo: tr(n), marcado: tam === k, acao: () => { gravarPreferencia("barraTamanho", k); aplicarBarra(); } })),
      { separador: true },
      { rotulo: tr("Mostrar todos os ícones"), acao: () => mudar(new Set()) },
      { rotulo: tr("Esconder todos os ícones"), acao: () => mudar(new Set(todos.map(idDoBotao))) },
      { rotulo: tr("Ícones na barra"), sub: todos.map((b) => {
        const id = idDoBotao(b);
        return { rotulo: id, marcado: !fora.has(id), acao: () => { const s = new Set(fora); if (s.has(id)) s.delete(id); else s.add(id); mudar(s); } };
      }) },
    ], e.clientX, e.clientY, tr("Barra de ferramentas"));
  });
  aplicarBarra();

  // ---------------------------------------------------------------- painéis
  const tira = el("aside", { class: "tira", "aria-label": tr("Séries") },
    el("div", { class: "titulo-painel com-botao" }, el("span", {}, tr("Séries")), bPainelEsq),
    el("div", { class: "dica" }, tr("Clique numa série para mostrar no quadro ativo, ou arraste-a até um quadro.")));
  const listaSeries = el("div", { class: "series" });
  const anteriores = el("div", { class: "anteriores" });
  // 0.100.55: documentos do exame e anexar PDF/imagens (arrastando ou pelo botão)
  const podeAnexar = !!config?.usuario.perms?.includes("import");
  const enviarAnexos = async (fs: File[]) => {
    aviso.textContent = tr("Anexando…");
    try {
      const r = await anexarArquivos(study, fs, nomePac.replace(/\^/g, " ").trim());
      aviso.textContent = r.texto;
      if (r.ok) {
        await novasSeries();
        await docs.carregar();
      }
    } catch (e) {
      aviso.textContent = `${tr("Não deu para anexar:")} ${(e as Error).message}`;
    }
  };
  const docs = new PainelDocumentos(study, podeAnexar, (fs) => void enviarAnexos(fs), (t) => { aviso.textContent = t; });
  soltarArquivos = podeAnexar ? (fs) => void enviarAnexos(fs) : null;
  tira.append(listaSeries, docs.raiz, el("div", { class: "titulo-painel" }, tr("Exames anteriores")), anteriores);
  const telas = el("section", { class: "grade" });
  const painelCarga = el("pre", { class: "painel-carga", hidden: true });

  const ABAS = ["Caso", "Imagem", "Medidas", "DICOM", "PET", "Filme", "IA"] as const;
  type Aba = typeof ABAS[number];
  const corpoAba = el("div", { class: "corpo-aba", role: "tabpanel" });
  const botoesAba = new Map<Aba, HTMLButtonElement>();
  const abas = el("div", { class: "abas", role: "tablist", "aria-label": tr("Painéis") });
  for (const a of ABAS) {
    const b = el("button", { type: "button", role: "tab", "aria-selected": "false", "data-aba": a }, tr(a)) as HTMLButtonElement;
    b.onclick = () => mostrarAba(a);
    if (a === "Filme" && !config?.usuario.perms?.includes("print")) b.style.display = "none";   // 0.100.11
    if (a === "IA" && !abaIAVisivel) b.style.display = "none";                                   // 0.100.12
    if (a === "Caso" && !caso) b.style.display = "none";                                        // 0.100.56
    if (caso && (a === "Filme" || a === "IA")) b.style.display = "none";
    botoesAba.set(a, b);
    abas.append(b);
  }
  abas.append(bPainelDir);
  const lateral = el("aside", { class: "lateral", "aria-label": tr("Painel de ferramentas") }, abas, corpoAba);
  const geral = el("span", { class: "disponiveis", title: tr("Imagens já baixadas e prontas no navegador") });
  const cargaCurta = el("span", { class: "carga-curta" });
  const rodape = el("footer", { class: "rodape" }, geral, cargaCurta, bCarga, bEnvios, bTarefasIA, rodapeBotoes,
    el("span", { class: "tarja-rodape" }, tr("Não destinado a uso diagnóstico")));
  const area = el("div", { class: "area" }, telas, aviso, painelCarga);
  const cabeca = cabecalho(chip, nav);
  const principal = el("main", { class: "telaexame" }, trilhoEsq, tira, area, lateral, trilhoDir);
  app.replaceChildren(cabeca, principal, rodape);
  // ---------------------------------------------------------------- 0.100.19: aparência
  type PosSeries = "esquerda" | "embaixo" | "cima";
  type PosBarra = "cima" | "esquerda";
  let posSeries = lerPreferencia<PosSeries>("posSeries", "esquerda");
  let posBarra = lerPreferencia<PosBarra>("posBarra", "cima");
  const aplicarAparencia = () => {
    const c = celular();                       // no celular o layout é o do celular
    app.classList.toggle("series-embaixo", !c && posSeries === "embaixo");
    app.classList.toggle("series-cima", !c && posSeries === "cima");
    app.classList.toggle("barra-esquerda", !c && posBarra === "esquerda");
    if (!c && posBarra === "esquerda") { if (nav.parentElement !== principal) principal.prepend(nav); }
    else if (nav.parentElement !== cabeca) chip.after(nav);
    requestAnimationFrame(() => grade?.redimensionar());
  };
  aplicarAparencia();
  consultaCel.addEventListener?.("change", aplicarAparencia);
  const leitura = (ligar: boolean) => {
    app.classList.toggle("leitura", ligar);
    bLeitura.classList.toggle("ligado", ligar);
    requestAnimationFrame(() => grade?.redimensionar());
  };
  bLeitura.onclick = () => leitura(!app.classList.contains("leitura"));
  const sairLeitura = el("button", { type: "button", class: "sair-leitura", title: tr("Sair do modo leitura (Esc ou F)") }, tr("Sair do modo leitura")) as HTMLButtonElement;
  sairLeitura.onclick = () => leitura(false);
  area.append(sairLeitura);
  const teclaLeitura = (e: KeyboardEvent) => {
    if (grade !== g) { window.removeEventListener("keydown", teclaLeitura); return; }
    const alvo = e.target as HTMLElement | null;
    if (alvo && (alvo.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(alvo.tagName))) return;
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === "f" || e.key === "F") { e.preventDefault(); leitura(!app.classList.contains("leitura")); }
    else if (e.key === "Escape" && app.classList.contains("leitura")) leitura(false);
  };
  window.addEventListener("keydown", teclaLeitura);
  bAparencia.onclick = () => {
    const serie = (v: PosSeries, r: string): ItemMenu => ({ rotulo: tr(r), marcado: posSeries === v,
      acao: () => { posSeries = v; gravarPreferencia("posSeries", v); aplicarAparencia(); } });
    const barra = (v: PosBarra, r: string): ItemMenu => ({ rotulo: tr(r), marcado: posBarra === v,
      acao: () => { posBarra = v; gravarPreferencia("posBarra", v); aplicarAparencia(); } });
    abrirMenu([{ titulo: tr("Séries") }, serie("esquerda", "À esquerda"), serie("embaixo", "Embaixo"), serie("cima", "Em cima"),
      { separador: true }, { titulo: tr("Botões (ferramentas)") }, barra("cima", "Em cima"), barra("esquerda", "À esquerda"),
      { separador: true }, { rotulo: tr("Modo leitura (só as imagens)"), dica: "F", marcado: app.classList.contains("leitura"),
        acao: () => leitura(!app.classList.contains("leitura")) }], 0, 0, tr("Aparência"), bAparencia);
  };

  const esqAberto = lerPreferencia("painelEsq", true);
  // 0.100.19: recolhido por padrão; 0.100.56: no caso, aberto (é onde estão a história e o resultado)
  const dirAberto = caso ? !celular() : lerPreferencia("painelDir", false);
  const ajustarPaineis = (esq: boolean, dir: boolean) => {
    if (celular() && esq && dir) { if (tira.hidden) dir = false; else esq = false; }   // uma gaveta por vez
    tira.hidden = !esq;
    lateral.hidden = !dir;
    trilhoEsq.hidden = esq;
    trilhoDir.hidden = dir;
    bGavetaEsq.classList.toggle("ligado", esq);
    bGavetaDir.classList.toggle("ligado", dir);
    if (!celular()) {                       // no celular as gavetas abrem e fecham toda hora: não é preferência
      gravarPreferencia("painelEsq", esq);
      gravarPreferencia("painelDir", dir);
    }
    requestAnimationFrame(() => grade?.redimensionar());
  };
  // 0.100.18: no celular os painéis são gavetas por cima da imagem, fechadas ao abrir
  bGavetaEsq.onclick = () => ajustarPaineis(tira.hidden, false);
  bGavetaDir.onclick = () => { ajustarPaineis(false, lateral.hidden); atualizarAba(); };
  telas.addEventListener("pointerdown", () => { if (celular() && (!tira.hidden || !lateral.hidden)) ajustarPaineis(false, false); }, true);
  ajustarPaineis(celular() ? false : esqAberto, celular() ? false : dirAberto);
  bPainelEsq.onclick = () => ajustarPaineis(false, !lateral.hidden);
  bPainelDir.onclick = () => { ajustarPaineis(!tira.hidden, false); };
  trilhoEsq.querySelector("button")!.onclick = () => ajustarPaineis(true, !lateral.hidden);
  trilhoDir.querySelector("button")!.onclick = () => { ajustarPaineis(!tira.hidden, true); atualizarAba(); };

  grade = new Grade(telas);
  grade.paciente = paciente;
  grade.aviso = (m: string) => { aviso.textContent = m; };
  (window as unknown as Record<string, unknown>).__ipeGrade = grade; // para os testes de ponta a ponta
  const g = grade;
  const rotuloAbrir = () => ({
    modalidades: [...new Set(series.map((x) => API.texto(x, "00080060")).filter(Boolean))].sort().join("\\"),
    series: series.length, versao: config?.versao || "" });
  let abriuPrimeira = false;
  const primeiraImagem = () => {
    if (abriuPrimeira || grade !== g) return;
    abriuPrimeira = true;
    g.raiz.removeEventListener("CORNERSTONE_IMAGE_RENDERED", primeiraImagem, true);
    marcarAbrir("imagem");
    API.relatarAbertura({ tipo: "primeira", ...rotuloAbrir(), total: (performance.now() - tAbrir) / 1000, etapas: etapasAbrir });
  };
  g.raiz.addEventListener("CORNERSTONE_IMAGE_RENDERED", primeiraImagem, true);
  let abriuTudo = false;
  let tudoPedido = false;           // todas as séries já entraram na fila de pré-carga
  {
    // com janelas separadas, ligado de saída (como antes); numa janela só, desligado até o médico ligar
    const chaveLigar = janela ? "janelasLigadas" : "quadrosLigados";
    let ligadas = lerPreferencia(chaveLigar, !!janela);
    // 0.100.78: na mamografia, a sincronia é a dela, desligada de fábrica (rolagem, zoom e entre janelas)
    g.mgLigar = lerPreferencia("mgLigados", false);
    const naMg = () => g.raiz.classList.contains("mg");
    const marcarLigar = () => {
      const on = naMg() ? g.mgLigar : ligadas;
      bLigar.classList.toggle("ligado", on);
      bLigar.setAttribute("aria-pressed", String(on));
      g.ligarQuadros = ligadas;
    };
    marcarLigar();
    g.aoMudarModo = marcarLigar;
    // numa janela só, o botão aparece quando há mais de um quadro (não ocupa a barra à toa)
    const verLigar = () => { bLigar.style.display = janela || g.quadros.length > 1 ? "" : "none"; };
    g.aoMontar = verLigar;
    verLigar();
    bLigar.onclick = () => {
      if (naMg()) {
        g.mgLigar = !g.mgLigar;
        gravarPreferencia("mgLigados", g.mgLigar);
        marcarLigar();
        if (!g.mgLigar) g.porLinhaDeFora(null);
        return;
      }
      ligadas = !ligadas;
      gravarPreferencia(chaveLigar, ligadas);
      marcarLigar();
      if (!ligadas) g.porLinhaDeFora(null);
    };
    if (janela) {
      g.aoAto = (ato) => { if (ligadas) JAN.canalJanelas()?.postMessage({ tipo: "ato", study, janela, ato } satisfies JAN.Recado); };
      const ouvirAto = (e: MessageEvent) => {
        if (grade !== g) { JAN.canalJanelas()?.removeEventListener("message", ouvirAto); return; }
        const m = e.data as JAN.Recado;
        if (m.tipo !== "ato" || !ligadas || m.janela === janela) return;
        g.aplicarAto(m.ato as Sinc, m.study === study);
      };
      JAN.canalJanelas()?.addEventListener("message", ouvirAto);
    }
  }
  // 0.100.2: o overlay (CAD/IA, GSPS, RTSTRUCT, SEG nas pilhas, textos, medidas, linhas de referência)
  const ov = new Overlay(g, study, () => {
    bOverlay.setAttribute("aria-pressed", String(ov.ligado));
    bOverlay.classList.toggle("ligado", ov.ligado && ov.tem());
  });
  (window as unknown as Record<string, unknown>).__ipeOverlay = ov;
  bOverlay.onclick = () => ov.alternar();
  bOverlayMenu.onclick = () => ov.menu(bOverlayMenu);
  const ovPronto = ov.carregar();
  // 0.100.178: barra de posição com marcas, apresentação, tarja e ortopedia
  const ex = new Extras(g, study);
  (window as unknown as Record<string, unknown>).__ipeExtras = ex;
  ex.refsIA = () => {
    const s = new Set<string>();
    if (!ov.ligado || !ov.iaOn) return s;
    for (const o of ov.objetos) {
      if (!ov.visivel(o)) continue;
      for (const [sop, gs] of Object.entries(o.por_sop || {})) for (const gr of gs as { quadro?: number }[]) s.add(`${sop}|${gr.quadro === undefined || gr.quadro < 0 ? 0 : gr.quadro}`);
      for (const m of o.mascaras || []) s.add(`${m.sop}|${m.quadro < 0 ? 0 : m.quadro}`);
    }
    return s;
  };
  void ovPronto.then(() => ex.redesenhar());
  // 0.100.178: compartilhar ao vivo — a barra da sessão fica em cima dos quadros
  const barraVivo = el("div", { class: "aovivo-barra", role: "status" });
  barraVivo.hidden = true;
  area.prepend(barraVivo);
  let vivo: AoVivo | null = null;
  const palco: Palco = {
    g, study, ex, barra: barraVivo,
    mostrar: (s, i, st) => mostrarNoAtivo(s, i, false, st),
    recarregarMedidas: () => recarregarMedidas(g.quadros.filter((q) => q.tipo === "pilha" && q.serie && q.serie.imageIds.length)
      .map((q) => ({ study: q.serie!.study, series: q.serie!.series, ids: q.serie!.imageIds, el: q.el }))),
    aviso: (t) => { aviso.textContent = t; },
    vivo: () => grade === g,
    podeConvidar: !!config?.usuario.perms?.includes("export") && !API.linkExame(),
  };
  const entrarNaSala = async (sala: string) => {
    try { vivo = await AoVivo.entrar(palco, sala); } catch (e) { aviso.textContent = `${tr("Não deu para entrar na sessão ao vivo")}: ${tr((e as Error).message)}`; }
  };
  const compartilharAoVivo = async () => {
    try { vivo = await AoVivo.criar(palco); } catch (e) { aviso.textContent = `${tr("Não deu para abrir a sessão ao vivo")}: ${tr((e as Error).message)}`; }
  };
  (window as unknown as Record<string, unknown>).__ipeCompartilhar = compartilharAoVivo; // testes
  // 0.100.179: "Adicionar à lista de casos" no menu do botão direito (as listas vêm ao abrir o exame)
  let listasDoMenu: REU.NoLista[] = [];
  if (config?.usuario.perms?.includes("case_lists") && !API.linkExame() && !caso) {
    void REU.arvore().then((ls) => { listasDoMenu = ls.filter((x) => x.tipo !== "folder" && x.tipo !== "smart"); }).catch(() => undefined);
  }
  const adicionarALista = async (id: number, nome: string) => {
    try {
      const r = await REU.adicionar(id, study);
      aviso.textContent = r.novo ? `${tr("Exame adicionado à lista")} ${nome}.` : `${tr("O exame já estava na lista")} ${nome}.`;
    } catch (e) { aviso.textContent = (e as Error).message; }
  };
  // 0.100.179: caso de uma reunião — a barra da reunião em cima; e a reunião ao vivo (se houver) segue esta tela
  const barraReuniao = janela ? null : REU.barraDoCaso(study);
  if (barraReuniao) area.prepend(barraReuniao);
  const naReuniao = !!barraReuniao;
  if (naReuniao) vivo = REU.anexarAoCaso(study, (v) => v.anexar(palco));
  const teclaExtras = (e: KeyboardEvent) => {
    if (grade !== g) { window.removeEventListener("keydown", teclaExtras); return; }
    if (e.key === "Escape") { if (ex.cancelar()) e.preventDefault(); return; }
    // Alt+, e Alt+. : marca anterior e próxima (as do Ipê de mesa)
    if (e.altKey && (e.key === "," || e.key === ".")) {
      const q = g.quadros[g.ativo];
      if (q) { e.preventDefault(); ex.irParaMarca(q, e.key === "." ? 1 : -1); }
    }
  };
  window.addEventListener("keydown", teclaExtras);
  const d = new Disponiveis();
  disp = d;
  const cron = new Cronometro();
  cronometro = cron;
  (window as unknown as Record<string, unknown>).__ipeCarga = cron; // testes
  const barras = new Map<string, { item: HTMLElement; barra: HTMLElement; texto: HTMLElement }>();
  d.aoMudar = () => {
    for (const [uid, b] of barras) {
      const pc = d.porcentagem(uid);
      const fim = pc === null || pc >= 100;
      b.item.classList.toggle("baixando", !fim);
      b.barra.style.width = `${pc ?? 0}%`;
      b.texto.textContent = fim ? "" : `${pc}%`;
    }
    const g0 = d.geral();
    geral.textContent = g0.porcentagem >= 100 ? ""
      : `${tr("Imagens disponíveis:")} ${g0.porcentagem}%${d.cheio ? ` (${tr("memória do navegador cheia; o resto vem ao mostrar")})` : ""}`;
    const r = cron.resumo();
    if (g0.porcentagem >= 100 && tudoPedido && !abriuTudo && abriuPrimeira && r.imagens > 0) {
      abriuTudo = true;
      API.relatarAbertura({ tipo: "tudo", ...rotuloAbrir(), total: (performance.now() - tAbrir) / 1000, imagens: g0.total,
        mb: r.bytesRede / 1e6, mb_s: r.mbPorSegundo, decod_ms: r.decodificacaoMediaMs, do_cache: r.doCache });
    }
    cargaCurta.textContent = r.pedidos ? `${tr("Rede")} ${r.mbPorSegundo.toFixed(1)} MB/s · ${tr("decodificação")} ${r.decodificacaoMediaMs.toFixed(1)} ms` : "";
  };
  (window as unknown as Record<string, unknown>).__ipeDisp = d; // testes
  const carregadas = new Map<string, Promise<Awaited<ReturnType<typeof carregarSerie>>>>();
  const frescas = new Set<string>();                    // 0.100.105: séries que cresceram (o exame está chegando)
  const pegar = (uid: string, estudo = study) => {       // (0.100.21: `estudo` — série arrastada de outra janela, de outro exame)
    if (!carregadas.has(uid)) {
      const fresco = frescas.delete(uid);
      carregadas.set(uid, carregarSerie(estudo, uid, fresco).then((s) => {
        if (s && disp === d) d.conhecer(uid, s.imageIds);
        return s;
      }));
    }
    return carregadas.get(uid)!;
  };
  const mostrarNoAtivo = async (uid: string, i = g.ativo, daTira = false, estudo = study) => {
    aviso.textContent = tr("Carregando…");
    const s = await pegar(uid, estudo || study).catch(() => null);
    if (!s) {
      aviso.textContent = tr("Esta série não tem imagens que o navegador mostre.");
      return;
    }
    aviso.textContent = "";
    await g.mostrar(i, s);
    if (daTira && celular() && !tira.hidden) ajustarPaineis(false, false);      // escolheu a série: a gaveta sai da frente
    atualizarAba();
  };
  const itemSerie = (s: API.DicomJson) => {
    const uid = API.texto(s, "0020000E");
    const img = el("img", { alt: "" }) as HTMLImageElement;
    void API.miniatura(study, uid).then((u) => { if (u) img.src = u; });
    const barra = el("i");
    const texto = el("b");
    const item = el("button", { class: "serie", title: API.texto(s, "0008103E"), draggable: "true",
      "data-serie": uid }, img,
      el("span", {}, `${API.texto(s, "00200011")} ${API.texto(s, "00080060")} · ${API.texto(s, "00201209")}`),
      el("small", {}, API.texto(s, "0008103E")), el("div", { class: "disp" }, barra), texto);
    item.onclick = () => void mostrarNoAtivo(uid, g.ativo, true);
    item.ondragstart = (e) => {
      e.dataTransfer?.setData(TIPO_ARRASTO, uid);
      e.dataTransfer?.setData(TIPO_ARRASTO_ESTUDO, study);       // para soltar noutra janela de visualização
      if (e.dataTransfer) e.dataTransfer.effectAllowed = "copy";
    };
    barras.set(uid, { item, barra, texto });
    d.estimar(uid, Number(API.texto(s, "00201209") || 0));
    listaSeries.append(item);
  };
  for (const s of series) itemSerie(s);
  /** 0.100.15: as séries que a IA gravou entram na mesma sessão (sem fechar e abrir o exame): as imagens na tira
   *  e as SEG no menu de segmentação. Devolve as SEG novas. */
  const novasSeries = async (): Promise<API.DicomJson[]> => {
    const agora = await API.qido(`/studies/${study}/series`).catch(() => [] as API.DicomJson[]);
    const conhecidas = new Set(todas.map((x) => API.texto(x, "0020000E")));
    const novas = agora.filter((x) => !conhecidas.has(API.texto(x, "0020000E")));
    todas.push(...novas);
    const segsNovas = novas.filter((x) => API.texto(x, "00080060") === "SEG");
    segs.push(...segsNovas);
    if (segs.length) bSeg.disabled = false;
    for (const x of novas.filter((y) => !NAO_MOSTRA.has(API.texto(y, "00080060")))
      .sort((a, b) => Number(API.texto(a, "00200011") || 0) - Number(API.texto(b, "00200011") || 0))) {
      series.push(x);
      itemSerie(x);
    }
    return segsNovas;
  };
  // 0.100.105: o exame que ainda está chegando do PACS (aberto pelo link externo enquanto baixa): de 3 em 3 s, as
  // séries novas entram na tira e a série que cresceu é recarregada no quadro, na mesma imagem; um aviso mostra quanto
  // já chegou. Para quando o download termina (ou o exame é fechado).
  const chegando = el("div", { class: "chegando", role: "status" });
  const acompanharChegada = async (): Promise<void> => {
    if (caso || grade !== g) return;
    type Dl = { study_uid: string; estado: string; feitas: number; total: number; id: number };
    let dl: Dl | undefined;
    try {
      const r = await API.pedir(`${location.origin}/api/web/pacs/downloads`);
      if (r.ok) dl = ((await r.json()) as { downloads: Dl[] }).downloads
        .filter((x) => x.study_uid === study).sort((a, b) => b.id - a.id)[0];
    } catch { /* sem rede agora */ }
    const ativo = !!dl && (dl.estado === "waiting" || dl.estado === "running");
    if (!ativo && !chegando.isConnected) return;               // nada chegando: nem começa
    if (!chegando.isConnected) aviso.after(chegando);
    try {
      await novasSeries();
      const agora = await API.qido(`/studies/${study}/series`).catch(() => [] as API.DicomJson[]);
      for (const x of agora) {
        const uid = API.texto(x, "0020000E");
        const n = Number(API.texto(x, "00201209") || 0);
        const s0 = series.find((y) => API.texto(y, "0020000E") === uid);
        if (!s0 || n <= Number(API.texto(s0, "00201209") || 0)) continue;
        s0["00201209"] = x["00201209"];                          // cresceu: rótulo, estimativa e quadros que a mostram
        const b = barras.get(uid);
        const rot = b?.item.querySelector("span");
        if (rot) rot.textContent = `${API.texto(x, "00200011")} ${API.texto(x, "00080060")} · ${n}`;
        d.estimar(uid, n);
        carregadas.delete(uid);
        frescas.add(uid);
        for (let i = 0; i < g.quadros.length; i++) {
          if (g.quadros[i].serie?.series !== uid) continue;
          const vp = g.viewport(i) as unknown as { getCurrentImageIdIndex?: () => number } | undefined;
          const atual = vp?.getCurrentImageIdIndex?.() ?? 0;
          const s = await pegar(uid).catch(() => null);
          if (s && grade === g) await g.mostrar(i, s, atual);
        }
      }
    } catch { /* tenta de novo na próxima volta */ }
    if (ativo) {
      chegando.textContent = `${tr("Baixando do PACS")}: ${dl!.feitas}${dl!.total ? ` / ${dl!.total}` : ""} ${tr("imagens")} — ${tr("o exame vai aparecendo enquanto chega")}`;
      window.setTimeout(() => void acompanharChegada(), 3000);
    } else {
      chegando.remove();
    }
  };
  void acompanharChegada();
  // 0.100.115: a tira acompanha o exame sempre — o que for gravado nele (esquema, anexo, IA, laudo, o que chegar do
  // PACS ou do Ipê de mesa) aparece sem fechar e abrir; o que foi apagado ou trocado (gravar o esquema de novo troca a
  // série) sai. Na hora, depois do que o próprio navegador grava; e de 20 em 20 s / ao voltar para a aba, para o resto.
  const sincronizarSeries = async (): Promise<void> => {
    if (caso || grade !== g) return;
    const agora = await API.qido(`/studies/${study}/series`).catch(() => null);
    if (!agora || grade !== g) return;
    const existem = new Set(agora.map((x) => API.texto(x, "0020000E")));
    const sumiram = todas.filter((x) => !existem.has(API.texto(x, "0020000E"))).map((x) => API.texto(x, "0020000E"));
    for (const uid of sumiram) {
      for (const lista of [todas, series, segs]) {
        const i = lista.findIndex((x) => API.texto(x, "0020000E") === uid);
        if (i >= 0) lista.splice(i, 1);
      }
      barras.get(uid)?.item.remove();
      barras.delete(uid);
      carregadas.delete(uid);
    }
    if (sumiram.length && !segs.length) bSeg.disabled = true;
    await novasSeries();
  };
  const atualizarTira = () => { void sincronizarSeries(); };
  const relogioTira = window.setInterval(() => {
    if (grade !== g) { window.clearInterval(relogioTira); return; }
    if (!document.hidden) atualizarTira();
  }, 20000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden && grade === g) atualizarTira(); });
  // 0.100.56: no pacote de casos, o que precisa do servidor some; "Mostrar o resultado" traz as séries, os documentos e
  // as marcações do resultado (esconder de novo reabre o caso)
  if (caso) {
    const FORA = new Set(["CAD/IA neste exame", "Calcificações vasculares", "Densidade mamária", "Enviar a um destino DICOM",
      "Laudo", "Dinâmica da mama", "Segmentação (SEG)"].map((x) => tr(x)));
    for (const b of nav.querySelectorAll("button")) if (FORA.has(b.getAttribute("aria-label") || "")) b.classList.add("fora-do-caso");
    for (const b of [bTarefasIA, bEnvios]) b.classList.add("fora-do-caso");
    const parar = CASO.quandoRevelar((st) => {
      if (st !== study || grade !== g) { if (grade !== g) parar(); return; }
      if (!CASO.revelado(study)) { rota(); return; }
      void (async () => {
        await novasSeries();
        await docs.carregar();
        for (const q of g.quadros) if (q.serie && q.serie.imageIds.length) void carregarMedidas(q.serie.study, q.serie.series, q.serie.imageIds, q.el);
      })();
    });
  }
  // 0.100.14: o selo "IA" nas séries com resultado de IA ou analisadas por uma (como no Ipê)
  const marcarIA = () => void API.seriesIA(study).then((m) => {
    for (const [uid, info] of Object.entries(m)) {
      const b = barras.get(uid);
      if (!b || b.item.querySelector(".selo-ia")) continue;
      const dica = `${tr(info.resultado ? "Resultado de IA" : "IA nesta série")}: ${info.ferramentas.map((f) => tr(f)).join(", ")}`;
      b.item.append(el("em", { class: `selo-ia${info.resultado ? " resultado" : ""}`, title: dica }, "IA"));
      b.item.title = `${b.item.title}\n${dica}`;
    }
  }).catch(() => undefined);
  marcarIA();
  // exames anteriores do mesmo paciente (abrir troca de exame)
  void (async () => {
    if (!idPac) return;
    const outros = (await API.qido(`/studies?PatientID=${encodeURIComponent(idPac)}&limit=50`).catch(() => []))
      .filter((x) => API.texto(x, "00100020") === idPac && API.texto(x, "0020000D") !== study)
      .sort((a, b) => API.texto(b, "00080020").localeCompare(API.texto(a, "00080020")));
    if (!outros.length) anteriores.append(el("div", { class: "dica" }, tr("Nenhum.")));
    for (const o of outros) {
      const b = el("button", { type: "button", class: "anterior" }, el("span", {}, API.texto(o, "00081030") || "—"),
        el("small", {}, dataBr(API.texto(o, "00080020"))));
      b.onclick = () => { location.hash = `#/exame/${API.texto(o, "0020000D")}`; };
      anteriores.append(b);
    }
  })();
  g.aoSoltar = (uid, i, estudo) => void mostrarNoAtivo(uid, i, false, estudo);
  const montar = (l: number, c: number) => {
    g.montar(l, c);
    const livres = g.quadros.map((q, i) => (q.serie ? -1 : i)).filter((i) => i >= 0);
    const usadas = new Set(g.quadros.map((q) => q.serie?.series).filter(Boolean));
    let resto = series.map((s) => API.texto(s, "0020000E")).filter((u) => !usadas.has(u));
    // 0.100.18: a 2ª e a 3ª janela de visualização começam nas séries seguintes às da janela anterior
    const pulo = janela > 1 && !anteriorDe ? (JAN.janelasAtivas().slice(0, janela - 1).filter((j) => j.papel === "viewer").length) * l * c : 0;
    if (pulo && resto.length > pulo) resto = [...resto.slice(pulo), ...resto.slice(0, pulo)];
    livres.forEach((i, k) => { if (resto[k]) void mostrarNoAtivo(resto[k], i); });
  };

  // ---------------------------------------------------------------- comandos
  let tocando = false;
  let fps = 10;
  let girando = false;
  const cine = (ligar: boolean) => {
    tocando = ligar;
    g.cine(tocando ? fps : null);
    bCine.replaceChildren(icone(tocando ? IC.parar : IC.cine, 20));
    bCine.setAttribute("aria-pressed", String(tocando));
    bCine.classList.toggle("ligado", tocando);
  };
  bCine.onclick = () => cine(!tocando);
  bCineMenu.onclick = () => abrirMenu([5, 10, 15, 20, 30].map((n) => ({ rotulo: `${n} ${tr("quadros/s")}`, marcado: n === fps,
    acao: () => { fps = n; if (tocando) g.cine(fps); } })), 0, 0, tr("Velocidade do cine"), bCineMenu);
  const layoutPainel = () => {
    const grade4 = el("div", { class: "grade-layout" });
    const rotulo = el("div", { class: "rotulo-layout" }, `${g.linhas} × ${g.colunas}`);
    const cel: HTMLButtonElement[] = [];
    const marcar = (l: number, c: number) => {
      for (const x of cel) {
        const [xl, xc] = x.dataset.layout!.split("x").map(Number);
        x.classList.toggle("on", xl <= l && xc <= c);
      }
      rotulo.textContent = `${l} × ${c}`;
    };
    for (let l = 1; l <= 4; l++) {
      for (let c = 1; c <= 4; c++) {
        const b = el("button", { type: "button", "aria-label": `${l} × ${c}`, "data-layout": `${l}x${c}` }) as HTMLButtonElement;
        b.onmouseenter = () => marcar(l, c);
        b.onfocus = () => marcar(l, c);
        b.onclick = () => { fecharMenus(); montar(l, c); };
        cel.push(b);
        grade4.append(b);
      }
    }
    const prot = (nome: string, dica: string, fn: () => void) => {
      const b = el("button", { type: "button", class: "protocolo" }, el("span", {}, tr(nome)), el("small", {}, dica));
      b.onclick = () => { fecharMenus(); fn(); };
      return b;
    };
    const conteudo = el("div", { class: "conteudo-layout" },
      el("div", { class: "menu-titulo" }, tr("Grade")), grade4, rotulo,
      el("div", { class: "menu-sep" }), el("div", { class: "menu-titulo" }, tr("Protocolos")),
      prot("MPR", "2 × 2", () => bMpr.click()), prot("PET/CT", tr("fusão · PET · MIP"), () => bPet.click()));
    grade4.onmouseleave = () => marcar(g.linhas, g.colunas);
    marcar(g.linhas, g.colunas);
    abrirPainel(conteudo, bLayout, tr("Layout dos quadros"));
  };
  bLayout.onclick = layoutPainel;
  bMpr.onclick = () => {
    if (g.abrirMPR()) {
      escolher("linhas", "esq");
      aviso.textContent = "";
    }
  };
  let espessuraMm = 0;
  let projecao: Projecao = "mip";
  bEspessura.onclick = () => abrirMenu([
    { titulo: tr("Espessura (quadros A, C, S)") },
    ...[0, 3, 5, 10, 20].map((n) => ({ rotulo: n ? `${n} mm` : tr("Corte fino"), marcado: n === espessuraMm,
      acao: () => { espessuraMm = n; g.espessura(espessuraMm, projecao); } })),
    { separador: true }, { titulo: tr("Projeção da espessura") },
    ...([["mip", "MIP"], ["minip", "MinIP"], ["media", tr("Média")]] as [Projecao, string][]).map(([v, n]) => ({
      rotulo: n, marcado: v === projecao, acao: () => { projecao = v; g.espessura(espessuraMm, projecao); } })),
  ], 0, 0, tr("Espessura e projeção"), bEspessura);
  bObliquo.onclick = () => g.obliquoPorDoisPontos();
  bGirar.onclick = () => {
    girando = !girando;
    g.girar(girando);
    bGirar.setAttribute("aria-pressed", String(girando));
    bGirar.classList.toggle("ligado", girando);
  };
  bInverter.onclick = () => g.inverter();
  bRestaurar.onclick = () => g.restaurar();
  let relogio = 0;
  let ativasAntes = -1;
  listaIA.aoMudar = (ativas, total) => {
    if (ativasAntes >= 0 && ativas !== ativasAntes) void abaIA.carregar();
    ativasAntes = ativas;
    bTarefasIA.style.display = total ? "" : "none";
    bTarefasIA.textContent = ativas ? `${tr("IA")} (${ativas} ${tr("andando")})` : tr("IA");
    bTarefasIA.classList.toggle("andando", ativas > 0);
  };
  listaIA.aoTerminar = async (t) => {
    // 0.100.15: tudo aparece na mesma sessão — as séries novas na tira, a SEG no menu (e já mostrada, se nenhuma
    // estava), os nomes da coluna e dos linfonodos no overlay e o selo IA
    const segsNovas = await novasSeries();
    void ov.carregar();
    void abaIA.achados.carregar();          // 0.100.16: achados novos para revisar
    marcarIA();
    const pintar = segsNovas.find((x) => !/Níveis /.test(API.texto(x, "0008103E")));   // a coluna e os linfonodos são nomes
    if (pintar && !segEscolhida) await escolherSeg(API.texto(pintar, "0020000E"));
    if (abaAtual !== "Medidas") atualizarAba();
    aviso.replaceChildren(`${tr(t.ferramenta)}: ${tr("pronto")}${t.mensagem ? ` — ${t.mensagem}` : ""}. ${tr("O resultado já está neste exame.")}`);
  };
  if (abaIAVisivel) void listaIA.atualizar();
  const abrirAbaIA = () => {
    if (lateral.hidden) ajustarPaineis(!tira.hidden, true);
    mostrarAba("IA");
    void listaIA.atualizar();
  };
  bTarefasIA.onclick = abrirAbaIA;
  bIA.onclick = abrirAbaIA;
  listaEnvios.aoMudar = (ativos, total) => {
    bEnvios.style.display = total ? "" : "none";
    bEnvios.textContent = ativos ? `${tr("Envios")} (${ativos} ${tr("andando")})` : tr("Envios");
    bEnvios.classList.toggle("andando", ativos > 0);
  };
  if (podeEnviar) void listaEnvios.atualizar();
  bEnvios.onclick = () => { void listaEnvios.atualizar(); abrirPainel(listaEnvios.raiz, bEnvios, tr("Envios")); };
  const abrirEnvio = async () => {
    const q = g.quadros[g.ativo];
    const real = q?.serie && !q.serie.series.startsWith("ipe") ? q.serie.series : null;
    const id = (g.viewport() as unknown as { getCurrentImageId?: () => string } | null)?.getCurrentImageId?.() || "";
    const m = /\/instances\/([^/]+)\/frames\//.exec(id);
    const lista = series.filter((x) => API.texto(x, "0020000E")).map((x) => ({
      uid: API.texto(x, "0020000E"),
      rotulo: `${API.texto(x, "00200011") || "–"} · ${API.texto(x, "00080060")} · ${API.texto(x, "0008103E") || tr("sem descrição")}`,
    }));
    for (const x of segs) lista.push({ uid: API.texto(x, "0020000E"), rotulo: `${API.texto(x, "00200011") || "–"} · SEG · ${API.texto(x, "0008103E")}` });
    const painel = await painelEnvio(study, lista, real, real && m ? decodeURIComponent(m[1]) : null, listaEnvios,
      () => fecharMenus());
    abrirPainel(painel, bEnviar, tr("Enviar a um destino DICOM"));
  };
  bEnviar.onclick = () => {
    if (!podeLink) { void abrirEnvio(); return; }
    if (!podeEnviar) { void abrirLink(); return; }
    abrirMenu([
      { rotulo: tr("Enviar a um destino DICOM…"), acao: () => void abrirEnvio() },
      { rotulo: tr("Link do exame (sem senha)…"), acao: () => void abrirLink() },
    ], 0, 0, tr("Enviar ou criar link do exame"), bEnviar);
  };
  bCarga.onclick = () => {
    painelCarga.hidden = !painelCarga.hidden;
    bCarga.setAttribute("aria-pressed", String(!painelCarga.hidden));
    bCarga.classList.toggle("ligado", !painelCarga.hidden);
    window.clearInterval(relogio);
    if (!painelCarga.hidden) {
      const mostrar = () => {
        if (cronometro !== cron) return window.clearInterval(relogio);
        painelCarga.textContent = cron.texto(tr);
      };
      mostrar();
      relogio = window.setInterval(mostrar, 1000);
    }
  };

  // PET/CT
  let cor = COR_PADRAO;
  let opac = 0.5;
  let topo = SUV_PADRAO;
  g.aoMudarSuv = () => {
    const q = g.quadros.find((x) => x.sobre) ?? g.quadros.find((x) => x.serie?.modalidade === "PT");
    if (q) topo = q.suvMax;
    if (abaAtual === "PET") atualizarAba();
  };
  let segEscolhida = "";
  // 0.99.98 (W6): o laudo no navegador, ao lado das imagens
  const abrirLaudo = async (): Promise<PainelLaudo> => {
    if (painelLaudo) return painelLaudo;
    const p = new PainelLaudo(study, () => {
      if (painelLaudo === p) painelLaudo = null;
      bLaudo.setAttribute("aria-pressed", "false");
      bLaudo.classList.remove("ligado");
      requestAnimationFrame(() => grade?.redimensionar());
    });
    painelLaudo = p;
    // o laudo ocupa o lugar do painel de ferramentas (que volta pelo trilho, se ele quiser)
    if (!lateral.hidden) ajustarPaineis(!tira.hidden, false);
    lateral.after(p.raiz);
    bLaudo.setAttribute("aria-pressed", "true");
    bLaudo.classList.add("ligado");
    requestAnimationFrame(() => grade?.redimensionar());
    await p.abrir();
    return p;
  };
  const abrirDensidade = (depois: (() => void) | null = null) => {
    const p = new PainelDensidade(study, async (cat, frase) => (await abrirLaudo()).porComposicao(cat, frase));
    p.aoConfirmar = depois;
    abrirPainel(p.raiz, bDens, tr("Densidade mamária"));
    void p.abrir();
  };
  bDens.onclick = () => abrirDensidade();
  // 0.100.57: medidas na chegada e ainda não confirmadas — ao abrir a mamografia, pede a confirmação (a densidade e,
  // confirmada ela, as calcificações)
  const confirmarMamaPendente = async () => {
    if (caso || !config?.usuario.perms?.includes("report") || bDens.style.display === "none") return;
    try {
      const q = `?study=${encodeURIComponent(study)}`;
      type R = { medida: { estado?: string; nyu?: string; aviso?: string; imagens?: unknown[] } | null };
      const ler = async (u: string) => { const r = await API.pedir(u); return r.ok ? (await r.json()) as R : null; };
      const [d, c] = await Promise.all([ler(`${location.origin}/api/web/densidade${q}`), ler(`${location.origin}/api/web/calcvasc${q}`)]);
      if (grade !== g) return;
      const dP = !!d?.medida && d.medida.estado === "auto" && !!d.medida.nyu;
      const cP = !!c?.medida && c.medida.estado === "auto" && !c.medida.aviso && !!c.medida.imagens?.length;
      if (dP) abrirDensidade(cP ? () => setTimeout(() => { if (grade === g) bVasos.click(); }, 1200) : null);
      else if (cP) bVasos.click();
    } catch { /* servidor antigo: nada */ }
  };
  setTimeout(() => void confirmarMamaPendente(), 1500);
  bVasos.onclick = () => {
    const p = new PainelCalcVascular(study, async (frase) => (await abrirLaudo()).inserirTexto(frase));
    abrirPainel(p.raiz, bVasos, tr("Calcificações vasculares"), "calcvasc");
    void p.abrir();
  };
  // a imagem do quadro ativo, para ligar uma marca do esquema a ela (reconstruções não valem)
  const imagemAberta = () => {
    const q = g.quadros[g.ativo];
    const serie = q?.serie && !q.serie.series.startsWith("ipe") ? q.serie.series : "";
    const id = (g.viewport() as unknown as { getCurrentImageId?: () => string } | null)?.getCurrentImageId?.() || "";
    const m = /\/instances\/([^/]+)\/frames\/(\d+)/.exec(id);
    return serie && m ? { series_uid: serie, sop_uid: decodeURIComponent(m[1]), frame: Math.max(0, Number(m[2]) - 1) } : null;
  };
  bEsquema.onclick = () => {
    void abrirEsquemasDoExame(study, imagemAberta, atualizarTira)
      .then(() => { painelLaudo?.atualizarEsquemas(); atualizarTira(); });
  };
  bPirads.onclick = () => {
    void abrirPirads(study, imagemAberta, async (texto) => (await abrirLaudo()).inserirTexto(texto));
  };
  bLaudo.onclick = async () => {
    if (painelLaudo) {
      await painelLaudo.fechar();
      return;
    }
    await abrirLaudo();
  };
  // 0.99.98 (W5): dinâmica da mama — mapas calculados no navegador e curvas das ROIs
  const fecharDin = () => {
    din?.encerrar();
    din = null;
    bDin.setAttribute("aria-pressed", "false");
    bDin.classList.remove("ligado");
  };
  // 0.100.58: as séries do exame (para pôr num quadro da dinâmica) e a escolha das séries que entram na conta
  const seriesParaDin = series.map((x) => ({ uid: API.texto(x, "0020000E"),
    rotulo: [API.texto(x, "00200011") ? `Se ${API.texto(x, "00200011")}` : "", API.texto(x, "0008103E")].filter(Boolean).join(" · ") }));
  const escolherSeriesDin = (dd: Dinamica) => {
    const caixa = escolhaDeSeries(dd, (uids) => { fecharMenus(); void abrirDin(uids); });
    abrirPainel(caixa, bDin, tr("Séries da dinâmica"));
  };
  const abrirDin = async (escolhidas: string[] | null = null) => {
    if (din) fecharDin();
    mg?.encerrar();
    mg = null;
    aviso.textContent = tr("Procurando as fases da dinâmica…");
    const dd = await dinamicaDoExame(study, escolhidas || []).catch(() => null);
    if (!dd || dd.motivo) {
      aviso.textContent = dd?.motivo ? `${tr("Dinâmica:")} ${tr(dd.motivo)}` : tr("Não foi possível falar com o servidor.");
      // sem as fases (ou as escolhidas não servem): o médico marca as séries
      if (dd?.candidatas?.length) escolherSeriesDin(dd);
      if (escolhidas) montar(...inicial);
      return;
    }
    guardarTabelas(config?.tabelas_cores);
    const modo = new ModoDinamica(g, dd, { study, aviso: (m) => { aviso.textContent = m; },
      aoSair: () => { fecharDin(); montar(...inicial); }, series: seriesParaDin, pegar: (uid) => pegar(uid).catch(() => null),
      reabrir: (uids) => void abrirDin(uids) });
    din = modo;
    aviso.textContent = tr("Calculando os mapas…");
    area.prepend(modo.barra);
    area.append(modo.painel);
    if (!(await modo.abrir())) {
      fecharDin();
      aviso.textContent = tr("Não consegui ler as fases da dinâmica.");
      return;
    }
    aviso.textContent = "";
    modo.ouvir(aoMudarMedidas(() => void modo.atualizarCurvas()));
    bDin.setAttribute("aria-pressed", "true");
    bDin.classList.add("ligado");
  };
  bDin.onclick = async () => {
    if (din) {
      fecharDin();
      montar(...inicial);
      return;
    }
    await abrirDin();
  };
  bPet.onclick = async () => {
    const maior = (mod: string) => series.filter((x) => API.texto(x, "00080060") === mod)
      .sort((a, b) => Number(API.texto(b, "00201209") || 0) - Number(API.texto(a, "00201209") || 0))[0];
    const ativa = g.quadros[g.ativo]?.serie;
    const ptUid = ativa?.modalidade === "PT" ? ativa.series : (maior("PT") ? API.texto(maior("PT"), "0020000E") : "");
    const ctUid = maior("CT") ? API.texto(maior("CT"), "0020000E") : "";
    if (!ptUid || !ctUid) {
      aviso.textContent = tr("O PET/CT pede uma série de PET e uma de TC no exame.");
      return;
    }
    aviso.textContent = tr("Carregando…");
    const [tc, pet] = await Promise.all([pegar(ctUid), pegar(ptUid)]);
    aviso.textContent = "";
    if (!tc || !pet) return;
    if (!pet.suv) aviso.textContent = `${tr("Sem SUV:")} ${pet.suvMotivo || "?"}.`;
    if (g.abrirPETCT(tc, pet, lerPreferencia("arranjoPet", ARRANJO_PET_PADRAO))) {
      g.fusao({ cor, opacidade: opac, suvMax: topo });
      if (lateral.hidden) ajustarPaineis(!tira.hidden, true);
      mostrarAba("PET");
    }
  };
  const escolherSeg = async (uid: string) => {
    segEscolhida = uid;
    void ov.usarSeg(uid);
    aviso.textContent = uid ? tr("Carregando…") : "";
    const r = await g.mostrarSegDaSerie(study, uid || null, pegar);
    if (r) aviso.textContent = `${r.descricao}: ${r.segmentos.map((x) => x.nome).join(", ")}`;
    else if (uid) segEscolhida = "";
    if (abaAtual === "PET") atualizarAba();
  };
  const nomeSeg = (x: API.DicomJson) => `${API.texto(x, "00200011")} · ${API.texto(x, "0008103E") || "SEG"}`;
  bSeg.onclick = () => abrirMenu([
    { rotulo: tr("Sem segmentação"), marcado: !segEscolhida, acao: () => void escolherSeg("") },
    ...segs.map((x) => ({ rotulo: nomeSeg(x), marcado: segEscolhida === API.texto(x, "0020000E"),
      acao: () => void escolherSeg(API.texto(x, "0020000E")) })),
  ], 0, 0, tr("Segmentação (SEG)"), bSeg);
  // 0.100.112: como no Ipê de mesa, a segmentação da IA já aparece ao abrir o exame (a mais recente; os níveis da
  // coluna e dos linfonodos são nomes, vêm pelo overlay). Não aparece se o médico ocultou o CAD/IA ou as SEG.
  void ovPronto.then(() => {
    if (segEscolhida || !ov.iaOn || ov.ocultos.has("SEG")) return;
    const auto = [...segs].reverse().find((x) => !/Níveis /.test(API.texto(x, "0008103E")));
    if (auto) void escolherSeg(API.texto(auto, "0020000E"));
  });

  // ---------------------------------------------------------------- abas da direita
  let abaAtual: Aba = lerPreferencia<Aba>("aba", "Medidas");
  if (!ABAS.includes(abaAtual) || (abaAtual === "Filme" && !config?.usuario.perms?.includes("print"))
    || (abaAtual === "IA" && !abaIAVisivel) || (abaAtual === "Caso" && !caso)) abaAtual = "Medidas";
  if (caso) abaAtual = "Caso";             // 0.100.56: o caso abre na aba do caso (história e resultado)
  // 0.100.12: a aba IA — todas as ferramentas de CAD/IA, a escolhida roda para o exame aberto
  const serieDoQuadro = () => {
    const q = g.quadros[g.ativo];
    const real = q?.serie && !q.serie.series.startsWith("ipe") ? q.serie : null;
    return real ? { uid: real.series, rotulo: `${real.numero || "–"} · ${real.modalidade} · ${real.descricao}` } : null;
  };
  const abaIA = new AbaIA(study, listaIA, serieDoQuadro, podeIA);
  // 0.100.16: revisar os achados de IA — ir até o achado e mandar os revisados ao laudo
  abaIA.achados.irAte = async (a) => {
    if (!a.posicao) return;
    let i = g.quadros.findIndex((q) => q.tipo === "pilha" && q.serie?.series === a.series_uid);
    if (i < 0 && a.series_uid && barras.has(a.series_uid)) {
      i = g.ativo;
      await mostrarNoAtivo(a.series_uid, i);
    }
    if (i >= 0) g.ativar(i);
    const p = a.posicao as [number, number, number];
    g.irAoPontoNasPilhas(p as unknown as Parameters<typeof g.irAoPontoNasPilhas>[0]);
    g.irAoPonto(p);
    g.marcarPonto(p);
  };
  abaIA.achados.mandarAoLaudo = async (texto) => {
    const p = await abrirLaudo();
    p.atualizarIa(texto);
    return p.inserirTexto(texto) ? tr("Os achados revisados foram para o laudo.")
      : `${tr("Não deu para escrever no laudo")}: ${p.motivoSemEscrever() || tr("abra um laudo em rascunho")}.`;
  };
  // 0.100.11: o filme (a aba Filme), montado com os quadros e impresso pelo servidor
  let painelFilme: PainelFilme | null = null;
  const filme = () => {
    painelFilme ??= new PainelFilme(study, g, (uid) => pegar(uid), `${nomePac.replace(/\^/g, " ").trim()} — ${API.texto(estudo, "00081030")}`.trim());
    return painelFilme;
  };
  const secao = (t: string) => el("div", { class: "titulo-painel" }, tr(t));
  const secaoPronta = (t: string) => el("div", { class: "titulo-painel" }, t); // já traduzida
  const imagemAtual = (): string => {
    const vp = g.viewport() as unknown as { getCurrentImageId?: () => string } | null;
    try { return vp?.getCurrentImageId?.() || ""; } catch { return ""; }
  };
  const irParaMedida = async (m: ResumoMedida) => {
    const p = partesDoImageId(m.imageId);
    if (!p) return;
    let i = g.quadros.findIndex((q) => q.tipo === "pilha" && q.serie?.series === p.series);
    if (i < 0) {
      i = g.ativo;
      await mostrarNoAtivo(p.series, i);
    }
    g.ativar(i);
    const q = g.quadros[i];
    const k = q?.serie?.imageIds.indexOf(m.imageId) ?? -1;
    const vp = g.viewport(i) as unknown as { setImageIdIndex?: (n: number) => Promise<unknown> } | null;
    if (k >= 0) await vp?.setImageIdIndex?.(k);
    csTools.annotation.selection.setAnnotationSelected(m.uid, true, false);
  };
  const conteudoAba: Record<Aba, () => Node[]> = {
    Caso: () => (painelCaso ? [painelCaso.raiz] : []),
    Filme: () => [filme().raiz],
    IA: () => { abaIA.mostrar(); return [abaIA.raiz]; },
    Imagem: () => {
      const s = g.quadros[g.ativo]?.serie;
      const lista = janelasProntas(s?.modalidade || "");
      const jan = el("div", { class: "lista-botoes" },
        ...lista.map(([n, w, l]) => el("button", { type: "button", class: "linha", onclick: () => g.janela(Number(w), Number(l)) },
          el("span", {}, String(n)), el("small", {}, `${w} / ${l}`))),
        el("button", { type: "button", class: "linha", onclick: () => g.janelaDoArquivo() }, el("span", {}, tr("Do arquivo")), el("small", {}, "")));
      const acoes = (itens: [string, string, () => void][]) => el("div", { class: "acoes" },
        ...itens.map(([r, ic, fn]) => { const b = botaoIcone(r, ic); b.onclick = fn; return b; }));
      return [
        secaoPronta(`${tr("Janelas prontas")}${s ? ` · ${s.modalidade}` : ""}`), jan,
        secao("Imagem"), acoes([["Inverter", IC.inverter, () => g.inverter()], ["Restaurar", IC.restaurar, () => g.restaurar()],
          ["Girar 90° à direita", IC.girar90, () => g.rodar(90)], ["Girar 90° à esquerda", "M20 12a8 8 0 0 0-14-5.3M6 3v4h4", () => g.rodar(-90)],
          ["Espelhar na horizontal", IC.espelhar, () => g.espelhar("h")], ["Espelhar na vertical", "M3 12h18M7 8l5-5 5 5M7 16l5 5 5-5", () => g.espelhar("v")]]),
        secao("Zoom"), el("div", { class: "acoes texto" },
          el("button", { type: "button", onclick: () => g.zoom("ajustar") }, tr("Ajustar")),
          el("button", { type: "button", onclick: () => g.zoom("1:1") }, "1:1"),
          el("button", { type: "button", onclick: () => g.zoom("2x") }, "2×")),
      ];
    },
    Medidas: () => {
      const ms = listarMedidas();
      const sel = new Set(csTools.annotation.selection.getAnnotationsSelected());
      const itens = ms.map((m) => {
        const p = partesDoImageId(m.imageId);
        const q = g.quadros.find((x) => x.serie?.series === p?.series)?.serie;
        const n = q ? q.imageIds.indexOf(m.imageId) + 1 : 0;
        const linha = el("div", { class: `medida${sel.has(m.uid) ? " sel" : ""}` });
        const ir = el("button", { type: "button", class: "ir", title: tr("Mostrar na imagem") },
          el("span", { class: "nome" }, m.nome, el("small", {}, n ? `Im ${n}` : "")),
          el("span", { class: "valor" }, m.linhas.join("\n") || "—"),
          ...(m.autor ? [el("small", {}, m.autor)] : []));
        ir.onclick = () => void irParaMedida(m);
        const cp = botaoIcone("Copiar valor", IC.copiar);
        cp.onclick = async () => { aviso.textContent = (await copiarValor(m.uid)) ? tr("Valor copiado.") : tr("Não deu para copiar."); };
        const ap = botaoIcone("Apagar esta medida", IC.lixo, { class: "ic perigo" });
        ap.onclick = () => apagarMedida(m.uid);
        linha.append(ir, el("div", { class: "acoes-medida" }, cp, ap));
        return linha;
      });
      return [secaoPronta(`${ms.length} ${ms.length === 1 ? tr("medida") : tr("medidas")}`),
        ...(itens.length ? itens : [el("div", { class: "dica" }, tr("Nenhuma medida ainda. Escolha uma ferramenta de medida e desenhe na imagem."))])];
    },
    DICOM: () => {
      const id = imagemAtual();
      const m = META.get(id);
      if (!m) return [el("div", { class: "dica" }, tr("Nenhuma imagem no quadro ativo."))];
      const filtro = el("input", { type: "search", placeholder: tr("Filtrar"), "aria-label": tr("Filtrar tags") }) as HTMLInputElement;
      const corpo = el("tbody");
      const linhas = Object.keys(m).sort().map((tag) => {
        const v = m[tag];
        const val = v.Value !== undefined ? (v.Value as unknown[]).map((x) => (typeof x === "object" ? (x && "Alphabetic" in (x as object) ? (x as { Alphabetic: string }).Alphabetic : "…") : String(x))).join("\\") : (v.BulkDataURI ? tr("(dados)") : "");
        const nome = NOMES_TAGS[tag] || "";
        const tr_ = el("tr", {}, el("td", { class: "tag" }, `${tag.slice(0, 4)},${tag.slice(4)}`), el("td", {}, nome),
          el("td", { class: "vr" }, String(v.vr || "")), el("td", { class: "val" }, val.length > 120 ? `${val.slice(0, 120)}…` : val));
        corpo.append(tr_);
        return { tr_, texto: `${tag} ${nome} ${val}`.toLowerCase() };
      });
      filtro.oninput = () => {
        const t = filtro.value.toLowerCase();
        for (const l of linhas) l.tr_.hidden = !!t && !l.texto.includes(t);
      };
      return [filtro, el("table", { class: "tags" }, corpo)];
    },
    PET: () => {
      const pets = g.quadros.map((q) => q.sobre ?? (q.serie?.modalidade === "PT" ? q.serie : null)).filter(Boolean);
      const pet = pets[0];
      const cores = el("select", { title: tr("Cor da fusão") },
        ...(config?.tabelas_cores ? Object.entries(config.tabelas_cores) : []).map(([k, t]) =>
          el("option", { value: k, selected: k === cor }, tr(t.nome)))) as HTMLSelectElement;
      cores.onchange = () => { cor = cores.value; g.fusao({ cor }); };
      const op = el("select", { title: tr("Opacidade da fusão") },
        ...[20, 35, 50, 65, 80, 100].map((n) => el("option", { value: n / 100, selected: Math.round(opac * 100) === n }, `${n}%`))) as HTMLSelectElement;
      op.onchange = () => { opac = Number(op.value); g.fusao({ opacidade: opac }); };
      const topos = [...new Set([3, 5, 6, 8, 10, 15, 20, topo])].sort((a, b) => a - b);
      const tp = el("select", { title: tr("Topo da janela de SUV") },
        ...topos.map((n) => el("option", { value: n, selected: n === topo }, `SUV ${n.toLocaleString("en-US", { useGrouping: false, maximumFractionDigits: 2 })}`))) as HTMLSelectElement;
      tp.onchange = () => { topo = Number(tp.value); g.fusao({ suvMax: topo }); };
      const sg = el("select", { title: tr("Segmentação (SEG)") }, el("option", { value: "" }, tr("Sem segmentação")),
        ...segs.map((x) => el("option", { value: API.texto(x, "0020000E"), selected: segEscolhida === API.texto(x, "0020000E") }, nomeSeg(x)))) as HTMLSelectElement;
      if (!segs.length) sg.disabled = true;
      sg.onchange = () => void escolherSeg(sg.value);
      const abrir = el("button", { type: "button", class: "primario", onclick: () => bPet.click() }, tr("Abrir PET/CT"));
      // 0.100.2: o arranjo da leitura — a grade e o que cada quadro mostra, lembrado para o próximo PET/CT
      const arranjo: Node[] = [];
      if (g.petct && pets.length) {
        const atual = g.arranjoPet();
        const salvar = (l: number, c: number, qs: ConteudoPet[]) => {
          gravarPreferencia("arranjoPet", { l, c, quadros: qs });
          g.montarPetct(l, c, qs);
          atualizarAba();
        };
        const grades: [number, number][] = [[1, 1], [1, 2], [1, 3], [2, 2], [2, 3], [1, 4]];
        const sl = el("select", { "aria-label": tr("Grade do PET/CT") },
          ...grades.map(([l, c]) => el("option", { value: `${l}x${c}`, selected: g.linhas === l && g.colunas === c }, `${l} × ${c}`))) as HTMLSelectElement;
        sl.onchange = () => {
          const [l, c] = sl.value.split("x").map(Number);
          const qs = Array.from({ length: l * c }, (_, i) => atual[i] ?? ARRANJO_PET_PADRAO.quadros[i % 3]);
          salvar(l, c, qs);
        };
        const VISTAS: [VistaPet, string][] = [["fusao", "TC + PET"], ["tc", "TC"], ["pet", "PET"], ["mip", "MIP do PET (3D)"]];
        const PLANOS: [string, string][] = [["AXIAL", "Axial"], ["CORONAL", "Coronal"], ["SAGITTAL", "Sagital"]];
        const linhasQ = atual.map((cp, i) => {
          const sv = el("select", { "aria-label": `${tr("Quadro")} ${i + 1}` },
            ...VISTAS.map(([v, n]) => el("option", { value: v, selected: v === cp.v }, tr(n)))) as HTMLSelectElement;
          const sp = el("select", { "aria-label": `${tr("Plano do quadro")} ${i + 1}` },
            ...PLANOS.map(([v, n]) => el("option", { value: v, selected: v === cp.plano }, tr(n)))) as HTMLSelectElement;
          sp.disabled = cp.v === "mip";
          const mudar = () => {
            const qs = atual.slice();
            qs[i] = { v: sv.value as VistaPet, plano: sp.value as ConteudoPet["plano"] };
            salvar(g.linhas, g.colunas, qs);
          };
          sv.onchange = mudar;
          sp.onchange = mudar;
          return el("div", { class: "linha-arranjo" }, el("span", {}, `${i + 1}`), sv, sp);
        });
        const padrao = el("button", { type: "button", onclick: () => salvar(ARRANJO_PET_PADRAO.l, ARRANJO_PET_PADRAO.c, ARRANJO_PET_PADRAO.quadros) },
          tr("Arranjo padrão"));
        arranjo.push(secao("Arranjo do PET/CT"), sl, ...linhasQ, padrao,
          el("div", { class: "dica" }, tr("Janela do PET: arraste no quadro (para cima e para baixo, o topo; para os lados, o piso). Na fusão, Shift + arrasto ajusta a TC.")));
      }
      return [
        ...arranjo,
        secaoPronta("SUV"), el("div", { class: "dica" }, pet ? (pet.suv ? `${tr("Pelo peso")} · ${tr("fator")} ${pet.suv.toExponential(3)}` : `${tr("Sem SUV:")} ${pet.suvMotivo || "?"}`) : tr("Nenhum PET nos quadros.")),
        abrir,
        secao("Cor da fusão"), cores, secao("Opacidade"), op, secao("Topo da janela de SUV"), tp,
        secao("Segmentações do exame"), sg,
        el("div", { class: "dica" }, `${tr("SUV máximo perto do cursor")}: ${tr("escolha a ferramenta e clique perto da lesão.")}`),
      ];
    },
  };
  function mostrarAba(a: Aba): void {
    abaAtual = a;
    gravarPreferencia("aba", a);
    for (const [k, b] of botoesAba) {
      b.setAttribute("aria-selected", String(k === a));
      b.classList.toggle("sel", k === a);
    }
    atualizarAba();
  }
  function atualizarAba(): void {
    if (lateral.hidden) return;
    const foco = document.activeElement;
    const dentro = corpoAba.contains(foco);
    corpoAba.replaceChildren(...conteudoAba[abaAtual]());
    if (dentro) (corpoAba.querySelector("input, select") as HTMLElement | null)?.focus();
  }
  const pararMedidas = aoMudarMedidas(() => { if (abaAtual === "Medidas") atualizarAba(); });
  g.aoMudar = () => { if (abaAtual !== "Medidas") atualizarAba(); mg?.quadroAtivo(); };
  const antesDeSair = grade.encerrar.bind(grade);
  grade.encerrar = () => { pararMedidas(); antesDeSair(); };
  const quandoRolar = () => { if (abaAtual === "DICOM") atualizarAba(); };
  let rolarT = 0;
  telas.addEventListener("wheel", () => { window.clearTimeout(rolarT); rolarT = window.setTimeout(quandoRolar, 250); }, { passive: true });

  // ---------------------------------------------------------------- menu do botão direito
  g.aoMenu = (i, x, y, elTela) => {
    g.ativar(i);
    const q = g.quadros[i];
    const uid = medidaNoPonto(elTela, x, y);
    const m = uid ? medidaPorUid(uid) : null;
    const imageId = imagemAtual();
    const bs = botoes();
    const itens: ItemMenu[] = [];
    itens.push(...(q ? ex.itensDoMenu(q, x, y) : []));
    // 0.100.178: compartilhar ao vivo
    if (vivo && !(vivo as unknown as { encerrada: boolean }).encerrada) {
      itens.push({ rotulo: vivo.souDono ? tr("Encerrar a sessão ao vivo") : tr("Sair da sessão ao vivo"), icone: IC.aovivo,
        acao: () => { vivo?.sair(); vivo = null; } }, { separador: true });
    } else {
      itens.push({ rotulo: tr("Compartilhar ao vivo (os convidados seguem a sua tela)"), icone: IC.aovivo,
        acao: () => void compartilharAoVivo() }, { separador: true });
    }
    if (config?.usuario.perms?.includes("case_lists") && !API.linkExame() && !caso) {
      itens.push({ rotulo: tr("Adicionar à lista de casos"), sub: [
        ...listasDoMenu.map((l) => ({ rotulo: l.nome, acao: () => void adicionarALista(l.id, l.nome) })),
        { rotulo: tr("Nova lista…"), acao: () => void (async () => {
          const nome = prompt(tr("Nome da nova lista:"))?.trim();
          if (!nome) return;
          try {
            const r = await REU.criarLista(nome);
            listasDoMenu.push({ id: r.id, nome, tipo: "normal", n: 0, pai: null, descricao: "" });
            await adicionarALista(r.id, nome);
          } catch (e) { aviso.textContent = (e as Error).message; }
        })() },
      ] }, { separador: true });
    }
    if ([bs.esq, bs.meio, bs.dir].some((f) => f === "laser" || f === "traco" || f === "setatemp")) {
      itens.push({ rotulo: tr("Cor do laser, do traço e da seta"), sub: Object.keys(CORES).map((c) => ({
        rotulo: tr(NOMES_COR[c]), marcado: corAtual() === c, acao: () => mudarCor(c) })) }, { separador: true });
    }
    if (m) {
      itens.push({ titulo: `${m.nome}${m.linhas[0] ? ` · ${m.linhas[0]}` : ""}` });
      if (["ellipse", "rect", "polygon"].includes(m.kind)) {
        const alvos = (): AlvoRoi[] => g.quadros.flatMap((qq, k) => qq.tipo === "pilha" && qq.serie && k !== i
          ? [{ el: qq.el, ids: qq.serie.imageIds, rotulo: `Se ${qq.serie.numero}`,
            irPara: (n: number) => { const v = g.viewport(k) as unknown as { setImageIdIndex?: (n: number) => unknown }; void v?.setImageIdIndex?.(n); } }]
          : []);
        const contar = ([n, faltas]: [number | string[], string[]]) => {
          const feitos = Array.isArray(n) ? n.length : n;
          aviso.textContent = `${tr("ROI copiada em")} ${feitos} ${tr("quadro(s).")}${faltas.length ? ` ${tr("Sem cópia")} — ${faltas.slice(0, 3).join("; ")}` : ""}`;
        };
        itens.push({ rotulo: tr("Clonar esta ROI nos outros quadros (mesma posição no paciente)"), icone: IC.copiar,
          acao: () => contar(copiarRoi(m.uid, alvos(), { clonada_de: q?.serie ? `Se ${q.serie.numero}` : "" })) });
        if (propagacaoAtiva(m.uid)) itens.push({ rotulo: tr("Parar de propagar esta ROI"), acao: () => { pararPropagacao(); aviso.textContent = tr("ROI propagada: parou."); } });
        else itens.push({ rotulo: tr("Propagar esta ROI nos outros quadros (as cópias acompanham quando você mexe)"),
          acao: () => contar(propagarRoi(m.uid, alvos)) });
      }
      if (m.kind === "arrow") itens.push({ rotulo: tr("Editar texto da seta"), icone: IC.texto, acao: () => editarTexto(m.uid) });
      itens.push({ rotulo: tr("Copiar valor"), icone: IC.copiar, acao: async () => { aviso.textContent = (await copiarValor(m.uid)) ? tr("Valor copiado.") : tr("Não deu para copiar."); } });
      itens.push({ rotulo: tr("Apagar esta medida"), icone: IC.lixo, perigo: true, acao: () => apagarMedida(m.uid) });
      itens.push({ separador: true });
    }
    const lista = janelasProntas(q?.serie?.modalidade || "");
    itens.push({ rotulo: tr("Janela"), icone: IC.janela, sub: [
      ...lista.map(([n, w, l]) => ({ rotulo: String(n), dica: `${w} / ${l}`, acao: () => g.janela(Number(w), Number(l)) })),
      { separador: true },
      { rotulo: tr("Do arquivo"), acao: () => g.janelaDoArquivo() },
      { rotulo: tr("Inverter"), acao: () => g.inverter() },
    ] });
    itens.push({ rotulo: tr("Zoom"), icone: IC.zoom, sub: [
      { rotulo: tr("Ajustar à tela"), acao: () => g.zoom("ajustar") },
      { rotulo: "1:1", acao: () => g.zoom("1:1") }, { rotulo: "2×", acao: () => g.zoom("2x") },
    ] });
    itens.push({ rotulo: tr("Girar e espelhar"), icone: IC.girar90, sub: [
      { rotulo: tr("Girar 90° à direita"), acao: () => g.rodar(90) },
      { rotulo: tr("Girar 90° à esquerda"), acao: () => g.rodar(-90) },
      { rotulo: tr("Espelhar na horizontal"), acao: () => g.espelhar("h") },
      { rotulo: tr("Espelhar na vertical"), acao: () => g.espelhar("v") },
    ] });
    // 0.100.178: odontologia (TC/CBCT com cortes axiais): arcada, panorâmica, cortes, canal, implantes, ATM…
    if (q?.serie && !q.serie.semVolume && q.serie.modalidade === "CT") {
      const abrir = (serie: string, desc: string) => void abrirOdonto({ study: q.serie!.study, series: serie, descricao: desc,
        abrirSerie: (nova) => abrir(nova, tr("MAR do Ipê (NMAR)")) });
      itens.push({ rotulo: tr("Odontologia: arcada, panorâmica, cortes e implantes"), icone: IC.odonto,
        acao: () => abrir(q.serie!.series, `Se ${q.serie!.numero} ${q.serie!.descricao}`.trim()) });
    }
    if (q?.serie && !q.serie.semVolume) {
      itens.push({ rotulo: tr("Plano"), icone: IC.mpr, dica: q.tipo === "pilha" ? tr("Original") : q.tipo === "mip" ? "MIP" : "", sub: [
        { rotulo: tr("Original"), marcado: q.tipo === "pilha", acao: () => g.mudarPlano(i, null) },
        { rotulo: tr("Axial"), marcado: q.tipo === "plano" && q.plano === "AXIAL", acao: () => g.mudarPlano(i, "AXIAL") },
        { rotulo: tr("Coronal"), marcado: q.tipo === "plano" && q.plano === "CORONAL", acao: () => g.mudarPlano(i, "CORONAL") },
        { rotulo: tr("Sagital"), marcado: q.tipo === "plano" && q.plano === "SAGITTAL", acao: () => g.mudarPlano(i, "SAGITTAL") },
        { rotulo: "MIP", marcado: q.tipo === "mip", acao: () => g.mudarParaMip(i) },
      ] });
    }
    const subBotao = (k: keyof Botoes): ItemMenu => ({ rotulo: tr(k === "esq" ? "Botão esquerdo" : k === "meio" ? "Botão do meio" : "Botão direito"),
      dica: tr(NOMES_FERRAMENTAS[bs[k]]), sub: (Object.keys(NOMES_FERRAMENTAS) as Ferramenta[]).map((f) => ({
        rotulo: tr(NOMES_FERRAMENTAS[f]), icone: IC[f], marcado: bs[k] === f, acao: () => escolher(f, k) })) });
    itens.push({ rotulo: tr("Funções dos botões"), icone: IC.botoes, sub: [subBotao("esq"), subBotao("meio"), subBotao("dir")] });
    itens.push({ rotulo: tr("Série"), icone: IC.serie, dica: q?.serie ? `Se ${q.serie.numero}` : "", sub: series.map((s) => {
      const u = API.texto(s, "0020000E");
      return { rotulo: `${API.texto(s, "00200011")} · ${API.texto(s, "0008103E") || API.texto(s, "00080060")}`,
        marcado: q?.serie?.series === u, acao: () => void mostrarNoAtivo(u, i) };
    }) });
    itens.push({ rotulo: tr("Quadros e cine"), icone: IC.layout, sub: [
      ...LAYOUTS_PRONTOS.map(([l, c]) => ({ rotulo: `${l} × ${c}`, marcado: g.linhas === l && g.colunas === c, acao: () => montar(l, c) })),
      { separador: true },
      { rotulo: tocando ? tr("Parar o cine") : tr("Cine"), acao: () => cine(!tocando) },
    ] });
    itens.push({ separador: true });
    itens.push({ rotulo: tr("Apagar medidas da imagem"), icone: IC.lixo, desligado: !imageId, acao: () => {
      const n = apagarMedidasDaImagem(imageId);
      aviso.textContent = n ? `${n} ${tr("medidas apagadas.")}` : tr("Nenhuma medida nesta imagem.");
    } });
    itens.push({ rotulo: tr("Restaurar"), icone: IC.restaurar, acao: () => g.restaurar() });
    abrirMenu(itens, x, y, tr("Menu da imagem"));
  };

  // ---------------------------------------------------------------- começo
  const salvos = lerPreferencia<Partial<Botoes>>("botoes", {});
  const validos = (f: unknown): f is Ferramenta => typeof f === "string" && f in NOMES_FERRAMENTAS && f !== "suvmax" && f !== "linhas";
  // 0.100.18: no toque não há roda — sem escolha guardada, um dedo rola os cortes
  aplicarBotoes({ esq: validos(salvos.esq) ? salvos.esq : (toque() ? "rolar" : "janela"), meio: validos(salvos.meio) ? salvos.meio : "mover",
    dir: validos(salvos.dir) ? salvos.dir : "zoom" });
  atualizarMarcas();
  const inicial: [number, number] = confJanela?.layout && !celular() ? confJanela.layout
    : series.length >= 2 && !celular() ? [1, 2] : [1, 1];
  // 0.99.98 (W4): exame de mamografia abre no protocolo do Ipê (uma ou duas telas)
  marcarAbrir("tela");
  // 0.100.60: só a mamografia pergunta pelo protocolo (os outros exames não esperam essa ida ao servidor)
  const temMg = todas.some((x) => API.texto(x, "00080060") === "MG");
  const dadosMg = temMg ? await API.mamografia(study).catch(() => null) : null;
  if (grade !== g) return;
  marcarAbrir("protocolo");
  if (dadosMg) {
    const modo = new ModoMamografia(g, dadosMg, { study, tela, aviso: (m) => { aviso.textContent = m; },
      aoSair: () => { mg = null; montar(...inicial); } });
    mg = modo;
    area.prepend(modo.barra);
    void modo.aplicar();
    if (tela === 2) modo.anunciar(janela === 2);
  } else {
    montar(...inicial);
  }
  mostrarAba(abaAtual);
  // 0.100.178: convite da sessão ao vivo (#/aovivo/… ou link de convidado) — ou a sessão aberta neste exame
  {
    // a tela do exame às vezes é montada duas vezes ao chegar por um link: o convite só é usado pela que ficou
    const convite = naReuniao ? "" : conviteGuardado();
    if (naReuniao) {
      /* a reunião já cuida da sessão */
    } else if (convite) {
      window.setTimeout(() => {
        if (grade !== g || conviteGuardado() !== convite) return;
        esquecerConvite();
        void entrarNaSala(convite);
      }, 400);
    } else if (!caso) {
      void salasDoExame(study).then((ss) => {
        if (grade !== g || vivo || !ss.length) return;
        const s0 = ss[0];
        const entrar = el("button", { type: "button", onclick: () => {
          barraVivo.hidden = true; g.redimensionar();
          if (s0.lista) location.hash = `#/reuniao/${s0.sala}`;       // 0.100.179: reunião com este exame
          else void entrarNaSala(s0.sala);
        } }, tr("Entrar"));
        barraVivo.replaceChildren(el("span", { class: "aovivo-ponto" }, "●"),
          el("span", {}, s0.lista ? `${tr("Reunião ao vivo de")} ${s0.dono_nome} ${tr("com este exame")}.` : `${tr("Sessão ao vivo de")} ${s0.dono_nome} ${tr("neste exame")}.`), entrar,
          el("button", { type: "button", onclick: () => { barraVivo.hidden = true; requestAnimationFrame(() => g.redimensionar()); } }, tr("Agora não")));
        barraVivo.hidden = false;
        requestAnimationFrame(() => g.redimensionar());
      });
    }
  }
  // pré-carga: primeiro as séries que estão nos quadros, depois as outras, na ordem da tira
  void (async () => {
    await new Promise((r) => setTimeout(r, 300));
    const nosQuadros = new Set(g.quadros.map((q) => q.serie?.series).filter(Boolean) as string[]);
    const ordem = series.map((x) => API.texto(x, "0020000E"));
    ordem.sort((a, b) => Number(nosQuadros.has(b)) - Number(nosQuadros.has(a)));
    // 0.99.99: os metadados de todas as séries vêm juntos (três de cada vez), sem esperar uma acabar para pedir a
    // próxima; os quadros entram na fila na ordem da tira assim que a série chega
    let proxima = 0;
    const pedirMais = () => {
      while (proxima < ordem.length && proxima < feitas + 3) void pegar(ordem[proxima++]).catch(() => null);
    };
    let feitas = 0;
    pedirMais();
    for (const uid of ordem) {
      if (disp !== d) return;
      const s = await pegar(uid).catch(() => null);
      feitas++;
      pedirMais();
      if (s && disp === d) d.preCarregar(s.imageIds);
    }
    tudoPedido = true;
    if (disp === d) d.aoMudar?.();
  })();
}

// ------------------------------------------------------------------ 0.100.37: buscar no PACS pelo servidor
async function telaPacs(): Promise<void> {
  pararDisponiveis();
  grade?.encerrar();
  grade = null;
  const voltar = el("button", { type: "button", class: "link", onclick: () => { location.hash = "#/lista"; } },
    `← ${tr("Lista de exames")}`);
  const corpo = el("main", { class: "telalista" }, el("div", { class: "estado" }, tr("Carregando…")));
  app.replaceChildren(cabecalho(voltar), corpo, tarja());
  const tela = await montarTelaPacs((uid) => { location.hash = `#/exame/${uid}`; });
  if (location.hash === "#/pacs") corpo.replaceChildren(el("div", { class: "lista-esq" }, tela));
}

async function telaDaAbertura(p: Record<string, string>): Promise<void> {
  pararDisponiveis();
  grade?.encerrar();
  grade = null;
  document.title = `${tr("Abrir exame")} — ${tr("Ipê Web")}`;
  const voltar = el("button", { type: "button", class: "link", onclick: () => { location.hash = "#/lista"; } },
    `← ${tr("Lista de exames")}`);
  // abre no lugar do endereço de abertura: "voltar" no navegador não procura de novo
  const tela = telaAbrir(p, (uid) => { location.replace(`${location.pathname}${location.search}#/exame/${uid}`); });
  app.replaceChildren(cabecalho(voltar), el("main", { class: "telalista" }, el("div", { class: "lista-esq" }, tela)), tarja());
}

async function telaDasImpressoes(): Promise<void> {
  pararDisponiveis();
  grade?.encerrar();
  grade = null;
  document.title = `${tr("Impressões")} — ${tr("Ipê Web")}`;
  const voltar = el("button", { type: "button", class: "link", onclick: () => { location.hash = "#/lista"; } },
    `← ${tr("Lista de exames")}`);
  const corpo = el("main", { class: "telalista" }, el("div", { class: "estado" }, tr("Carregando…")));
  app.replaceChildren(cabecalho(voltar), corpo, tarja());
  try {
    const tela = await telaImpressoes((uid) => { location.hash = `#/exame/${uid}`; });
    if (location.hash === "#/impressoes") corpo.replaceChildren(el("div", { class: "lista-esq" }, tela));
  } catch (e) {
    corpo.replaceChildren(el("div", { class: "estado erro" }, (e as Error).message));
  }
}

async function telaDosCadastros(): Promise<void> {
  pararDisponiveis();
  grade?.encerrar();
  grade = null;
  document.title = `${tr("Cadastros")} — ${tr("Ipê Web")}`;
  const voltar = el("button", { type: "button", class: "link", onclick: () => { location.hash = "#/lista"; } },
    `← ${tr("Lista de exames")}`);
  const corpo = el("main", { class: "telalista" }, el("div", { class: "estado" }, tr("Carregando…")));
  app.replaceChildren(cabecalho(voltar), corpo, tarja());
  try {
    const tela = await telaCadastros();
    if (location.hash === "#/cadastros") corpo.replaceChildren(el("div", { class: "lista-esq" }, tela));
  } catch (e) {
    corpo.replaceChildren(el("div", { class: "estado erro" }, (e as Error).message));
  }
}

// ------------------------------------------------------------------ 0.100.179: listas de casos e reunião
function pararTelaDoExame(): void {
  pararDisponiveis();
  mg?.encerrar(); mg = null;
  din?.encerrar(); din = null;
  grade?.encerrar(); grade = null;
  painelCaso?.encerrar(); painelCaso = null;
  soltarArquivos = null;
}

function telaDasListas(): void {
  pararTelaDoExame();
  document.title = `${tr("Listas de casos")} — ${tr("Ipê Web")}`;
  const voltar = el("button", { type: "button", class: "link", onclick: () => { location.hash = "#/lista"; } }, `← ${tr("Lista de exames")}`);
  if (!config?.usuario.perms?.includes("case_lists")) {
    app.replaceChildren(cabecalho(voltar), el("div", { class: "estado" }, tr("Seu perfil não tem acesso às listas de casos.")));
    return;
  }
  REU.definirPodeConvidar(!!config?.usuario.perms?.includes("export"));
  app.replaceChildren(cabecalho(voltar), el("main", { class: "telalista" }, REU.telaListas(!!config?.usuario.perms?.includes("export"))), tarja());
}

function telaDaReuniao(sala: string): void {
  pararTelaDoExame();
  document.title = `${REU.atual()?.nome || tr("Reunião")} — ${tr("Ipê Web")}`;
  REU.definirPodeConvidar(!!config?.usuario.perms?.includes("export") && !API.linkExame());
  const voltar = API.linkExame() ? null : el("button", { type: "button", class: "link", onclick: () => { location.hash = "#/listas"; } }, `← ${tr("Listas de casos")}`);
  const tela = sala ? REU.telaEntrando(sala) : REU.telaReuniao();
  app.replaceChildren(cabecalho(...(voltar ? [voltar] : [])), tela);
}

async function telaDaGestao(): Promise<void> {
  pararDisponiveis();
  grade?.encerrar();
  grade = null;
  document.title = `${tr("Gestão DICOM")} — ${tr("Ipê Web")}`;
  const voltar = el("button", { type: "button", class: "link", onclick: () => { location.hash = "#/lista"; } },
    `← ${tr("Lista de exames")}`);
  const corpo = el("main", { class: "telalista" }, el("div", { class: "estado" }, tr("Carregando…")));
  app.replaceChildren(cabecalho(voltar), corpo, tarja());
  const tela = await telaGestao();
  if (location.hash === "#/gestao") corpo.replaceChildren(el("div", { class: "lista-esq" }, tela));
}

// ------------------------------------------------------------------ rotas
/** 0.100.108: o link de exame — troca o token por uma sessão presa ao exame e abre o visualizador. */
async function entrarPeloLink(t: string, destino = ""): Promise<void> {
  history.replaceState(null, "", `${location.pathname}${location.search}#/abrindo`);   // o token sai da barra
  app.replaceChildren(el("div", { class: "estado" }, tr("Abrindo o exame…")));
  try {
    const d = await API.entrarComLink(t);
    config = null;
    location.replace(`${location.pathname}${location.search}${destino || `#/exame/${d.study}`}`);
  } catch (e) {
    const entrar = el("button", { type: "button", onclick: () => { location.hash = "#/lista"; telaLogin(); } },
      tr("Entrar com usuário e senha"));
    app.replaceChildren(el("div", { class: "estado link-invalido" },
      el("p", {}, tr("Este link não abre mais o exame (vencido, revogado ou inválido). Peça um novo a quem o enviou.")),
      el("p", { class: "detalhe" }, (e as Error).message), entrar));
  }
}

function telaLinkEncerrado(): void {
  app.replaceChildren(el("div", { class: "estado link-invalido" },
    el("p", {}, tr("Você saiu do exame. Para ver de novo, abra o link outra vez."))));
}

function rota(): void {
  const ml = location.hash.match(/^#\/link\/([A-Za-z0-9_-]{20,})(?:\/(aovivo|reuniao)\/([A-Za-z0-9_-]{6,}))?$/);
  if (ml) {                                          // 0.100.178: convidado da sessão ao vivo; 0.100.179: da reunião
    if (ml[2] === "aovivo") guardarConvite(ml[3]);
    void entrarPeloLink(ml[1], ml[2] === "reuniao" ? `#/reuniao/${ml[3]}` : "");
    return;
  }
  if (location.hash === "#/fim" && !API.tokenAtual()) { telaLinkEncerrado(); return; }
  const so = API.linkExame();
  if (so && API.tokenAtual()) {                      // 0.100.108: com link, só o exame dele (e as janelas dele)
    const pode = [`#/exame/${so}`, `#/mg/${so}/2`];
    const dosEstudos = API.linkExames().some((u) => location.hash === `#/exame/${u}`);   // 0.100.179: a reunião
    if (location.hash === "#/fim") { telaLinkEncerrado(); return; }
    if (!pode.includes(location.hash) && !dosEstudos && !/^#\/reuniao(\/[A-Za-z0-9_-]{6,})?$/.test(location.hash) &&
        !new RegExp(`^#/exame/${so.replace(/\./g, "\\.")}/j[1-9]$|^#/espera/j[1-9]$`).test(location.hash)) {
      location.replace(`${location.pathname}${location.search}#/exame/${so}`);
      return;
    }
  }
  if (!API.tokenAtual()) {
    // a segunda tela da mamografia: o token vem da janela que a abriu
    if (/^#\/(mg\/[0-9.]+\/2|exame\/[0-9.]+\/j[1-9]|espera\/j[1-9])$/.test(location.hash) && window.opener) {
      app.replaceChildren(el("div", { class: "estado" }, tr("Abrindo a segunda tela…")));
      void pedirToken().then((ok) => { if (ok) void entrouNaSegunda(); else telaLogin(); });
      return;
    }
    telaLogin();
    return;
  }
  if (!config) { void retomar(); return; }
  if (CASO.emModoCaso()) {                            // 0.100.56: pacote de casos — a lista dos casos e cada caso
    const mc = location.hash.match(/^#\/caso\/(\d+)$/);
    const c = mc ? CASO.PACOTE!.casos.find((x) => x.n === Number(mc[1])) : null;
    if (c) { void telaExame(c.study); return; }
    telaDeCasos();
    return;
  }
  const h = location.hash || "#/lista";
  const mv = h.match(/^#\/aovivo\/([A-Za-z0-9_-]{6,})$/);       // 0.100.178: convite da sessão ao vivo
  if (mv) {
    void infoDaSala(mv[1]).then((i) => { guardarConvite(i.sala); location.replace(`${location.pathname}${location.search}#/exame/${i.study}`); })
      .catch((e) => { app.replaceChildren(el("div", { class: "estado link-invalido" }, el("p", {}, tr("A sessão ao vivo terminou ou não existe.")),
        el("p", { class: "detalhe" }, (e as Error).message), el("button", { type: "button", onclick: () => { location.hash = "#/lista"; } }, tr("Ir para a lista")))); });
    return;
  }
  const mr = h.match(/^#\/reuniao(?:\/([A-Za-z0-9_-]{6,}))?$/);   // 0.100.179: listas de casos e reunião
  if (mr) { telaDaReuniao(mr[1] || ""); return; }
  if (h === "#/listas") { telaDasListas(); return; }
  const pAbrir = parametrosAbrir(h);                 // 0.100.103: chamada externa (#/abrir?acesso=… ou ?id=…&data=…)
  if (pAbrir) { void telaDaAbertura(pAbrir); return; }
  const m = h.match(/^#\/exame\/([0-9.]+)(?:\/j([1-9]))?$/);
  const m2 = h.match(/^#\/mg\/([0-9.]+)\/2$/);
  // na mamografia, a 2ª janela de visualização é a segunda tela do protocolo (como no Ipê)
  if (m) void telaExame(m[1], m[2] === "2" ? 2 : 1, Number(m[2] || 0));
  else if (m2) void telaExame(m2[1], 2);
  else if (/^#\/espera\/j[1-9]$/.test(h)) telaEspera();
  else if (h === "#/pacs") void telaPacs();
  else if (h === "#/gestao") void telaDaGestao();
  else if (h === "#/impressoes") void telaDasImpressoes();
  else if (h === "#/cadastros") void telaDosCadastros();
  else void telaLista();
}

function telaDeCasos(): void {
  pararDisponiveis();
  mg?.encerrar(); mg = null;
  din?.encerrar(); din = null;
  grade?.encerrar(); grade = null;
  painelCaso?.encerrar(); painelCaso = null;
  soltarArquivos = null;
  document.title = `${CASO.PACOTE!.titulo} — ${tr("Ipê Web")}`;
  app.replaceChildren(CASO.telaCasos((c) => { location.hash = `#/caso/${c.n}`; }));
}

API.traduzirCom(tr);                                 // 0.100.179: o "Caso" da reunião anonimizada
window.addEventListener("hashchange", rota);
// 0.100.5: fechar a aba (ou recarregar) com um exame aberto pede confirmação; a 2ª tela da mamografia não pede
window.addEventListener("beforeunload", (e) => {
  if (API.tokenAtual() && /^#\/exame\/[0-9.]+$/.test(location.hash)) {      // (as janelas de visualização não pedem)
    e.preventDefault();
    e.returnValue = "";
  }
});
(window as unknown as Record<string, unknown>).__ipeIdioma = (l: string) => { setLang(l); rota(); }; // testes
window.addEventListener("resize", () => grade?.redimensionar());
// 0.100.56: aberto de um pacote de casos (casos/casos.json ao lado)? então sem login nem servidor
void CASO.detectarPacote().then((ok) => {
  if (ok) API.usarToken("caso");
  rota();
});
