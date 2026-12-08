// 0.100.178: a odontologia do Ipê no navegador. O servidor (central/odonto_web.py) faz as contas do Ipê de mesa —
// panorâmica e cortes transversais pela arcada, canal mandibular, implante, FDI, plano oclusal, riscos, altura óssea,
// via aérea, seio, cisto, ATM e a redução do artefato metálico; aqui só se mostra e se clica. A arcada é gravada no
// mesmo lugar do Ipê de mesa: o que se planeja num aparece no outro.
//
// Três vistas: a panorâmica em cima; embaixo o axial (onde se traça a arcada) e o corte transversal (ou o corte da
// ATM). Roda: anda nos cortes; botão direito arrastado: janela; Ctrl + roda: zoom. O botão esquerdo faz a ferramenta.

import * as API from "./api";
import { getLang, tr } from "./i18n";
import { botao, el } from "./impressoes";

type P2 = [number, number];
interface Img { w: number; h: number; esp: [number, number]; px: Int16Array }
interface Marca {
  tipo: string; pts?: P2[]; c?: P2; r?: number; cor: number[]; texto?: string; larg?: number; larg_img?: number;
  alpha?: number; ancora?: P2;
}
interface Arcada {
  comprimento_mm: number; pitch: number; roll: number; pan_altura: number; pan_alcance: number;
  pan: { n: number; idx0: number; w: number; h: number; passo: number };
  cortes: { n: number; idx0: number; w: number; h: number; passo: number };
  pontos: number[][]; caminho: number[][];
  canais: Record<string, { raio: number; visivel: boolean }>;
  implantes: { i: number; diametro: number; comprimento: number; modelo: string }[];
  dentes: string[]; riscos: string[];
}
interface Linha { marca: string; linha: string; diametros: number[]; comprimentos: number[]; servico?: boolean }
interface Estado {
  forma: [number, number, number]; esp: [number, number, number]; janela: [number, number]; cbct: boolean;
  aviso_hu: string; riscos: string[]; catalogo: Linha[]; arcada: Arcada | null; relatorio: string[];
  mar: { feitos: number; total: number; fim: boolean; erro: string; serie_nova: string } | null;
}
export type FerrOdonto = "arcada" | "regua" | "canal" | "canal1" | "implante" | "dente" | "risco" | "altura"
  | "via_aerea" | "seio" | "cisto" | "atm" | "atm_medir";

const NOMES: Record<FerrOdonto, string> = {
  arcada: "Arcada (clique os pontos no axial)", regua: "Régua", canal: "Canal à mão (pontos na panorâmica)",
  canal1: "Canal em 1 clique", implante: "Implante (clique no corte; arraste para inclinar)",
  dente: "Numerar dentes (clique no dente na panorâmica)", risco: "Estrutura de risco", altura: "Altura óssea residual",
  via_aerea: "Via aérea", seio: "Seio maxilar", cisto: "Cisto do seio", atm: "ATM: linha ao longo do côndilo (axial)",
  atm_medir: "ATM: medir (clique no côndilo)",
};

