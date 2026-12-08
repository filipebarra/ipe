// 0.100.178: o que veio do manual do MedDream, no navegador como no Ipê de mesa —
//  1. marcas na barra de posição (imagem-chave, medida, IA) e as setas que pulam de uma marca à outra;
//  2. apresentação: laser, traço e seta que somem sozinhos (não vão para o banco);
//  3. tarja: esconde texto gravado na imagem; fica no banco (kind "tarja") e o servidor apaga os pixels na saída
//     anonimizada, como no Ipê;
//  5. ortopedia por pontos guiados (TT-TG, membro inferior, HTO, arco do pé, equilíbrio sagital).
// Uma camada de desenho por quadro de corte (pilha), por cima do overlay; os cliques chegam pela grade.

import { utilities as csUtils, type Types } from "@cornerstonejs/core";
import * as csTools from "@cornerstonejs/tools";

import * as API from "./api";
import { tr } from "./i18n";
import { escala } from "./medidas";
import { META, partesDoImageId } from "./meta";
import { type ItemMenu } from "./menu";
import * as OR from "./ortopedia";
import { type Ferramenta, type Grade, type Quadro } from "./visor";

type P2 = [number, number];

/** ferramenta da barra -> tipo da medida no banco */
export const KIND_DA_FERR: Partial<Record<Ferramenta, string>> = {
  tarja: "tarja", tttg: "tttg", membro: "membro", hto: "hto", arcope: "arco_pe", balanco: "balanco",
};
const ORTO = new Set(["tttg", "membro", "hto", "arco_pe", "balanco"]);

export interface Reg {
  id: number | null; kind: string; series: string; sop: string; quadro: number; pts: P2[]; meta: Record<string, unknown>;
}
interface Efemero { tipo: "laser" | "traco" | "seta"; imageId: string; pts: P2[]; cor: string; solto: number | null }

// ------------------------------------------------------------------ apresentação (apresentacao.py)
export const CORES: Record<string, string> = {
  vermelho: "rgb(255, 60, 60)", amarelo: "rgb(255, 220, 40)", verde: "rgb(60, 230, 110)",
  azul: "rgb(70, 170, 255)", branco: "rgb(255, 255, 255)",
};
export const NOMES_COR: Record<string, string> = { vermelho: "Vermelho", amarelo: "Amarelo", verde: "Verde", azul: "Azul", branco: "Branco" };
const FICA = 3000, DESBOTA = 1000, RASTRO = 350;

export function corAtual(): string {
  try { const c = localStorage.getItem("ipe.web.apresentacaoCor"); if (c && CORES[c]) return c; } catch { /* nada */ }
  return "vermelho";
}
export function mudarCor(c: string): void {
  try { localStorage.setItem("ipe.web.apresentacaoCor", c); } catch { /* sem armazenamento */ }
}

function opacidade(e: Efemero, agora: number): number {
  if (e.solto === null) return 1;
  const fica = e.tipo === "laser" ? 0 : FICA;
  const t = agora - e.solto - fica;
  return t <= 0 ? 1 : Math.max(0, 1 - t / (e.tipo === "laser" ? RASTRO + 400 : DESBOTA));
}

// ------------------------------------------------------------------ cores das marcas (as do Ipê de mesa)
export const COR_MARCA = { chave: "rgb(255, 200, 40)", medida: "rgb(90, 230, 120)", ia: "rgb(90, 170, 255)" };

export class Extras {
  regs: Reg[] = [];
  private carregadas = new Set<string>();
  private rascunho: Reg & { imageId: string } | null = null;
  private efemeros: Efemero[] = [];
  private anim = 0;
  chaves = new Set<string>();
  /** as referências (sop|quadro, quadro a partir de 0) com IA ligada — vem do overlay */
  refsIA: () => Set<string> = () => new Set();
  aoMudar: () => void = () => {};
  /** 0.100.178: muda a cada tarja ou medida ortopédica gravada/apagada (a sessão ao vivo avisa os convidados) */
  versao = 0;

  /** sessão ao vivo (convidado): traz de novo do banco as tarjas e as medidas ortopédicas */
  recarregar(): void {
    this.regs = [];
    this.carregadas.clear();
    this.redesenhar();
  }

