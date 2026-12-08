// 0.100.179: listas de casos e modo reunião no Ipê Web.
//
// Pedido dele (08/12/2026): "quero ter acesso às listas no Ipê Web e um modo reunião. Com isso eu quero poder
// compartilhar a lista anonimizada. Se for o modo me seguindo eu posso voltar à lista e prosseguir e todos irão
// acompanhar; se for no modo livre, cada usuário pode abrir o exame que quiser da lista."
//
// - #/listas: as pastas e listas que o usuário vê, os casos de cada uma; abrir um exame, tirar da lista, criar lista.
// - #/reuniao: a tela dos casos da reunião (cartões); cada caso abre o visualizador com a barra da reunião em cima
//   (◀ ▶, Casos, História, Resposta, Encerrar). Anonimizada: nome e ID viram o nome do caso, sem data nem
//   nascimento (o servidor anonimiza para o convidado por link; o navegador, para quem entrou com login).
// - Reunião ao vivo: a sala (aovivo.ts) leva a lista. Modo "seguir": quem conduz volta à lista e abre o próximo
//   caso, e todos vão junto; modo "livre": cada um abre o caso que quiser.
import * as API from "./api";
import { type Anfitriao, AoVivo, type CasoReuniao, type Resposta, definirConviteDaReuniao } from "./aovivo";
import { tr } from "./i18n";

export interface NoLista { id: number; nome: string; tipo: string; n: number; pai: number | null; descricao: string }
export interface Reuniao {
  lista: number; nome: string; anon: boolean; casos: CasoReuniao[]; idx: number; respostas: Record<string, Resposta>;
}

const CHAVE = "ipe.web.reuniao";
let R: Reuniao | null = ler();
let vivo: AoVivo | null = null;
let redesenhar: (() => void) | null = null;          // a tela aberta (casos ou barra do caso) se redesenha
if (R?.anon) API.usarAnonimo(nomesDosCasos(R));

function ler(): Reuniao | null {
  try { return JSON.parse(sessionStorage.getItem(CHAVE) || "null") as Reuniao | null; } catch { return null; }
}
function gravar(): void {
  try {
    if (R) sessionStorage.setItem(CHAVE, JSON.stringify(R));
    else sessionStorage.removeItem(CHAVE);
  } catch { /* sem armazenamento */ }
}
function nomesDosCasos(r: Reuniao): Record<string, string> {
  return Object.fromEntries(r.casos.map((c) => [c.study, c.nome]));
}

function h<K extends keyof HTMLElementTagNameMap>(tag: K, props: Record<string, unknown> = {}, ...filhos: (Node | string | null | false)[]): HTMLElementTagNameMap[K] {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith("on") && typeof v === "function") (e as unknown as Record<string, unknown>)[k] = v;
    else if (k === "hidden") (e as HTMLElement).hidden = !!v;
    else e.setAttribute(k, String(v));
  }
  for (const f of filhos) if (f !== null && f !== false) e.append(f);
  return e;
}

const nn = (...xs: (Node | string | null | false)[]): (Node | string)[] => xs.filter((x): x is Node | string => x !== null && x !== false);