// ------------------------------------------------------------------ servidor
async function pedirJson<T>(acao: string, q: Record<string, string | number> | null, corpo?: unknown): Promise<T> {
  // o servidor responde no idioma desta página (mensagens, relatório, erros)
  const params = Object.entries(q || {}).map(([k, v]) => [k, String(v)]);
  if (getLang() !== "pt") params.push(["lang", getLang()]);
  const url = `${location.origin}/api/web/odonto/${acao}` + (params.length ? `?${new URLSearchParams(params)}` : "");
  const r = await API.pedir(url, corpo === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error((j as { error?: string }).error || `${r.status}`);
  return j as T;
}

async function imagem(r: { w: number; h: number; esp: [number, number]; dados: string }): Promise<Img> {
  const u8 = await API.descomprimir(r.dados);
  const px = new Int16Array(u8.slice().buffer, 0, r.w * r.h);
  return { w: r.w, h: r.h, esp: r.esp, px };
}

// ------------------------------------------------------------------ uma vista (canvas)
class Vista {
  img: Img | null = null;
  marcas: Marca[] = [];
  desenhoExtra: (ctx: CanvasRenderingContext2D, para: (p: P2) => P2) => void = () => {};
  zoom = 1;
  private off = document.createElement("canvas");
  private janelaFeita = "";
  readonly canvas: HTMLCanvasElement;
  readonly titulo: HTMLElement;
  readonly caixa: HTMLElement;

  constructor(public nome: string, private janela: () => [number, number]) {
    this.canvas = el("canvas", { class: "odonto-tela", "data-vista": nome });
    this.titulo = el("div", { class: "odonto-titulo" });
    this.caixa = el("div", { class: "odonto-vista" }, this.canvas, this.titulo);
    new ResizeObserver(() => this.desenhar()).observe(this.caixa);
  }

  /** escala e deslocamento da imagem no canvas (pixel não quadrado: o mm manda) */
  geo(): { s: number; ex: number; ey: number; ox: number; oy: number } {
    const im = this.img!;
    const W = this.canvas.clientWidth, H = this.canvas.clientHeight;
    const m = Math.min(im.esp[0], im.esp[1]);
    const ex = im.esp[1] / m, ey = im.esp[0] / m;
    const s = Math.min(W / (im.w * ex), H / (im.h * ey)) * this.zoom;
    return { s, ex, ey, ox: (W - im.w * ex * s) / 2, oy: (H - im.h * ey * s) / 2 };
  }

  paraTela(p: P2): P2 {
    const g = this.geo();
    return [g.ox + p[0] * g.ex * g.s, g.oy + p[1] * g.ey * g.s];
  }

  paraImagem(x: number, y: number): P2 {
    const g = this.geo();
    const r = this.canvas.getBoundingClientRect();
    return [(x - r.left - g.ox) / (g.ex * g.s), (y - r.top - g.oy) / (g.ey * g.s)];
  }

  mm(a: P2, b: P2): number {
    const im = this.img!;
    return Math.hypot((b[0] - a[0]) * im.esp[1], (b[1] - a[1]) * im.esp[0]);
  }

  desenhar(): void {
    const c = this.canvas, dpr = window.devicePixelRatio || 1;
    const W = c.clientWidth, H = c.clientHeight;
    if (!W || !H) return;
    if (c.width !== Math.round(W * dpr) || c.height !== Math.round(H * dpr)) { c.width = Math.round(W * dpr); c.height = Math.round(H * dpr); }
    const ctx = c.getContext("2d")!;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = "#000";
    ctx.fillRect(0, 0, c.width, c.height);
    const im = this.img;
    if (!im) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const [ww, wl] = this.janela();
    const chave = `${ww}|${wl}|${im.px.length}|${im.w}`;
    if (this.janelaFeita !== chave) {
      this.off.width = im.w; this.off.height = im.h;
      const o = this.off.getContext("2d")!;
      const d = o.createImageData(im.w, im.h);
      const lo = wl - ww / 2, k = 255 / Math.max(1, ww);
      for (let i = 0; i < im.px.length; i++) {
        const v = Math.max(0, Math.min(255, (im.px[i] - lo) * k));
        d.data[i * 4] = d.data[i * 4 + 1] = d.data[i * 4 + 2] = v;
        d.data[i * 4 + 3] = 255;
      }
      o.putImageData(d, 0, 0);
      this.janelaFeita = chave;
    }
    const g = this.geo();
    ctx.imageSmoothingEnabled = true;
    ctx.drawImage(this.off, g.ox, g.oy, im.w * g.ex * g.s, im.h * g.ey * g.s);
    const para = (p: P2) => this.paraTela(p);
    ctx.font = "12px ui-monospace, Consolas, monospace";
    for (const m of this.marcas) desenharMarca(ctx, m, para, g.s * Math.min(g.ex, g.ey));
    this.desenhoExtra(ctx, para);
  }

  novaImagem(img: Img, marcas: Marca[]): void {
    this.img = img;
    this.marcas = marcas;
    this.janelaFeita = "";
    this.desenhar();
  }
}

const rgb = (c: number[], a = 1) => `rgba(${c[0]}, ${c[1]}, ${c[2]}, ${a})`;

function texto(ctx: CanvasRenderingContext2D, t: string, x: number, y: number, cor: string): void {
  ctx.fillStyle = "#000"; ctx.fillText(t, x + 1, y + 1);
  ctx.fillStyle = cor; ctx.fillText(t, x, y);
}

function desenharMarca(ctx: CanvasRenderingContext2D, m: Marca, para: (p: P2) => P2, escala: number): void {
  const cor = rgb(m.cor);
  ctx.strokeStyle = cor; ctx.lineWidth = m.larg || 2; ctx.lineCap = "round"; ctx.lineJoin = "round";
  if ((m.tipo === "linha" || m.tipo === "tubo") && m.pts && m.pts.length >= 2) {
    const ps = m.pts.map(para);
    if (m.tipo === "tubo") { ctx.lineWidth = Math.max(2, (m.larg_img || 1) * escala); ctx.strokeStyle = rgb(m.cor, (m.alpha ?? 140) / 255); }
    ctx.beginPath(); ps.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y))); ctx.stroke();
    if (m.texto) texto(ctx, m.texto, ps[ps.length - 1][0] + 6, ps[ps.length - 1][1], cor);
  } else if (m.tipo === "circulo" && m.c) {
    const [x, y] = para(m.c);
    ctx.beginPath(); ctx.arc(x, y, Math.max(3, (m.r || 1) * escala), 0, Math.PI * 2); ctx.stroke();
    if (m.texto) texto(ctx, m.texto, x + Math.max(3, (m.r || 1) * escala) + 4, y + 4, cor);
  } else if (m.tipo === "poligono" && m.pts) {
    const ps = m.pts.map(para);
    ctx.fillStyle = rgb(m.cor, 0.35);
    ctx.beginPath(); ps.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y))); ctx.closePath(); ctx.fill(); ctx.stroke();
    if (m.texto) { const a = para(m.ancora || m.pts[0]); texto(ctx, m.texto, a[0] + 4, a[1], cor); }
  } else if (m.tipo === "texto" && m.c && m.texto) {
    const [x, y] = para(m.c);
    texto(ctx, m.texto, x - 6, y + 4, cor);
  }
}

// ------------------------------------------------------------------ o modo
export interface OpcoesOdonto {
  study: string; series: string; descricao: string;
  /** a série corrigida (MAR) ficou pronta: abrir a odontologia nela */
  abrirSerie?: (series: string) => void;
  aoFechar?: () => void;
}

export class ModoOdonto {
  readonly raiz: HTMLElement;
  est!: Estado;
  ferr: FerrOdonto = "arcada";
  k = 0;               // axial
  idxPan = 0;
  kCorte = 0;
  nAtm = 0;
  slab = 0;
  janela: [number, number] = [3000, 500];
  modoCorte: "corte" | "atm" = "corte";
  atm: { n: number; w: number; h: number; lado: string } | null = null;
  pontos: number[][] = [];             // a arcada que está sendo traçada (i, j, k no axial)
  canalPontos: { idx: number; u: number; v: number }[] = [];
  reguas = new Map<Vista, [P2, P2][]>();
  noAxial: number[][] = [];
  private vAx: Vista;
  private vPan: Vista;
  private vCorte: Vista;
  private msg: HTMLElement;
  private painel: HTMLElement;
  private relatorio: HTMLElement;
  private ocupado = 0;
  private marTimer = 0;