  /** sessão ao vivo: o laser, o traço e a seta de cada quadro, para mandar (pontos na imagem, idade em ms) */
  efemerosParaEnviar(): { q: number; tipo: string; pts: P2[]; cor: string; solto_ha: number | null }[] {
    const agora = performance.now();
    const out: { q: number; tipo: string; pts: P2[]; cor: string; solto_ha: number | null }[] = [];
    this.g.quadros.forEach((q, i) => {
      const id = this.vpDe(q)?.getCurrentImageId();
      for (const e of this.efemeros) {
        if (e.imageId !== id) continue;
        out.push({ q: i, tipo: e.tipo, pts: e.pts.slice(-40).map(([x, y]) => [Math.round(x * 10) / 10, Math.round(y * 10) / 10] as P2),
          cor: e.cor, solto_ha: e.solto === null ? null : Math.round(agora - e.solto) });
      }
    });
    return out;
  }

  /** sessão ao vivo (convidado): o laser, o traço e a seta de quem apresenta, no quadro de mesmo número */
  receberEfemeros(lista: { q: number; tipo: string; pts: P2[]; cor: string; solto_ha: number | null }[]): void {
    const agora = performance.now();
    this.efemeros = [];
    for (const e of lista || []) {
      const q = this.g.quadros[e.q];
      const id = q ? this.vpDe(q)?.getCurrentImageId() : null;
      if (!id || !["laser", "traco", "seta"].includes(e.tipo)) continue;
      this.efemeros.push({ tipo: e.tipo as Efemero["tipo"], imageId: id, pts: e.pts, cor: e.cor,
        solto: e.solto_ha === null ? null : agora - e.solto_ha });
    }
    this.redesenhar();
    if (this.efemeros.length) this.animar();
  }

  constructor(private g: Grade, private study: string) {
    g.aoDesenharMais.push((q) => this.desenhar(q));
    g.aoCliqueExtra = (e, q, f) => this.clique(e, q, f);
    void this.carregarChaves();
  }

  // -------------------------------------------------------------- dados
  async carregarChaves(): Promise<void> {
    try {
      const r = await API.rpc<[string, number][]>("key_image_set", [this.study]);
      this.chaves = new Set((r || []).map(([s, f]) => `${s}|${f}`));
    } catch { this.chaves = new Set(); }
    this.redesenhar();
  }

  async alternarChave(imageId: string): Promise<boolean> {
    const p = partesDoImageId(imageId);
    if (!p) return false;
    const on = await API.rpc<boolean>("toggle_key_image", [this.study, p.series, p.sop, p.quadro - 1]);
    const k = `${p.sop}|${p.quadro - 1}`;
    if (on) this.chaves.add(k); else this.chaves.delete(k);
    this.redesenhar();
    return on;
  }

  private async carregar(series: string): Promise<void> {
    if (this.carregadas.has(series)) return;
    this.carregadas.add(series);
    try {
      const r = await fetch(`${location.origin}/api/web/medidas?study=${encodeURIComponent(this.study)}&series=${encodeURIComponent(series)}`,
        { headers: API.cabecalhos() });
      if (!r.ok) return;
      const lista = (await r.json()) as { id: number; kind: string; series_uid: string; sop_uid: string; frame_index: number; data: string }[];
      for (const x of lista) {
        if (x.kind !== "tarja" && !ORTO.has(x.kind)) continue;
        if (this.regs.some((y) => y.id === x.id)) continue;
        const d = JSON.parse(x.data || "{}") as { points?: P2[]; meta?: Record<string, unknown> };
        this.regs.push({ id: x.id, kind: x.kind, series: x.series_uid, sop: x.sop_uid, quadro: x.frame_index,
          pts: (d.points || []).map((p) => [Number(p[0]), Number(p[1])] as P2), meta: d.meta || {} });
      }
    } catch { /* sem medidas */ }
    this.redesenhar();
    this.aoMudar();
  }