async function pedir<T>(acao: string, corpo?: unknown, q: Record<string, string> = {}): Promise<T> {
  const qs = Object.keys(q).length ? `?${new URLSearchParams(q)}` : "";
  const r = await API.pedir(`${location.origin}/api/web/listas/${acao}${qs}`, corpo === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error((j as { error?: string }).error || `${r.status}`);
  return j as T;
}

export const arvore = async () => (await pedir<{ listas: NoLista[] }>("arvore")).listas;
export const itens = (id: number, anon = false) =>
  pedir<{ lista: { id: number; nome: string; tipo: string; descricao: string }; casos: (CasoReuniao & { presente: boolean })[] }>(
    "itens", undefined, { id: String(id), ...(anon ? { anon: "1" } : {}) });
export const adicionar = (id: number, study: string) => pedir<{ ok: boolean; novo: boolean }>("adicionar", { id, study });
export const remover = (id: number, study: string) => pedir("remover", { id, study });
export const criarLista = (nome: string) => pedir<{ id: number }>("criar", { nome });

// ------------------------------------------------------------------ estado da reunião
export function ativa(): boolean { return !!R; }
export function atual(): Reuniao | null { return R; }
export function sessao(): AoVivo | null { return vivo && !vivo.terminou ? vivo : null; }
export function noCaso(study: string): number { return R ? R.casos.findIndex((c) => c.study === study) : -1; }

/** começa a reunião (só no navegador; "ao vivo" vem depois, se ele quiser) */
export async function comecar(lista: number, anon: boolean): Promise<void> {
  const r = await itens(lista, anon);
  const casos = r.casos.filter((c) => c.presente);
  if (!casos.length) throw new Error(tr("A lista não tem exames neste servidor."));
  R = { lista, nome: anon ? tr("Reunião") : r.lista.nome, anon, casos, idx: -1, respostas: {} };
  API.usarAnonimo(anon ? nomesDosCasos(R) : null);
  gravar();
}

/** abre a reunião ao vivo da lista (quem conduz) */
export async function aoVivo(host: Anfitriao, lista: number, anon: boolean, modo: "seguir" | "livre", podeConvidar: boolean): Promise<void> {
  definirConviteDaReuniao(podeConvidar);
  vivo = await AoVivo.criarReuniao(host, lista, anon, modo, R?.lista === lista ? R.idx : -1);
  ligar(vivo);
}

/** entra na reunião de outra pessoa (#/reuniao/<sala> ou o link de convidado) */
export async function entrar(host: Anfitriao, sala: string): Promise<void> {
  if (vivo && !vivo.terminou) { if (vivo.sala.sala === sala) return seguirQuemConduz(); vivo.sair(true); }
  definirConviteDaReuniao(false);
  vivo = await AoVivo.entrarReuniao(host, sala);
  ligar(vivo);
  seguirQuemConduz(true);
}

function ligar(v: AoVivo): void {
  copiarDaSala(v);
  v.aoMudarLista = () => {
    copiarDaSala(v);
    if (v.segue) seguirQuemConduz();
    redesenhar?.();
  };
  v.aoTerminar = () => {
    const eraDono = v.souDono;
    vivo = null;
    redesenhar?.();
    if (!eraDono) {                        // o convidado sai da reunião junto; quem conduz continua no navegador
      encerrar(false);
      if (API.linkExame()) location.hash = "#/fim";
      else location.hash = "#/listas";
    }
  };
}

function copiarDaSala(v: AoVivo): void {
  const L = v.reuniao;
  if (!L) return;
  R = { lista: L.id, nome: L.nome, anon: L.anon, casos: L.casos, idx: L.idx, respostas: L.respostas };
  API.usarAnonimo(L.anon ? nomesDosCasos(R) : null);
  gravar();
}

function seguirQuemConduz(forcar = false): void {
  if (!vivo || !R || (!forcar && !vivo.segue)) return;
  const st = vivo.sala.study;
  const alvo = st ? `#/exame/${st}` : "#/reuniao";
  if (location.hash !== alvo) location.hash = alvo;
}

/** abre um caso (idx) ou volta aos casos (-1); com a palavra no modo "seguir", todos vão junto */
export async function abrir(idx: number): Promise<void> {
  if (!R) return;
  idx = Math.max(-1, Math.min(R.casos.length - 1, idx));
  const v = sessao();
  if (v && v.comAPalavra && v.reuniao?.modo !== "livre") {
    try { await v.navegar(idx); } catch (e) { alert(String((e as Error).message)); return; }
  }
  R.idx = idx;
  gravar();
  location.hash = idx >= 0 ? `#/exame/${R.casos[idx].study}` : "#/reuniao";
}

export function encerrar(sairDaSessao = true): void {
  if (sairDaSessao && vivo && !vivo.terminou) vivo.sair(true);
  vivo = null;
  R = null;
  API.usarAnonimo(null);
  gravar();
}

async function resposta(study: string): Promise<Resposta | null> {
  if (!R) return null;
  const v = sessao();
  if (R.respostas[study]) return R.respostas[study];
  if (v && !v.souDono) return null;                 // o convidado vê quando quem conduz revela
  const r = await pedir<Resposta>("resposta", undefined, { id: String(R.lista), study });
  return r;
}

async function revelar(study: string): Promise<void> {
  if (!R) return;
  const v = sessao();
  if (v?.souDono) {
    await v.revelar(study, !!R.respostas[study]);
    copiarDaSala(v);
  } else if (R.respostas[study]) {
    delete R.respostas[study];
  } else {
    const r = await resposta(study);
    if (r) R.respostas[study] = r;
  }
  gravar();
  redesenhar?.();
}

function textoResposta(r: Resposta): string {
  return [r.resposta, r.notas, r.tags.length ? `${tr("Tags")}: ${r.tags.join(", ")}` : ""].filter(Boolean).join("\n\n");
}

// ------------------------------------------------------------------ #/listas
export function telaListas(podeConvidar: boolean): HTMLElement {
  const raiz = h("div", { class: "listas-web" });
  const esq = h("nav", { class: "listas-arvore", "aria-label": tr("Listas de casos") });
  const dir = h("section", { class: "listas-itens" }, h("div", { class: "estado" }, tr("Escolha uma lista à esquerda.")));
  raiz.append(esq, dir);
  let escolhida = 0;
  const desenharArvore = async () => {
    esq.replaceChildren(h("div", { class: "estado" }, tr("Carregando…")));
    let nos: NoLista[];
    try { nos = await arvore(); } catch (e) { esq.replaceChildren(h("div", { class: "estado erro" }, (e as Error).message)); return; }
    const filhos = (pai: number | null) => nos.filter((n) => n.pai === pai);
    const ul = (pai: number | null, nivel: number): HTMLElement => {
      const u = h("ul", { class: "nivel" });
      for (const n of filhos(pai)) {
        const li = h("li");
        if (n.tipo === "folder") {
          li.append(h("span", { class: "pasta" }, `▾ ${n.nome}`), ul(n.id, nivel + 1));
        } else {
          const b = h("button", { type: "button", class: `lista${n.id === escolhida ? " ativa" : ""}`, "data-id": n.id,
            onclick: () => { escolhida = n.id; void desenharItens(n.id); esq.querySelectorAll("button.lista").forEach((x) => x.classList.toggle("ativa", x === b)); } },
          `${n.nome} `, h("span", { class: "n" }, `(${n.n})`));
          li.append(b);
        }
        u.append(li);
      }
      return u;
    };
    const nova = h("button", { type: "button", class: "nova-lista", onclick: async () => {
      const nome = prompt(tr("Nome da nova lista:"))?.trim();
      if (!nome) return;
      try { escolhida = (await criarLista(nome)).id; await desenharArvore(); void desenharItens(escolhida); } catch (e) { alert((e as Error).message); }
    } }, `+ ${tr("Nova lista")}`);
    esq.replaceChildren(h("h2", {}, tr("Listas de casos")), ul(null, 0), nova);
    if (!nos.some((n) => n.tipo !== "folder")) esq.insertBefore(h("div", { class: "dica" }, tr("Nenhuma lista ainda. No visualizador, clique com o botão direito num exame ▸ Adicionar à lista de casos.")), nova);
  };
  const desenharItens = async (id: number) => {
    dir.replaceChildren(h("div", { class: "estado" }, tr("Carregando…")));
    let r: Awaited<ReturnType<typeof itens>>;
    try { r = await itens(id); } catch (e) { dir.replaceChildren(h("div", { class: "estado erro" }, (e as Error).message)); return; }
    if (escolhida !== id) return;
    const anon = h("input", { type: "checkbox", class: "reuniao-anon", checked: "" }) as HTMLInputElement;
    const modo = h("select", { class: "reuniao-modo" },
      h("option", { value: "seguir" }, tr("Todos me seguem")), h("option", { value: "livre" }, tr("Modo livre"))) as HTMLSelectElement;
    const aviso = h("div", { class: "estado", role: "status" });
    const comecarAqui = async (aoVivoTambem: boolean) => {
      try {
        await comecar(id, anon.checked);
        location.hash = "#/reuniao";
        if (aoVivoTambem) pendenteAoVivo = { lista: id, anon: anon.checked, modo: modo.value as "seguir" | "livre", podeConvidar };
      } catch (e) { aviso.textContent = (e as Error).message; }
    };
    const podeReuniao = r.casos.some((c) => c.presente);
    const barra = h("div", { class: "listas-acoes" },
      h("label", { title: tr("Nome e ID do paciente viram o nome do caso; data, nascimento, instituição e médicos não aparecem") }, anon, ` ${tr("Anonimizada")}`),
      h("button", { type: "button", class: "reuniao-comecar", disabled: podeReuniao ? null : "", onclick: () => void comecarAqui(false) }, tr("Modo reunião")),
      h("span", { class: "sep" }), modo,
      h("button", { type: "button", class: "reuniao-aovivo primario", disabled: podeReuniao ? null : "", onclick: () => void comecarAqui(true),
        title: tr("Abre a reunião e a compartilha ao vivo: quem entra pelo convite vê os casos da lista") }, tr("Reunião ao vivo…")));
    const corpo = h("tbody");
    for (const c of r.casos) {
      const tr0 = h("tr", { class: c.presente ? "" : "ausente", title: c.presente ? tr("Duplo clique abre o exame") : tr("O exame não está neste servidor"),
        ondblclick: () => { if (c.presente) location.hash = `#/exame/${c.study}`; } },
      h("td", {}, String(c.n)), h("td", {}, h("strong", {}, c.nome)), h("td", {}, c.modalidades), h("td", {}, c.descricao),
      h("td", {}, c.paciente || ""), h("td", {}, dataBr(c.data || "")), h("td", { class: "historia" }, c.historia),
      h("td", {}, h("button", { type: "button", class: "tirar", title: tr("Tirar da lista"), onclick: async (ev: Event) => {
        ev.stopPropagation();
        if (!confirm(`${tr("Tirar da lista")}: ${c.nome}?`)) return;
        try { await remover(id, c.study); void desenharItens(id); void desenharArvore(); } catch (e) { alert((e as Error).message); }
      } }, "×")));
      corpo.append(tr0);
    }
    const tabela = h("table", { class: "lista lista-casos" },
      h("thead", {}, h("tr", {}, ...["#", "Caso", "Modalidade", "Descrição", "Paciente", "Data", "História", ""].map((x) => h("th", {}, x ? tr(x) : "")))), corpo);
    dir.replaceChildren(...nn(h("h2", {}, r.lista.nome), r.lista.descricao ? h("p", { class: "dica" }, r.lista.descricao) : null, barra, aviso,
      r.casos.length ? tabela : h("div", { class: "estado" }, tr("A lista está vazia."))));
  };
  void desenharArvore();
  return raiz;
}

let pendenteAoVivo: { lista: number; anon: boolean; modo: "seguir" | "livre"; podeConvidar: boolean } | null = null;

function dataBr(d: string): string {
  return /^\d{8}$/.test(d) ? `${d.slice(6, 8)}/${d.slice(4, 6)}/${d.slice(0, 4)}` : d;
}

// ------------------------------------------------------------------ #/reuniao
export function telaReuniao(): HTMLElement {
  const raiz = h("main", { class: "telacasos tela-reuniao" });
  const barra = h("div", { class: "aovivo-barra", role: "status", hidden: true });
  const aviso = h("div", { class: "estado", role: "status" });
  const host: Anfitriao = { barra, aviso: (t) => { aviso.textContent = t; }, redimensionar: () => undefined };
  const lista = h("div", { class: "cartoes-casos" });
  const topo = h("div", { class: "topo-casos" });
  const desenhar = () => {
    if (!R) { location.hash = API.linkExame() ? "#/fim" : "#/listas"; return; }
    const v = sessao();
    const conduz = !v || v.comAPalavra || v.reuniao?.modo === "livre";
    const sair = h("button", { type: "button", class: "perigo", onclick: () => {
      if (v?.souDono && !confirm(tr("Encerrar a reunião para todos?"))) return;
      encerrar(); location.hash = API.linkExame() ? "#/fim" : "#/listas";
    } }, v && !v.souDono ? tr("Sair da reunião") : tr("Encerrar reunião"));
    const botoes: HTMLElement[] = [];
    if (!v && !API.linkExame()) {
      botoes.push(h("button", { type: "button", class: "primario", onclick: () => void abrirAoVivo(host, "seguir") }, tr("Compartilhar ao vivo…")));
    }
    topo.replaceChildren(h("h1", {}, R.nome), h("span", { class: "dica" }, `${R.casos.length} ${tr(R.casos.length === 1 ? "caso" : "casos")}${R.anon ? ` · ${tr("anonimizada")}` : ""}`),
      ...botoes, sair);
    lista.replaceChildren();
    R.casos.forEach((c, i) => {
      const b = h("button", { type: "button", class: `cartao-caso${i === R!.idx ? " atual" : ""}`, disabled: conduz ? null : "",
        title: conduz ? tr("Abrir o caso") : tr("Quem conduz abre os casos; você vai junto"), onclick: () => void abrir(i) },
      h("span", { class: "num" }, String(c.n)), h("strong", {}, c.nome),
      h("span", { class: "resumo" }, [c.modalidades, c.descricao].filter(Boolean).join(" · ")));
      if (c.historia) b.append(h("span", { class: "historia" }, c.historia.length > 220 ? `${c.historia.slice(0, 220)}…` : c.historia));
      const r = R!.respostas[c.study];
      if (r) b.append(h("span", { class: "resposta-revelada" }, textoResposta(r)));
      lista.append(b);
    });
    if (v) v.soltar(host);
  };
  redesenhar = desenhar;
  raiz.append(...nn(barra, topo, aviso, lista, R?.anon ? h("div", { class: "tarja-rodape" }, tr("Reunião anonimizada · não destinada a uso diagnóstico")) : null));
  desenhar();
  if (pendenteAoVivo) {
    const p = pendenteAoVivo;
    pendenteAoVivo = null;
    void aoVivo(host, p.lista, p.anon, p.modo, p.podeConvidar).then(desenhar).catch((e) => host.aviso(`${tr("Não deu para abrir a reunião ao vivo")}: ${(e as Error).message}`));
  }
  return raiz;

  async function abrirAoVivo(hs: Anfitriao, modo: "seguir" | "livre") {
    if (!R) return;
    try { await aoVivo(hs, R.lista, R.anon, modo, podeConvidarGlobal); desenhar(); } catch (e) { hs.aviso(`${tr("Não deu para abrir a reunião ao vivo")}: ${(e as Error).message}`); }
  }
}

let podeConvidarGlobal = false;
export function definirPodeConvidar(p: boolean): void { podeConvidarGlobal = p; }

/** a tela de espera para entrar na reunião (#/reuniao/<sala>) */
export function telaEntrando(sala: string): HTMLElement {
  const raiz = h("main", { class: "telacasos tela-reuniao" });
  const barra = h("div", { class: "aovivo-barra", hidden: true });
  const aviso = h("div", { class: "estado", role: "status" }, tr("Entrando na reunião…"));
  raiz.append(barra, aviso);
  const host: Anfitriao = { barra, aviso: (t) => { aviso.textContent = t; }, redimensionar: () => undefined };
  void entrar(host, sala).then(() => { if (location.hash === `#/reuniao/${sala}`) location.replace(`${location.pathname}${location.search}#/reuniao`); })
    .catch((e) => {
      aviso.replaceChildren(h("p", {}, tr("A reunião terminou ou não existe.")), h("p", { class: "detalhe" }, (e as Error).message));
    });
  return raiz;
}

// ------------------------------------------------------------------ a barra da reunião no visualizador
/** a barra de cima do caso aberto (null se o exame não é da reunião) */
export function barraDoCaso(study: string): HTMLElement | null {
  const i = noCaso(study);
  if (!R || i < 0) return null;
  const barra = h("div", { class: "reuniao-barra" });
  const painel = h("div", { class: "reuniao-painel", hidden: true });
  const caixa = h("div", { class: "reuniao" }, barra, painel);
  let aberto: "" | "historia" = "";
  let primeira = true;
  const desenhar = () => {
    if (!R || (!primeira && !caixa.isConnected)) return;
    primeira = false;
    const k = noCaso(study);
    if (k < 0) return;
    if (R.idx !== k) { R.idx = k; gravar(); }
    const c = R.casos[k];
    const v = sessao();
    const conduz = !v || v.comAPalavra || v.reuniao?.modo === "livre";
    const b = (t: string, f: () => void, props: Record<string, unknown> = {}) => h("button", { type: "button", onclick: f, ...props }, tr(t));
    const r = R.respostas[c.study];
    const podeRevelar = !v || v.souDono;
    barra.replaceChildren(...nn(
      h("strong", {}, R.nome),
      b("◀", () => void abrir(k - 1), { title: tr("Caso anterior"), disabled: conduz && k > 0 ? null : "", class: "nav" }),
      h("span", { class: "reuniao-caso" }, `${tr("Caso")} ${k + 1}/${R.casos.length}: ${c.nome}`),
      b("▶", () => void abrir(k + 1), { title: tr("Próximo caso"), disabled: conduz && k < R.casos.length - 1 ? null : "", class: "nav" }),
      b("Casos", () => void abrir(-1), { title: tr("Voltar aos casos da reunião"), disabled: conduz ? null : "" }),
      c.historia ? b("História", () => { aberto = aberto === "historia" ? "" : "historia"; desenhar(); }, { class: aberto === "historia" ? "ligado" : "" }) : null,
      c.tem_resposta && podeRevelar ? b(r ? "Esconder a resposta" : "Revelar resposta", () => void revelar(c.study).catch((e) => alert((e as Error).message)),
        { class: r ? "ligado" : "", title: v?.souDono ? tr("Mostra a resposta a todos da reunião") : "" }) : null,
    ));
    const textos: string[] = [];
    if (aberto === "historia" && c.historia) textos.push(c.historia);
    if (r) textos.push(`${tr("Resposta")}: ${textoResposta(r)}`);
    painel.textContent = textos.join("\n\n");
    painel.hidden = !textos.length;
  };
  redesenhar = desenhar;
  desenhar();
  return caixa;
}

/** a tela do exame se liga à reunião ao vivo (se houver e o exame for dela) */
export function anexarAoCaso(study: string, anexar: (v: AoVivo) => void): AoVivo | null {
  const v = sessao();
  if (!v || noCaso(study) < 0) return null;
  anexar(v);
  return v;
}