  constructor(private o: OpcoesOdonto) {
    const jan = () => this.janela;
    this.vAx = new Vista("axial", jan);
    this.vPan = new Vista("pan", jan);
    this.vCorte = new Vista("corte", jan);
    this.msg = el("div", { class: "odonto-msg", role: "status" });
    this.relatorio = el("div", { class: "odonto-relatorio" });
    this.painel = el("div", { class: "odonto-painel" });
    const fechar = botao("Fechar", () => this.fechar(), "odonto-fechar");
    this.raiz = el("div", { class: "odonto", role: "dialog", "aria-label": tr("Odontologia") },
      el("div", { class: "odonto-cab" }, el("strong", {}, `${tr("Odontologia")} · ${o.descricao}`), this.msg, fechar),
      el("div", { class: "odonto-corpo" },
        el("div", { class: "odonto-vistas" }, this.vPan.caixa, el("div", { class: "odonto-baixo" }, this.vAx.caixa, this.vCorte.caixa)),
        this.painel));
    for (const v of [this.vAx, this.vPan, this.vCorte]) this.ligar(v);
    this.vAx.desenhoExtra = (ctx, para) => this.extrasAxial(ctx, para);
    this.vPan.desenhoExtra = (ctx, para) => this.extrasPan(ctx, para);
    this.vCorte.desenhoExtra = (ctx, para) => this.reguasDe(this.vCorte, ctx, para);
    this.teclas = (e: KeyboardEvent) => {
      if (e.key === "Escape") { if (this.canalPontos.length) { this.canalPontos = []; this.vPan.desenhar(); } else this.fechar(); }
      if (e.key === "Enter" && this.ferr === "canal" && this.canalPontos.length >= 2) void this.concluirCanal();
      if (e.key === "Enter" && this.ferr === "arcada" && this.pontos.length >= 3) void this.gerarArcada();
    };
    window.addEventListener("keydown", this.teclas);
    (window as unknown as Record<string, unknown>).__ipeOdonto = this;
  }

  private teclas: (e: KeyboardEvent) => void;

  fechar(): void {
    window.removeEventListener("keydown", this.teclas);
    window.clearInterval(this.marTimer);
    this.raiz.remove();
    if ((window as unknown as Record<string, unknown>).__ipeOdonto === this) delete (window as unknown as Record<string, unknown>).__ipeOdonto;
    this.o.aoFechar?.();
  }

  aviso(t: string, erro = false): void {
    this.msg.textContent = t;
    this.msg.classList.toggle("erro", erro);
  }

  private q(extra: Record<string, string | number> = {}): Record<string, string | number> {
    return { study: this.o.study, series: this.o.series, ...extra };
  }

  private corpo(extra: Record<string, unknown> = {}): Record<string, unknown> {
    return { study: this.o.study, series: this.o.series, ...extra };
  }

  /** chama o servidor com o aviso de "trabalhando" e o erro na linha de mensagem */
  async acao<T>(fn: () => Promise<T>, trabalhando = "Calculando…"): Promise<T | null> {
    this.ocupado++;
    this.raiz.classList.add("ocupado");
    this.aviso(tr(trabalhando));
    try {
      return await fn();
    } catch (e) {
      this.aviso(tr(String((e as Error).message || e)), true);
      return null;
    } finally {
      if (--this.ocupado === 0) this.raiz.classList.remove("ocupado");
    }
  }

  async abrir(): Promise<boolean> {
    const e = await this.acao(() => pedirJson<Estado>("estado", this.q()), "Montando o volume no servidor…");
    if (!e) return false;
    this.est = e;
    this.janela = e.cbct ? [4000, 1000] : [e.janela[0], e.janela[1]];
    this.k = Math.floor(e.forma[0] / 2);
    this.aviso(e.aviso_hu ? tr(e.aviso_hu) : "");
    if (e.arcada) {
      this.aplicarArcada(e.arcada, true);
      this.ferr = "implante";
    }
    this.montarPainel();
    await this.carregarAxial();
    if (e.arcada) await Promise.all([this.carregarPan(), this.carregarCorte()]);
    this.mostrarRelatorio(e.relatorio);
    if (e.mar && !e.mar.fim) this.acompanharMar();
    return true;
  }

  private aplicarArcada(a: Arcada, primeira = false): void {
    const antes = this.est.arcada;
    this.est.arcada = a;
    this.pontos = a.pontos.map((p) => [...p]);
    if (primeira || !antes || antes.pan.n !== a.pan.n) this.idxPan = a.pan.idx0;
    if (primeira || !antes) this.kCorte = a.cortes.idx0;
    this.kCorte = Math.max(0, Math.min(a.cortes.n - 1, this.kCorte));
    if (a.pontos.length) this.k = Math.round(a.pontos[0][2]);
  }

  // -------------------------------------------------------------- imagens
  async carregarAxial(): Promise<void> {
    const r = await pedirJson<{ w: number; h: number; esp: [number, number]; dados: string; k: number }>("axial", this.q({ k: this.k })).catch(() => null);
    if (!r) return;
    this.vAx.novaImagem(await imagem(r), []);
    this.vAx.titulo.textContent = `${tr("Axial")} ${r.k + 1}/${this.est.forma[0]}`;
  }