  private async gravar(r: Reg): Promise<void> {
    const corpo = { db_id: r.id, study_uid: this.study, series_uid: r.series, sop_uid: r.sop, frame_index: r.quadro,
      kind: r.kind, data: { points: r.pts, text: "", meta: r.meta } };
    try {
      const resp = await fetch(`${location.origin}/api/web/medidas`, { method: "POST",
        headers: { ...API.cabecalhos(), "Content-Type": "application/json" }, body: JSON.stringify(corpo) });
      if (resp.ok) { r.id = (await resp.json()).id; this.versao++; }
    } catch { /* fica só na sessão */ }
    this.aoMudar();
  }

  async apagar(r: Reg): Promise<void> {
    this.regs = this.regs.filter((x) => x !== r);
    this.redesenhar();
    this.aoMudar();
    this.versao++;
    if (r.id === null) return;
    await fetch(`${location.origin}/api/web/medidas/apagar`, { method: "POST",
      headers: { ...API.cabecalhos(), "Content-Type": "application/json" }, body: JSON.stringify({ db_id: r.id }) }).catch(() => undefined);
  }

  trocarEscopoDaTarja(r: Reg): void {
    r.meta = { ...r.meta, escopo: (r.meta.escopo ?? "serie") === "serie" ? "imagem" : "serie" };
    this.redesenhar();
    void this.gravar(r);
  }

  // -------------------------------------------------------------- geometria
  private vpDe(q: Quadro): Types.IStackViewport | null {
    if (q.tipo !== "pilha") return null;
    const vp = this.g.viewport(this.g.quadros.indexOf(q)) as Types.IStackViewport | null;
    return vp?.getCurrentImageId ? vp : null;
  }

  private naImagem(vp: Types.IStackViewport, imageId: string, e: MouseEvent): P2 {
    const r = (vp.canvas as HTMLCanvasElement).getBoundingClientRect();
    const w = vp.canvasToWorld([e.clientX - r.left, e.clientY - r.top]);
    const p = csUtils.worldToImageCoords(imageId, w) as number[];
    return [p[0], p[1]];
  }

  private naTela(vp: Types.IStackViewport, imageId: string, p: P2): P2 {
    const c = vp.worldToCanvas(csUtils.imageToWorldCoords(imageId, p as never) as Types.Point3);
    return [c[0], c[1]];
  }

  private tamanho(imageId: string): [number, number] {
    const m = META.get(imageId);
    return [Number(API.valor(m || {}, "00280010") ?? 0), Number(API.valor(m || {}, "00280011") ?? 0)];
  }

  /** as tarjas que cobrem esta imagem: as dela e as da série com imagens do mesmo tamanho */
  tarjasDe(imageId: string): Reg[] {
    const p = partesDoImageId(imageId);
    if (!p) return [];
    const tam = this.tamanho(imageId).join("x");
    return this.regs.filter((r) => r.kind === "tarja" && r.series === p.series && (
      (r.sop === p.sop && r.quadro === p.quadro - 1) ||
      ((r.meta.escopo ?? "serie") === "serie" && (!Array.isArray(r.meta.tam) || (r.meta.tam as number[]).join("x") === tam))));
  }

  private ortoDe(imageId: string): Reg[] {
    const p = partesDoImageId(imageId);
    if (!p) return [];
    return this.regs.filter((r) => ORTO.has(r.kind) && r.sop === p.sop && r.quadro === p.quadro - 1);
  }

  // -------------------------------------------------------------- cliques
  private clique(e: MouseEvent, q: Quadro, f: Ferramenta): boolean {
    const vp = this.vpDe(q);
    const imageId = vp?.getCurrentImageId();
    if (!vp || !imageId || !partesDoImageId(imageId)) return false;
    const ip = this.naImagem(vp, imageId, e);
    if (f === "laser" || f === "traco" || f === "setatemp") {
      const ef: Efemero = { tipo: f === "setatemp" ? "seta" : f, imageId, pts: [ip, ip], cor: CORES[corAtual()], solto: null };
      if (ef.tipo === "laser") ef.pts = [ip];
      this.efemeros.push(ef);
      this.arrastar(vp, imageId, (p) => {
        if (ef.tipo === "seta") ef.pts[1] = p;
        else ef.pts.push(p);
        if (ef.tipo === "laser" && ef.pts.length > 60) ef.pts.shift();
      }, () => { ef.solto = performance.now(); });
      this.animar();
      return true;
    }
    if (f === "tarja") {
      const p = partesDoImageId(imageId)!;
      const r: Reg = { id: null, kind: "tarja", series: p.series, sop: p.sop, quadro: p.quadro - 1, pts: [ip, ip],
        meta: { escopo: "serie", tam: this.tamanho(imageId) } };
      this.regs.push(r);
      this.arrastar(vp, imageId, (pt) => { r.pts[1] = pt; }, () => {
        const [[x0, y0], [x1, y1]] = r.pts;
        if (Math.abs(x1 - x0) < 2 || Math.abs(y1 - y0) < 2) { this.regs = this.regs.filter((x) => x !== r); this.redesenhar(); return; }
        void this.gravar(r);
      });
      return true;
    }
    const kind = KIND_DA_FERR[f];
    if (kind && ORTO.has(kind)) {
      this.pontoGuiado(kind, imageId, ip);
      return true;
    }
    return false;
  }

  private pontoGuiado(kind: string, imageId: string, ip: P2): void {
    const p = partesDoImageId(imageId)!;
    let d = this.rascunho;
    if (d && (d.kind !== kind || d.series !== p.series)) d = null;
    if (d && d.imageId !== imageId) {
      if (OR.ENTRE_CORTES.has(kind)) { d.imageId = imageId; d.sop = p.sop; d.quadro = p.quadro - 1; } // o TT em outro corte
      else d = null;
    }
    if (!d) {
      d = { id: null, kind, series: p.series, sop: p.sop, quadro: p.quadro - 1, pts: [], meta: {}, imageId };
      this.rascunho = d;
    }
    d.pts.push(ip);
    if (OR.faltam(kind, d.pts.length) === null) {
      const { imageId: _i, ...r } = d;
      this.regs.push(r);
      this.rascunho = null;
      void this.gravar(r);
    }
    this.redesenhar();
  }

  /** Esc: desfaz a medida guiada pela metade e apaga o que é de apresentação. */
  cancelar(): boolean {
    const tinha = !!this.rascunho || this.efemeros.length > 0;
    this.rascunho = null;
    this.efemeros = [];
    this.redesenhar();
    return tinha;
  }

  private arrastar(vp: Types.IStackViewport, imageId: string, mover: (p: P2) => void, soltar: () => void): void {
    const mv = (ev: MouseEvent) => { mover(this.naImagem(vp, imageId, ev)); this.redesenhar(); };
    const up = () => {
      window.removeEventListener("mousemove", mv, true);
      window.removeEventListener("mouseup", up, true);
      soltar();
      this.redesenhar();
    };
    window.addEventListener("mousemove", mv, true);
    window.addEventListener("mouseup", up, true);
  }

  private animar(): void {
    if (this.anim) return;
    const passo = () => {
      const agora = performance.now();
      this.efemeros = this.efemeros.filter((e) => opacidade(e, agora) > 0);
      this.redesenhar();
      this.anim = this.efemeros.length ? requestAnimationFrame(passo) : 0;
    };
    this.anim = requestAnimationFrame(passo);
  }

  // -------------------------------------------------------------- o que está debaixo do ponto (menu)
  regNoPonto(q: Quadro, x: number, y: number): Reg | null {
    const vp = this.vpDe(q);
    const imageId = vp?.getCurrentImageId();
    if (!vp || !imageId) return null;
    const r = (vp.canvas as HTMLCanvasElement).getBoundingClientRect();
    const cx = x - r.left, cy = y - r.top;
    const tela = (p: P2) => this.naTela(vp, imageId, p);
    const perto = (a: P2, b: P2) => {
      const dx = b[0] - a[0], dy = b[1] - a[1], L = dx * dx + dy * dy;
      const t = L ? Math.max(0, Math.min(1, ((cx - a[0]) * dx + (cy - a[1]) * dy) / L)) : 0;
      return Math.hypot(cx - (a[0] + t * dx), cy - (a[1] + t * dy)) <= 7;
    };
    for (const g of [...this.ortoDe(imageId)].reverse()) {
      const pts = g.pts.map(tela);
      if (pts.some((p) => Math.hypot(p[0] - cx, p[1] - cy) <= 8)) return g;
      if (OR.segmentos(g.kind, pts.length).some(([i, j]) => perto(pts[i], pts[j]))) return g;
    }
    for (const t of [...this.tarjasDe(imageId)].reverse()) {
      const [a, b] = [tela(t.pts[0]), tela(t.pts[1])];
      if (cx >= Math.min(a[0], b[0]) - 4 && cx <= Math.max(a[0], b[0]) + 4 && cy >= Math.min(a[1], b[1]) - 4 && cy <= Math.max(a[1], b[1]) + 4) return t;
    }
    return null;
  }