  async carregarPan(): Promise<void> {
    if (!this.est.arcada) return;
    const r = await pedirJson<{ w: number; h: number; esp: [number, number]; dados: string; idx: number; prof_mm: number; marcas: Marca[] }>(
      "pan", this.q({ idx: this.idxPan, k: this.kCorte, slab: this.slab })).catch((e) => { this.aviso(String(e.message), true); return null; });
    if (!r) return;
    this.vPan.novaImagem(await imagem(r), r.marcas);
    this.vPan.titulo.textContent = `${tr("Panorâmica")} · ${r.prof_mm > 0 ? "+" : ""}${r.prof_mm} mm ${r.prof_mm >= 0 ? tr("vestibular") : tr("lingual")}`;
  }

  async carregarCorte(): Promise<void> {
    if (this.modoCorte === "atm") return this.carregarAtm();
    if (!this.est.arcada) return;
    const r = await pedirJson<{ w: number; h: number; esp: [number, number]; dados: string; k: number; numero: number; marcas: Marca[]; no_axial: number[][] }>(
      "corte", this.q({ k: this.kCorte, slab: this.slab })).catch((e) => { this.aviso(String(e.message), true); return null; });
    if (!r) return;
    this.noAxial = r.no_axial;
    this.vCorte.novaImagem(await imagem(r), r.marcas);
    this.vCorte.titulo.textContent = `${tr("Corte transversal")} ${r.numero > 0 ? "+" : ""}${r.numero} (${tr("vestibular à esquerda")})`;
    this.vAx.desenhar();
  }

  async carregarAtm(): Promise<void> {
    if (!this.atm) return;
    const r = await pedirJson<{ w: number; h: number; esp: [number, number]; dados: string; n: number; marcas: Marca[]; lado: string }>(
      "atm_imagem", this.q({ n: this.nAtm })).catch((e) => { this.aviso(String(e.message), true); return null; });
    if (!r) return;
    this.vCorte.novaImagem(await imagem(r), r.marcas);
    this.vCorte.titulo.textContent = `ATM ${tr(r.lado)} · ${tr("corte")} ${r.n + 1}/${this.atm.n}`;
  }