  /** os itens do menu do botão direito que são daqui: a tarja ou a medida ortopédica sob o ponto, a imagem-chave */
  itensDoMenu(q: Quadro, x: number, y: number): ItemMenu[] {
    const out: ItemMenu[] = [];
    const r = this.regNoPonto(q, x, y);
    if (r?.kind === "tarja") {
      out.push({ titulo: tr("Tarja") } as ItemMenu,
        { rotulo: tr("A tarja vale para toda a série (imagens do mesmo tamanho)"), marcado: (r.meta.escopo ?? "serie") === "serie",
          acao: () => this.trocarEscopoDaTarja(r) },
        { rotulo: tr("Apagar a tarja"), perigo: true, acao: () => void this.apagar(r) }, { separador: true } as ItemMenu);
    } else if (r) {
      const vp = this.vpDe(q);
      const sp = vp ? escala(vp.getCurrentImageId(), r.pts).sp : null;
      out.push({ titulo: `${tr(OR.NOMES[r.kind])} · ${OR.rotulos(r.kind, r.pts, sp, r.meta, tr)[0] || ""}` } as ItemMenu,
        { rotulo: tr("Apagar esta medida"), perigo: true, acao: () => void this.apagar(r) }, { separador: true } as ItemMenu);
    }
    const vp = this.vpDe(q);
    const id = vp?.getCurrentImageId();
    const p = id ? partesDoImageId(id) : null;
    if (id && p) {
      out.push({ rotulo: tr("Imagem-chave"), marcado: this.chaves.has(`${p.sop}|${p.quadro - 1}`),
        acao: () => void this.alternarChave(id) });
    }
    return out;
  }

  // -------------------------------------------------------------- marcas da série (barra de posição)
  marcas(q: Quadro): Map<number, Set<keyof typeof COR_MARCA>> {
    const out = new Map<number, Set<keyof typeof COR_MARCA>>();
    const ids = q.serie?.imageIds || [];
    if (!ids.length) return out;
    const idx = new Map<string, number>();
    ids.forEach((id, i) => { const p = partesDoImageId(id); if (p) idx.set(`${p.sop}|${p.quadro - 1}`, i); });
    const por = new Map(ids.map((id, i) => [id, i]));
    const add = (i: number | undefined, t: keyof typeof COR_MARCA) => {
      if (i === undefined) return;
      if (!out.has(i)) out.set(i, new Set());
      out.get(i)!.add(t);
    };
    for (const k of this.chaves) add(idx.get(k), "chave");
    for (const a of csTools.annotation.state.getAllAnnotations()) {
      const md = a.metadata as { referencedImageId?: string; volumeId?: string; toolName?: string };
      if (md.referencedImageId && !md.volumeId) add(por.get(md.referencedImageId), "medida");
    }
    for (const r of this.regs) if (ORTO.has(r.kind)) add(idx.get(`${r.sop}|${r.quadro}`), "medida");
    for (const k of this.refsIA()) add(idx.get(k), "ia");
    return out;
  }

  /** pula para a próxima (+1) ou a anterior (−1) imagem marcada; devolve o índice ou null */
  irParaMarca(q: Quadro, direcao: number): number | null {
    const vp = this.vpDe(q);
    if (!vp) return null;
    const atual = vp.getCurrentImageIdIndex();
    const ms = [...this.marcas(q).keys()].sort((a, b) => a - b);
    const alvo = direcao > 0 ? ms.find((i) => i > atual) : [...ms].reverse().find((i) => i < atual);
    if (alvo === undefined) return null;
    void vp.setImageIdIndex(alvo);
    return alvo;
  }

  private barra(q: Quadro): void {
    const cel = q.el.parentElement;
    if (!cel) return;
    let b = cel.querySelector<HTMLDivElement>(".posbar");
    const n = q.serie?.imageIds.length || 0;
    const vp = this.vpDe(q);
    if (!vp || n < 2) { b?.remove(); return; }
    if (!b) {
      b = document.createElement("div");
      b.className = "posbar";
      cel.append(b);
    }
    const atual = vp.getCurrentImageIdIndex();
    const marcas = this.marcas(q);
    const chave = `${n}|${atual}|${[...marcas].map(([i, s]) => `${i}${[...s].join("")}`).join(",")}`;
    if (b.dataset.chave === chave) return;
    b.dataset.chave = chave;
    b.replaceChildren();
    const trilho = document.createElement("div");
    trilho.className = "trilho-pos";
    const pos = (i: number) => `${((i + 0.5) / n) * 100}%`;
    const cursor = document.createElement("div");
    cursor.className = "cursor-pos";
    cursor.style.top = pos(atual);
    for (const [i, tipos] of marcas) {
      ([...tipos] as (keyof typeof COR_MARCA)[]).forEach((t, k) => {
        const m = document.createElement("div");
        m.className = `marca-pos ${t}`;
        m.style.top = pos(i);
        m.style.right = `${k * 4}px`;
        m.style.background = COR_MARCA[t];
        m.title = `${tr({ chave: "Imagem-chave", medida: "Medida", ia: "IA" }[t])} · ${tr("Im")} ${i + 1}`;
        m.onmousedown = (e) => { e.stopPropagation(); e.preventDefault(); void vp.setImageIdIndex(i); };
        trilho.append(m);
      });
    }
    trilho.append(cursor);
    trilho.onmousedown = (e) => {
      if (e.button !== 0) return;
      e.stopPropagation(); e.preventDefault();
      const r = trilho.getBoundingClientRect();
      void vp.setImageIdIndex(Math.max(0, Math.min(n - 1, Math.floor(((e.clientY - r.top) / r.height) * n))));
    };
    b.append(trilho);
    if (marcas.size) {
      const seta = (txt: string, d: number, titulo: string) => {
        const s = document.createElement("button");
        s.type = "button";
        s.className = "seta-pos";
        s.textContent = txt;
        s.title = tr(titulo);
        s.onmousedown = (e) => { e.stopPropagation(); e.preventDefault(); this.irParaMarca(q, d); };
        return s;
      };
      b.append(seta("▲", -1, "Marca anterior (imagem-chave, medida ou IA)"), seta("▼", 1, "Próxima marca (imagem-chave, medida ou IA)"));
    }
  }

  // -------------------------------------------------------------- desenho
  redesenhar(): void {
    for (const q of this.g.quadros) this.desenhar(q);
  }