  // -------------------------------------------------------------- desenho do que é do navegador
  private extrasAxial(ctx: CanvasRenderingContext2D, para: (p: P2) => P2): void {
    const a = this.est?.arcada;
    if (a?.caminho.length) {
      ctx.strokeStyle = "rgba(255, 200, 60, 0.85)"; ctx.lineWidth = 1.5;
      ctx.beginPath(); a.caminho.forEach((p, i) => { const [x, y] = para([p[0], p[1]]); if (i) ctx.lineTo(x, y); else ctx.moveTo(x, y); }); ctx.stroke();
    }
    if (this.noAxial.length === 2 && this.modoCorte === "corte") {
      ctx.strokeStyle = "rgb(255, 160, 40)"; ctx.lineWidth = 2;
      const [p, q] = this.noAxial.map((x) => para([x[0], x[1]]));
      ctx.beginPath(); ctx.moveTo(...p); ctx.lineTo(...q); ctx.stroke();
    }
    if (this.ferr === "arcada" || !a) {
      ctx.strokeStyle = "rgb(80, 255, 120)"; ctx.fillStyle = "rgb(80, 255, 120)"; ctx.lineWidth = 1.5;
      const ps = this.pontos.map((p) => para([p[0], p[1]]));
      if (ps.length > 1) { ctx.beginPath(); ps.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y))); ctx.setLineDash([4, 3]); ctx.stroke(); ctx.setLineDash([]); }
      for (const [x, y] of ps) { ctx.beginPath(); ctx.arc(x, y, 4, 0, Math.PI * 2); ctx.fill(); }
    }
    if (this.linhaAtm) {
      ctx.strokeStyle = "rgb(90, 230, 255)"; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(...para(this.linhaAtm[0])); ctx.lineTo(...para(this.linhaAtm[1])); ctx.stroke();
    }
    this.reguasDe(this.vAx, ctx, para);
  }

  private extrasPan(ctx: CanvasRenderingContext2D, para: (p: P2) => P2): void {
    if (this.canalPontos.length) {
      ctx.strokeStyle = "rgb(255, 230, 60)"; ctx.fillStyle = "rgb(255, 230, 60)"; ctx.lineWidth = 2;
      const ps = this.canalPontos.map((p) => para([p.u, p.v]));
      ctx.beginPath(); ps.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y))); ctx.stroke();
      for (const [x, y] of ps) { ctx.beginPath(); ctx.arc(x, y, 3, 0, Math.PI * 2); ctx.fill(); }
    }
    this.reguasDe(this.vPan, ctx, para);
  }

  private reguasDe(v: Vista, ctx: CanvasRenderingContext2D, para: (p: P2) => P2): void {
    const ls = [...(this.reguas.get(v) || [])];
    if (this.implanteArrasto && v === this.vCorte) ls.push(this.implanteArrasto);
    for (const [a, b] of ls) {
      const [x0, y0] = para(a), [x1, y1] = para(b);
      ctx.strokeStyle = "rgb(80, 255, 120)"; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y1); ctx.stroke();
      if (v.img && (this.reguas.get(v) || []).some((r) => r[0] === a)) texto(ctx, `${v.mm(a, b).toFixed(1)} mm`, x1 + 6, y1, "rgb(80, 255, 120)");
    }
  }

  private linhaAtm: [P2, P2] | null = null;
  private implanteArrasto: [P2, P2] | null = null;

  // -------------------------------------------------------------- mouse
  private ligar(v: Vista): void {
    const c = v.canvas;
    c.oncontextmenu = (e) => e.preventDefault();
    c.addEventListener("wheel", (e) => {
      e.preventDefault();
      if (e.ctrlKey) { v.zoom = Math.max(1, Math.min(8, v.zoom * (e.deltaY < 0 ? 1.15 : 1 / 1.15))); v.desenhar(); return; }
      void this.rolar(v, e.deltaY > 0 ? 1 : -1);
    }, { passive: false });
    c.addEventListener("mousedown", (e) => {
      if (!v.img) return;
      e.preventDefault();
      if (e.button === 2) { this.arrastarJanela(e); return; }
      if (e.button !== 0) return;
      void this.clique(v, e);
    });
    c.addEventListener("dblclick", (e) => {
      e.preventDefault();
      if (v === this.vPan && this.ferr === "canal" && this.canalPontos.length >= 2) void this.concluirCanal();
      if (v === this.vAx && this.ferr === "arcada" && this.pontos.length >= 3) void this.gerarArcada();
    });
  }

  private arrastarJanela(e: MouseEvent): void {
    const x0 = e.clientX, y0 = e.clientY, [w0, l0] = this.janela;
    const mv = (ev: MouseEvent) => {
      this.janela = [Math.max(1, w0 + (ev.clientX - x0) * 8), l0 + (ev.clientY - y0) * 8];
      for (const v of [this.vAx, this.vPan, this.vCorte]) v.desenhar();
    };
    const up = () => { window.removeEventListener("mousemove", mv); window.removeEventListener("mouseup", up); };
    window.addEventListener("mousemove", mv);
    window.addEventListener("mouseup", up);
  }

  private arrastar(v: Vista, e: MouseEvent, mover: (p: P2) => void): Promise<P2> {
    return new Promise((ok) => {
      const mv = (ev: MouseEvent) => { mover(v.paraImagem(ev.clientX, ev.clientY)); v.desenhar(); };
      const up = (ev: MouseEvent) => {
        window.removeEventListener("mousemove", mv);
        window.removeEventListener("mouseup", up);
        ok(v.paraImagem(ev.clientX, ev.clientY));
      };
      window.addEventListener("mousemove", mv);
      window.addEventListener("mouseup", up);
      void e;
    });
  }

  async rolar(v: Vista, d: number): Promise<void> {
    if (v === this.vAx) {
      this.k = Math.max(0, Math.min(this.est.forma[0] - 1, this.k + d));
      await this.carregarAxial();
    } else if (v === this.vPan && this.est.arcada) {
      this.idxPan = Math.max(0, Math.min(this.est.arcada.pan.n - 1, this.idxPan + d));
      await this.carregarPan();
    } else if (v === this.vCorte) {
      if (this.modoCorte === "atm" && this.atm) {
        this.nAtm = Math.max(0, Math.min(this.atm.n - 1, this.nAtm + d));
        await this.carregarAtm();
      } else if (this.est.arcada) {
        this.kCorte = Math.max(0, Math.min(this.est.arcada.cortes.n - 1, this.kCorte + d));
        await Promise.all([this.carregarCorte(), this.carregarPan()]);
      }
    }
  }

  private pontoDe(v: Vista, p: P2): Record<string, unknown> {
    if (v === this.vAx) return { plano: "axial", idx: this.k, u: p[0], v: p[1] };
    if (v === this.vPan) return { plano: "pan", idx: this.idxPan, u: p[0], v: p[1] };
    if (this.modoCorte === "atm") return { plano: "atm", idx: this.nAtm, u: p[0], v: p[1] };
    return { plano: "corte", idx: this.kCorte, u: p[0], v: p[1] };
  }

  private async clique(v: Vista, e: MouseEvent): Promise<void> {
    const p = v.paraImagem(e.clientX, e.clientY);
    const f = this.ferr;
    if (f === "regua") {
      const linha: [P2, P2] = [p, p];
      const lista = this.reguas.get(v) || [];
      lista.push(linha);
      this.reguas.set(v, lista);
      linha[1] = await this.arrastar(v, e, (q) => { linha[1] = q; });
      if (v.mm(linha[0], linha[1]) < 0.3) lista.pop();
      v.desenhar();
      return;
    }
    if (f === "arcada") {
      if (v !== this.vAx) return this.aviso(tr("Trace a arcada no axial (o corte que passa pelos dentes ou pelo osso)."));
      const tp = v.paraTela(p);
      const perto = this.pontos.findIndex((q) => { const t = v.paraTela([q[0], q[1]]); return Math.hypot(t[0] - tp[0], t[1] - tp[1]) <= 8; });
      if (perto >= 0) {
        const q = this.pontos[perto];
        await this.arrastar(v, e, (n) => { q[0] = n[0]; q[1] = n[1]; });
      } else {
        this.pontos.push([p[0], p[1], this.k]);
      }
      v.desenhar();
      return;
    }
    if (f === "atm") {
      if (v !== this.vAx) return this.aviso(tr("Desenhe a linha da ATM no axial, ao longo do côndilo (do polo medial ao lateral)."));
      this.linhaAtm = [p, p];
      const fim = await this.arrastar(v, e, (q) => { this.linhaAtm![1] = q; });
      const ini = this.linhaAtm[0];
      this.linhaAtm = null;
      v.desenhar();
      const r = await this.acao(() => pedirJson<{ n: number; w: number; h: number; lado: string; mensagem: string }>("atm", null,
        this.corpo({ p0: [ini[0], ini[1], this.k], p1: [fim[0], fim[1], this.k] })));
      if (!r) return;
      this.atm = r;
      this.nAtm = Math.floor(r.n / 2);
      this.modoCorte = "atm";
      this.aviso(tr(r.mensagem));
      this.escolher("atm_medir");
      await this.carregarAtm();
      return;
    }
    if (!this.est.arcada && !["via_aerea", "seio", "cisto"].includes(f)) {
      return this.aviso(tr("Trace a arcada primeiro (ferramenta Arcada, no axial)."), true);
    }
    if (f === "canal") {
      if (v !== this.vPan) return this.aviso(tr("Marque o canal na panorâmica; duplo clique ou Enter termina."));
      this.canalPontos.push({ idx: this.idxPan, u: p[0], v: p[1] });
      v.desenhar();
      return;
    }
    if (f === "canal1") {
      if (v === this.vAx || this.modoCorte === "atm" && v === this.vCorte) return;
      const r = await this.acao(() => pedirJson<Resp>("canal", null, this.corpo({ semente: this.pontoDe(v, p) })), "Rastreando o canal…");
      if (r) await this.depois(r);
      return;
    }
    if (f === "implante") {
      if (v !== this.vCorte || this.modoCorte !== "corte") return this.aviso(tr("Coloque o implante no corte transversal."));
      this.implanteArrasto = [p, p];
      const fim = await this.arrastar(v, e, (q) => { this.implanteArrasto![1] = q; });
      this.implanteArrasto = null;
      const arrastou = v.mm(p, fim) > 1;
      const im = this.implanteEscolhido();
      const r = await this.acao(() => pedirJson<Resp>("implante", null, this.corpo({
        topo: this.pontoDe(v, p), fim: arrastou ? this.pontoDe(v, fim) : null, ...im })));
      if (r) await this.depois(r);
      return;
    }
    if (f === "dente") {
      if (v !== this.vPan) return this.aviso(tr("Clique no dente na panorâmica."));
      const numero = (this.painel.querySelector<HTMLInputElement>("[name=fdi]")?.value || "").trim();
      const r = await this.acao(() => pedirJson<Resp>("dente", null, this.corpo({ numero, ponto: this.pontoDe(v, p) })));
      if (r) await this.depois(r);
      return;
    }
    if (f === "risco") {
      const nome = this.painel.querySelector<HTMLSelectElement>("[name=risco]")?.value || "";
      const r = await this.acao(() => pedirJson<Resp>("risco", null, this.corpo({ nome, ponto: this.pontoDe(v, p) })));
      if (r) await this.depois(r);
      return;
    }
    if (f === "altura" || f === "via_aerea" || f === "seio" || f === "cisto") {
      const comp = Number(this.painel.querySelector<HTMLInputElement>("[name=via_comp]")?.value || 80);
      const r = await this.acao(() => pedirJson<Resp>("regiao", null, this.corpo({ tipo: f, ponto: this.pontoDe(v, p), comprimento_mm: comp })),
        f === "altura" ? "Calculando…" : "Segmentando…");
      if (r) await this.depois(r);
      return;
    }
    if (f === "atm_medir") {
      if (v !== this.vCorte || this.modoCorte !== "atm") return this.aviso(tr("Clique no côndilo, no corte da ATM."));
      const r = await this.acao(() => pedirJson<Resp>("atm_medir", null, this.corpo(this.pontoDe(v, p))));
      if (r) { this.mostrarRelatorio(r.relatorio); this.aviso(tr("ATM medida.")); await this.carregarAtm(); }
    }
  }

  implanteEscolhido(): { diametro: number; comprimento: number; modelo: string } {
    const d = Number(this.painel.querySelector<HTMLSelectElement | HTMLInputElement>("[name=diametro]")?.value || 4);
    const c = Number(this.painel.querySelector<HTMLSelectElement | HTMLInputElement>("[name=comprimento]")?.value || 10);
    const m = this.painel.querySelector<HTMLSelectElement>("[name=modelo]")?.value || "";
    return { diametro: d, comprimento: c, modelo: m };
  }

  private async depois(r: Resp): Promise<void> {
    if (r.arcada) this.aplicarArcada(r.arcada);
    this.mostrarRelatorio(r.relatorio);
    this.aviso(r.mensagem ? tr(r.mensagem) : "");
    this.atualizarListas();
    await Promise.all([this.carregarPan(), this.carregarCorte()]);
  }

  async gerarArcada(): Promise<void> {
    const r = await this.acao(() => pedirJson<Resp>("arcada", null, this.corpo({
      pontos: this.pontos,
      pan_altura: Number(this.painel.querySelector<HTMLInputElement>("[name=pan_altura]")?.value || 70),
      pan_alcance: Number(this.painel.querySelector<HTMLInputElement>("[name=pan_alcance]")?.value || 20) })),
    "Montando a panorâmica e os cortes…");
    if (!r?.arcada) return;
    this.est.arcada = null;
    this.aplicarArcada(r.arcada, true);
    this.modoCorte = "corte";
    this.aviso(`${tr("Arcada")}: ${r.arcada.comprimento_mm.toFixed(0)} mm. ${tr("Role a panorâmica (vestibular/lingual) e os cortes (0 = linha média; direita do paciente negativa).")}`);
    this.atualizarListas();
    if (this.ferr === "arcada") this.escolher("implante");
    await Promise.all([this.carregarPan(), this.carregarCorte()]);
  }

  async detectar(): Promise<void> {
    const r = await this.acao(() => pedirJson<{ pontos: number[][] }>("detectar", null, this.corpo({ k: this.k })), "Procurando a arcada…");
    if (!r) return;
    this.pontos = r.pontos;
    this.escolher("arcada");
    this.vAx.desenhar();
    this.aviso(tr("Arcada sugerida: confira e arraste os pontos; depois Gerar."));
  }

  async concluirCanal(): Promise<void> {
    const pts = this.canalPontos.map((p) => ({ plano: "pan", idx: p.idx, u: p.u, v: p.v }));
    this.canalPontos = [];
    const r = await this.acao(() => pedirJson<Resp>("canal", null, this.corpo({ pontos: pts })));
    if (r) await this.depois(r);
  }

  async orientar(automatico: boolean): Promise<void> {
    const n = (k: string) => Number(this.painel.querySelector<HTMLInputElement>(`[name=${k}]`)?.value || 0);
    const r = await this.acao(() => pedirJson<Resp>("orientar", null, this.corpo(automatico ? { automatico: true }
      : { pitch: n("pitch"), roll: n("roll"), pan_altura: n("pan_altura"), pan_alcance: n("pan_alcance") })),
    automatico ? "Procurando o plano oclusal…" : "Calculando…");
    if (r) { await this.depois(r); this.montarPainel(); }
  }

  // -------------------------------------------------------------- MAR
  async mar(): Promise<void> {
    const r = await this.acao(() => pedirJson<{ mar: Estado["mar"] }>("mar", null, this.corpo()), "Reduzindo o artefato metálico…");
    if (r) this.acompanharMar();
  }

  private acompanharMar(): void {
    window.clearInterval(this.marTimer);
    const caixa = this.painel.querySelector<HTMLElement>(".odonto-mar");
    this.marTimer = window.setInterval(async () => {
      const r = await pedirJson<{ mar: Estado["mar"] }>("mar_estado", this.q()).catch(() => null);
      const m = r?.mar;
      if (!m || !caixa) return;
      if (!m.fim) { caixa.textContent = `${tr("Reduzindo o artefato metálico…")} ${m.total ? Math.round((100 * m.feitos) / m.total) : 0}%`; return; }
      window.clearInterval(this.marTimer);
      if (m.erro) { caixa.textContent = tr(m.erro); return; }
      caixa.replaceChildren(tr("Série corrigida gravada no exame (a original não muda)."), " ",
        botao("Abrir a série corrigida", () => { this.fechar(); this.o.abrirSerie?.(m.serie_nova); }));
    }, 1000);
  }

  // -------------------------------------------------------------- painel
  escolher(f: FerrOdonto): void {
    this.ferr = f;
    for (const b of this.painel.querySelectorAll<HTMLButtonElement>("[data-ferr]")) b.classList.toggle("on", b.dataset.ferr === f);
    if (f !== "atm_medir" && f !== "atm" && this.modoCorte === "atm") { this.modoCorte = "corte"; void this.carregarCorte(); }
    this.aviso(tr(NOMES[f]));
    for (const v of [this.vAx, this.vPan, this.vCorte]) v.desenhar();
  }

  mostrarRelatorio(linhas: string[]): void {
    this.relatorio.replaceChildren(...(linhas.length ? linhas.map((t) => el("p", {}, tr(t)))
      : [el("p", { class: "dica" }, tr("As medidas (altura óssea, via aérea, seio, ATM, dentes) aparecem aqui, prontas para o laudo."))]));
  }

  private atualizarListas(): void {
    const lista = this.painel.querySelector<HTMLElement>(".odonto-listas");
    if (!lista) return;
    const a = this.est.arcada;
    lista.replaceChildren();
    if (!a) return;
    for (const [lado, cn] of Object.entries(a.canais)) {
      lista.append(el("div", { class: "odonto-item" }, `${tr("Canal")} ${lado === "D" ? tr("direito") : tr("esquerdo")} (Ø ${(2 * cn.raio).toFixed(1)} mm)`,
        botao(cn.visivel ? "Esconder" : "Mostrar", () => void this.acao(() => pedirJson<Resp>("canal", null, this.corpo({ acao: "alternar", lado }))).then((r) => r && this.depois(r))),
        botao("Apagar", () => void this.acao(() => pedirJson<Resp>("canal", null, this.corpo({ acao: "apagar", lado }))).then((r) => r && this.depois(r)), "perigo")));
    }
    for (const im of a.implantes) {
      lista.append(el("div", { class: "odonto-item" }, `${tr("Implante")} ${im.i + 1}: ${im.modelo ? `${im.modelo} ` : ""}Ø${im.diametro}×${im.comprimento} mm`,
        botao("Apagar", () => void this.acao(() => pedirJson<Resp>("implante", null, this.corpo({ acao: "apagar", i: im.i }))).then((r) => r && this.depois(r)), "perigo")));
    }
    if (a.dentes.length) lista.append(el("div", { class: "odonto-item" }, `${tr("Dentes")}: ${a.dentes.join(", ")}`,
      botao("Limpar", () => void this.acao(() => pedirJson<Resp>("dente", null, this.corpo({ acao: "limpar" }))).then((r) => r && this.depois(r)))));
    if (a.riscos.length) lista.append(el("div", { class: "odonto-item" }, `${tr("Riscos")}: ${[...new Set(a.riscos)].map((x) => tr(x)).join(", ")}`,
      botao("Limpar", () => void this.acao(() => pedirJson<Resp>("risco", null, this.corpo({ acao: "limpar" }))).then((r) => r && this.depois(r)))));
  }

  montarPainel(): void {
    const e = this.est;
    const a = e.arcada;
    const f = (k: FerrOdonto, rot: string) => {
      const b = botao(rot, () => this.escolher(k));
      b.dataset.ferr = k;
      b.title = tr(NOMES[k]);
      if (k === this.ferr) b.classList.add("on");
      return b;
    };
    const num = (nome: string, val: number, min: number, max: number, passo = 1) =>
      el("input", { type: "number", name: nome, value: String(val), min: String(min), max: String(max), step: String(passo) });
    const sec = (t: string, ...xs: (Node | string)[]) => el("section", {}, el("h4", {}, tr(t)), ...xs);
    // implante: a biblioteca (marca e linha) dá os diâmetros e comprimentos
    const selModelo = el("select", { name: "modelo" }, el("option", { value: "" }, tr("Sem modelo (genérico)")),
      ...e.catalogo.map((l) => el("option", { value: `${l.marca} ${l.linha}` }, `${l.servico ? "★ " : ""}${l.marca} ${l.linha}`)));
    const selDiam = el("select", { name: "diametro" });
    const selComp = el("select", { name: "comprimento" });
    const encher = () => {
      const l = e.catalogo.find((x) => `${x.marca} ${x.linha}` === selModelo.value);
      const ds = l?.diametros.length ? l.diametros : [3.0, 3.3, 3.5, 3.75, 4.0, 4.3, 4.5, 5.0, 5.5, 6.0];
      const cs = l?.comprimentos.length ? l.comprimentos : [6, 7, 8, 8.5, 10, 11.5, 13, 15];
      selDiam.replaceChildren(...ds.map((d) => el("option", { value: String(d) }, `Ø ${d} mm`)));
      selComp.replaceChildren(...cs.map((c) => el("option", { value: String(c) }, `${c} mm`)));
      selDiam.value = String(ds.reduce((m, d) => (Math.abs(d - 4) < Math.abs(m - 4) ? d : m), ds[0]));
      selComp.value = String(cs.reduce((m, c) => (Math.abs(c - 10) < Math.abs(m - 10) ? c : m), cs[0]));
    };
    selModelo.onchange = encher;
    encher();
    const selSlab = el("select", { name: "slab" }, ...[0, 1, 2, 5, 10].map((s) => el("option", { value: String(s) }, s ? `${s} mm` : tr("Fino"))));
    selSlab.value = String(this.slab);
    selSlab.onchange = () => { this.slab = Number(selSlab.value); void Promise.all([this.carregarPan(), this.carregarCorte()]); };
    const selRisco = el("select", { name: "risco" }, ...e.riscos.map((r) => el("option", { value: r }, tr(r))));
    const diamCanal = num("canal_diam", a && Object.values(a.canais)[0] ? 2 * Object.values(a.canais)[0].raio : 3, 1, 8, 0.5);
    const marCaixa = el("div", { class: "odonto-mar dica" }, tr("Gera uma série nova com o artefato reduzido; a original não muda."));
    this.painel.replaceChildren(
      sec("Arcada",
        el("div", { class: "odonto-botoes" }, f("arcada", "Traçar"), botao("Detectar", () => void this.detectar()),
          botao(a ? "Atualizar" : "Gerar", () => void this.gerarArcada()), botao("Limpar pontos", () => { this.pontos = []; this.vAx.desenhar(); })),
        el("div", { class: "odonto-campos" },
          el("label", {}, tr("Altura (mm)"), num("pan_altura", a?.pan_altura ?? 70, 30, 140, 5)),
          el("label", {}, tr("Alcance ± (mm)"), num("pan_alcance", a?.pan_alcance ?? 20, 5, 40)),
          el("label", {}, tr("Inclinação (°)"), num("pitch", a?.pitch ?? 0, -25, 25, 0.5)),
          el("label", {}, tr("Rolagem (°)"), num("roll", a?.roll ?? 0, -25, 25, 0.5)),
          el("label", {}, tr("Espessura"), selSlab)),
        el("div", { class: "odonto-botoes" }, botao("Aplicar orientação", () => void this.orientar(false)),
          botao("Plano oclusal automático", () => void this.orientar(true)))),
      sec("Medir e planejar",
        el("div", { class: "odonto-botoes" }, f("regua", "Régua"), f("canal", "Canal à mão"), f("canal1", "Canal em 1 clique"),
          f("implante", "Implante"), f("dente", "Numerar dentes"), f("risco", "Risco"), f("altura", "Altura óssea")),
        el("div", { class: "odonto-campos" },
          el("label", {}, tr("Implante"), selModelo), el("label", {}, tr("Diâmetro"), selDiam), el("label", {}, tr("Comprimento"), selComp),
          el("label", {}, tr("Dente clicado (FDI)"), el("input", { name: "fdi", value: "36", size: "3", maxlength: "2" })),
          el("label", {}, tr("Estrutura de risco"), selRisco),
          el("label", {}, tr("Diâmetro do canal (mm)"), diamCanal)),
        el("div", { class: "odonto-botoes" }, botao("Aplicar diâmetro do canal", () => void this.acao(() => pedirJson<Resp>("canal", null,
          this.corpo({ acao: "diametro", diametro: Number(diamCanal.value) }))).then((r) => r && this.depois(r)))),
        el("div", { class: "odonto-listas" })),
      sec("Regiões e ATM",
        el("div", { class: "odonto-botoes" }, f("via_aerea", "Via aérea"), f("seio", "Seio maxilar"), f("cisto", "Cisto do seio"),
          f("atm", "ATM: linha"), f("atm_medir", "ATM: medir")),
        el("div", { class: "odonto-campos" }, el("label", {}, tr("Via aérea: comprimento (mm)"), num("via_comp", 80, 20, 160, 5)))),
      sec("Artefato metálico", botao("Reduzir o artefato metálico", () => void this.mar()), marCaixa),
      sec("Relatório", this.relatorio, el("div", { class: "odonto-botoes" }, botao("Copiar o texto", () => {
        void navigator.clipboard?.writeText([...this.relatorio.querySelectorAll("p:not(.dica)")].map((p) => p.textContent).join("\n"))
          .then(() => this.aviso(tr("Texto copiado.")), () => this.aviso(tr("Não deu para copiar.")));
      }))));
    this.atualizarListas();
  }
}

interface Resp { mensagem: string; arcada: Arcada | null; relatorio: string[] }

/** Abre a odontologia por cima do visualizador, para a série. */
export async function abrirOdonto(o: OpcoesOdonto): Promise<ModoOdonto> {
  document.querySelector(".odonto")?.remove();
  const m = new ModoOdonto(o);
  document.body.append(m.raiz);
  await m.abrir();
  return m;
}