  desenhar(q: Quadro): void {
    if (q.serie && q.tipo === "pilha") void this.carregar(q.serie.series);
    this.barra(q);
    const cel = q.el.parentElement;
    if (!cel) return;
    const vp = this.vpDe(q);
    const imageId = vp?.getCurrentImageId();
    let c = cel.querySelector<HTMLCanvasElement>("canvas.camada-extra");
    if (!vp || !imageId) { if (c) c.getContext("2d")!.clearRect(0, 0, c.width, c.height); return; }
    if (!c) {
      c = document.createElement("canvas");
      c.className = "camada-extra";
      (cel.querySelector("canvas.camada-ov") || q.el).after(c);
    }
    const ctx = c.getContext("2d")!;
    const w = q.el.clientWidth, h = q.el.clientHeight, dpr = window.devicePixelRatio || 1;
    if (c.width !== Math.round(w * dpr) || c.height !== Math.round(h * dpr)) { c.width = Math.round(w * dpr); c.height = Math.round(h * dpr); }
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, c.width, c.height);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const tela = (p: P2) => this.naTela(vp, imageId, p);
    let n = 0;
    // tarjas: pretas (a imagem sai assim na cópia e, no servidor, na saída anonimizada)
    for (const t of this.tarjasDe(imageId)) {
      const [x0, y0] = t.pts[0], [x1, y1] = t.pts[1];
      const cs = ([[x0, y0], [x1, y0], [x1, y1], [x0, y1]] as P2[]).map(tela);
      ctx.beginPath();
      cs.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
      ctx.closePath();
      ctx.fillStyle = "#000";
      ctx.fill();
      if (t.id === null) { ctx.setLineDash([5, 4]); ctx.strokeStyle = "rgb(255, 230, 80)"; ctx.lineWidth = 1.5; ctx.stroke(); ctx.setLineDash([]); }
      n++;
    }
    // ortopedia (as gravadas e o rascunho)
    const p = partesDoImageId(imageId)!;
    const guiadas: Reg[] = [...this.ortoDe(imageId)];
    const d = this.rascunho;
    if (d && d.series === p.series && (d.imageId === imageId || OR.ENTRE_CORTES.has(d.kind))) guiadas.push(d);
    ctx.font = "12px ui-monospace, Consolas, monospace";
    for (const g of guiadas) {
      const pts = g.pts.map(tela);
      const cor = g === d ? "rgb(255, 230, 80)" : "rgb(80, 255, 120)";
      ctx.strokeStyle = cor; ctx.lineWidth = 2;
      for (const [i, j] of OR.segmentos(g.kind, pts.length)) {
        ctx.beginPath(); ctx.moveTo(...pts[i]); ctx.lineTo(...pts[j]); ctx.stroke();
      }
      for (const [x, y] of pts) { ctx.beginPath(); ctx.arc(x, y, 3, 0, Math.PI * 2); ctx.stroke(); }
      const sp = escala(imageId, g.pts).sp;
      const linhas = OR.rotulos(g.kind, g.pts, sp, g.meta, tr);
      const anc = pts[pts.length - 1] || [10, 20];
      const x = Math.max(4, Math.min(anc[0] + 8, w - 4 - Math.max(...linhas.map((l) => ctx.measureText(l).width))));
      let y = Math.max(14, Math.min(anc[1] - 6, h - 4 - 15 * (linhas.length - 1)));
      for (const l of linhas) {
        ctx.fillStyle = "#000"; ctx.fillText(l, x + 1, y + 1);
        ctx.fillStyle = cor; ctx.fillText(l, x, y);
        y += 15;
      }
      n++;
    }
    // apresentação
    const agora = performance.now();
    for (const e of this.efemeros) {
      if (e.imageId !== imageId) continue;
      const a = opacidade(e, agora);
      if (a <= 0) continue;
      const pts = e.pts.map(tela);
      ctx.globalAlpha = a;
      ctx.strokeStyle = e.cor; ctx.fillStyle = e.cor; ctx.lineWidth = 3; ctx.lineCap = "round"; ctx.lineJoin = "round";
      if (e.tipo === "laser") {
        const ult = pts[pts.length - 1];
        const rastro = pts.slice(-12);
        for (let i = 1; i < rastro.length; i++) {
          ctx.globalAlpha = a * (i / rastro.length) * 0.6;
          ctx.beginPath(); ctx.moveTo(...rastro[i - 1]); ctx.lineTo(...rastro[i]); ctx.stroke();
        }
        ctx.globalAlpha = a;
        ctx.beginPath(); ctx.arc(ult[0], ult[1], 7, 0, Math.PI * 2); ctx.fill();
        ctx.globalAlpha = a * 0.35;
        ctx.beginPath(); ctx.arc(ult[0], ult[1], 14, 0, Math.PI * 2); ctx.fill();
      } else if (pts.length >= 2) {
        ctx.beginPath();
        pts.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
        ctx.stroke();
        if (e.tipo === "seta") {
          const [[x0, y0], [x1, y1]] = [pts[0], pts[pts.length - 1]];
          const ang = Math.atan2(y1 - y0, x1 - x0), L = 14;
          ctx.beginPath();
          ctx.moveTo(x1, y1); ctx.lineTo(x1 - L * Math.cos(ang - 0.45), y1 - L * Math.sin(ang - 0.45));
          ctx.moveTo(x1, y1); ctx.lineTo(x1 - L * Math.cos(ang + 0.45), y1 - L * Math.sin(ang + 0.45));
          ctx.stroke();
        }
      }
      ctx.globalAlpha = 1;
      n++;
    }
    c.dataset.desenhados = String(n);
  }
}
