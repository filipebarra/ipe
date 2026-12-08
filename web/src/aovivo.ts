// 0.100.178: compartilhar ao vivo (como o Live Share do MedDream). Quem apresenta abre uma sala para o exame; o que vai
// para os convidados é o estado da tela (layout, série de cada quadro, corte, câmera, janela, quadro ativo, laser/traço/
// seta e a versão das medidas), nunca vídeo: cada convidado carrega as imagens do servidor e vê com qualidade de
// diagnóstico. O convidado segue (padrão) ou fica livre; quem abriu passa a palavra a um convidado e a retoma.
// O servidor (central/aovivo.py) guarda só o último estado e o repassa por um fluxo de eventos.

import { type Types } from "@cornerstonejs/core";

import * as API from "./api";
import { type Extras } from "./extras";
import { tr } from "./i18n";
import { versaoMedidas } from "./medidas";
import { type Grade, type Plano, type Tipo } from "./visor";

type V3 = [number, number, number];
interface QuadroVivo {
  s: string; st: string; t: Tipo; p: Plano; i: number | null;
  cam: { fp: V3; pos: V3; ps: number; up: V3 } | null; voi: [number, number] | null; inv: boolean;
}
interface EstadoVivo { l: number; c: number; a: number; q: QuadroVivo[]; ef: ReturnType<Extras["efemerosParaEnviar"]>; mv: number; xv: number }
interface Participante { pid: string; nome: string; mao: boolean }
interface Sala {
  sala: string; study: string; dono: string; dono_nome: string; controlador: string; versao: number; fechada: boolean;
  participantes: Participante[]; pid?: string; estado?: EstadoVivo | null;
}

/** O que a tela do exame empresta à sessão. */
export interface Palco {
  g: Grade; study: string; ex: Extras; barra: HTMLElement;
  mostrar(series: string, i: number, study: string): Promise<void>;
  recarregarMedidas(): Promise<void>;
  aviso(t: string): void;
  /** a tela do exame ainda é esta (o médico não saiu dela) */
  vivo(): boolean;
  podeConvidar: boolean;
}

const PENDENTE = "ipe.web.aovivo";
/** convite guardado para depois de abrir o exame (#/aovivo/<sala> ou o link de convidado) */
export function guardarConvite(sala: string): void {
  try { sessionStorage.setItem(PENDENTE, sala); } catch { /* sem armazenamento */ }
}
export function conviteGuardado(): string {
  try { return sessionStorage.getItem(PENDENTE) || ""; } catch { return ""; }
}
export function esquecerConvite(): void {
  try { sessionStorage.removeItem(PENDENTE); } catch { /* sem armazenamento */ }
}

async function pedir<T>(acao: string, corpo?: unknown, q: Record<string, string> = {}): Promise<T> {
  const qs = Object.keys(q).length ? `?${new URLSearchParams(q)}` : "";
  const r = await API.pedir(`${location.origin}/api/web/aovivo/${acao}${qs}`, corpo === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error((j as { error?: string }).error || `${r.status}`);
  return j as T;
}

export async function salasDoExame(study: string): Promise<Sala[]> {
  return (await pedir<{ salas: Sala[] }>("salas", undefined, { study }).catch(() => ({ salas: [] }))).salas;
}

export async function infoDaSala(sala: string): Promise<{ sala: string; study: string; dono_nome: string }> {
  return pedir("info", undefined, { sala });
}

const r3 = (v: number) => Math.round(v * 1000) / 1000;
const v3 = (v: ArrayLike<number> | undefined): V3 => [r3(Number(v?.[0] ?? 0)), r3(Number(v?.[1] ?? 0)), r3(Number(v?.[2] ?? 0))];

export class AoVivo {
  sala!: Sala;
  pid = "";
  modo: "seguir" | "livre" = "seguir";
  private ultimo: EstadoVivo | null = null;
  private enviado = "";
  private enviadoEm = 0;
  private timer = 0;
  private fluxo: AbortController | null = null;
  private aplicando = false;
  private pendente: EstadoVivo | null = null;
  private mv = -1;
  private xv = -1;
  private encerrada = false;
  private aoSair = () => this.sair(true);

  private constructor(private p: Palco) {}

  get souDono(): boolean { return this.pid === this.sala.dono; }
  get comAPalavra(): boolean { return this.pid === this.sala.controlador; }

  /** abre a sala para o exame aberto (quem apresenta) */
  static async criar(p: Palco): Promise<AoVivo> {
    const v = new AoVivo(p);
    const r = await pedir<Sala>("criar", { study: p.study });
    v.sala = r;
    v.pid = r.pid || "";
    v.comecar();
    p.aviso(tr("Sessão ao vivo aberta. Copie o convite e mande a quem vai assistir."));
    return v;
  }

  /** entra na sala de outra pessoa (convidado) */
  static async entrar(p: Palco, sala: string): Promise<AoVivo> {
    const v = new AoVivo(p);
    const r = await pedir<Sala>("entrar", { sala });
    v.sala = r;
    v.pid = r.pid || "";
    v.comecar();
    if (r.estado) void v.aplicar(r.estado);
    p.aviso(`${tr("Você entrou na sessão ao vivo de")} ${r.dono_nome}.`);
    return v;
  }

  private comecar(): void {
    (window as unknown as Record<string, unknown>).__ipeAoVivo = this;
    this.timer = window.setInterval(() => this.tique(), 150);
    window.addEventListener("pagehide", this.aoSair);
    void this.ouvir();
    this.desenharBarra();
  }

  // -------------------------------------------------------------- o fluxo de eventos (fetch: o token vai no cabeçalho)
  private async ouvir(): Promise<void> {
    let espera = 500;
    while (!this.encerrada) {
      this.fluxo = new AbortController();
      try {
        const r = await fetch(`${location.origin}/api/web/aovivo/ouvir?${new URLSearchParams({ sala: this.sala.sala, pid: this.pid })}`,
          { headers: API.cabecalhos(), signal: this.fluxo.signal, cache: "no-store" });
        if (r.status === 404 || r.status === 403) { this.fim(tr("A sessão ao vivo terminou.")); return; }
        if (!r.ok || !r.body) throw new Error(String(r.status));
        espera = 500;
        const leitor = r.body.getReader();
        const dec = new TextDecoder();
        let buf = "";
        for (;;) {
          const { value, done } = await leitor.read();
          if (done) break;
          buf += dec.decode(value, { stream: true });
          let k: number;
          while ((k = buf.indexOf("\n\n")) >= 0) {
            const bloco = buf.slice(0, k);
            buf = buf.slice(k + 2);
            let tipo = "", dados = "";
            for (const l of bloco.split("\n")) {
              if (l.startsWith("event: ")) tipo = l.slice(7);
              else if (l.startsWith("data: ")) dados += l.slice(6);
            }
            if (tipo) this.evento(tipo, dados ? JSON.parse(dados) : null);
            if (this.encerrada) return;
          }
        }
      } catch (e) {
        if (this.encerrada || (e as Error).name === "AbortError") return;
      }
      await new Promise((ok) => setTimeout(ok, espera));
      espera = Math.min(5000, espera * 2);
    }
  }

  private evento(tipo: string, d: unknown): void {
    if (tipo === "sala") {
      const antes = this.sala.controlador;
      this.sala = { ...this.sala, ...(d as Sala) };
      if (antes !== this.sala.controlador) {
        if (this.comAPalavra) this.p.aviso(tr("Você está com a palavra: os outros seguem a sua tela."));
        else if (this.ultimo && this.modo === "seguir") void this.aplicar(this.ultimo);
        this.enviado = "";
      }
      this.desenharBarra();
    } else if (tipo === "estado") {
      const e = d as { controlador: string; estado: EstadoVivo };
      if (e.controlador === this.pid) return;                       // é o meu
      this.ultimo = e.estado;
      if (this.modo === "seguir") void this.aplicar(e.estado);
    } else if (tipo === "fim") {
      const m = (d as { motivo?: string } | null)?.motivo || "";
      this.fim(m ? `${tr("A sessão ao vivo terminou")}: ${tr(m)}.` : tr("A sessão ao vivo terminou."));
    }
  }

  private fim(msg: string): void {
    if (this.encerrada) return;
    this.encerrada = true;
    this.parar();
    this.p.aviso(msg);
  }

  private parar(): void {
    window.clearInterval(this.timer);
    window.removeEventListener("pagehide", this.aoSair);
    this.fluxo?.abort();
    this.p.barra.replaceChildren();
    this.p.barra.hidden = true;
    requestAnimationFrame(() => this.p.g.redimensionar());     // a barra saiu: os quadros ganham a altura dela
    if ((window as unknown as Record<string, unknown>).__ipeAoVivo === this) delete (window as unknown as Record<string, unknown>).__ipeAoVivo;
  }

  // -------------------------------------------------------------- quem apresenta: o estado da tela
  capturar(): EstadoVivo {
    const g = this.p.g;
    const q: QuadroVivo[] = g.quadros.map((x, i) => {
      const vp = g.viewport(i) as (Types.IStackViewport & Types.IViewport) | null;
      let cam: QuadroVivo["cam"] = null, voi: [number, number] | null = null, inv = false, idx: number | null = null;
      try {
        const c = vp?.getCamera();
        if (c?.focalPoint && c.position) cam = { fp: v3(c.focalPoint), pos: v3(c.position), ps: r3(Number(c.parallelScale || 0)), up: v3(c.viewUp) };
        const pr = vp?.getProperties?.() as { voiRange?: { lower: number; upper: number }; invert?: boolean } | undefined;
        if (pr?.voiRange) voi = [r3(pr.voiRange.lower), r3(pr.voiRange.upper)];
        inv = !!pr?.invert;
        if (x.tipo === "pilha" && vp?.getCurrentImageIdIndex) idx = vp.getCurrentImageIdIndex();
      } catch { /* quadro ainda montando */ }
      return { s: x.serie?.series || "", st: x.serie?.study || "", t: x.tipo, p: x.plano, i: idx, cam, voi, inv };
    });
    return { l: g.linhas, c: g.colunas, a: g.ativo, q, ef: this.p.ex.efemerosParaEnviar(), mv: versaoMedidas(), xv: this.p.ex.versao };
  }

  private tique(): void {
    if (!this.p.vivo()) { this.sair(true); return; }
    const agora = performance.now();
    if (this.comAPalavra) {
      const e = this.capturar();
      const s = JSON.stringify(e);
      if (s !== this.enviado || agora - this.enviadoEm > 5000) {
        this.enviado = s;
        this.enviadoEm = agora;
        void pedir("estado", { sala: this.sala.sala, pid: this.pid, estado: e }).catch(() => { this.enviado = ""; });
      }
    } else if (this.souDono && agora - this.enviadoEm > 10000) {   // o sinal de vida de quem abriu
      this.enviadoEm = agora;
      void pedir("estado", { sala: this.sala.sala, pid: this.pid }).catch(() => undefined);
    }
  }

  // -------------------------------------------------------------- convidado: aplicar o estado
  async aplicar(e: EstadoVivo): Promise<void> {
    if (this.aplicando) { this.pendente = e; return; }
    this.aplicando = true;
    const g = this.p.g;
    try {
      if (g.linhas !== e.l || g.colunas !== e.c) g.montar(e.l, e.c);
      for (let i = 0; i < e.q.length && i < g.quadros.length; i++) {
        const qs = e.q[i];
        const q = g.quadros[i];
        if (qs.s && q.serie?.series !== qs.s) await this.p.mostrar(qs.s, i, qs.st || this.p.study);
        if (!q.serie) continue;
        if (qs.t === "pilha" && q.tipo !== "pilha") g.mudarPlano(i, null);
        else if (qs.t === "plano" && (q.tipo !== "plano" || q.plano !== qs.p)) g.mudarPlano(i, qs.p);
        else if (qs.t === "mip" && q.tipo !== "mip") g.mudarParaMip(i);
        const vp = g.viewport(i) as (Types.IStackViewport & Types.IViewport) | null;
        if (!vp) continue;
        try {
          if (q.tipo === "pilha" && qs.i !== null && vp.getCurrentImageIdIndex?.() !== qs.i) await vp.setImageIdIndex(qs.i);
          if (qs.voi) vp.setProperties({ voiRange: { lower: qs.voi[0], upper: qs.voi[1] }, invert: qs.inv });
          if (qs.cam) {
            vp.setCamera({ focalPoint: qs.cam.fp as Types.Point3, position: qs.cam.pos as Types.Point3,
              parallelScale: qs.cam.ps, viewUp: qs.cam.up as Types.Point3 });
          }
          vp.render();
        } catch { /* a imagem ainda está chegando: o próximo estado acerta */ }
      }
      if (e.a !== g.ativo && e.a < g.quadros.length) g.ativar(e.a);
      this.p.ex.receberEfemeros(e.ef);
      if (e.mv !== this.mv) { this.mv = e.mv; void this.p.recarregarMedidas(); }
      if (e.xv !== this.xv) { const primeira = this.xv < 0; this.xv = e.xv; if (!primeira) this.p.ex.recarregar(); }
    } finally {
      this.aplicando = false;
      const pend = this.pendente;
      this.pendente = null;
      if (pend && this.modo === "seguir" && !this.comAPalavra) void this.aplicar(pend);
    }
  }

  // -------------------------------------------------------------- ações
  seguir(on: boolean): void {
    this.modo = on ? "seguir" : "livre";
    if (on && this.ultimo) void this.aplicar(this.ultimo);
    this.desenharBarra();
  }

  async pedirAPalavra(on: boolean): Promise<void> {
    await pedir("controle", { sala: this.sala.sala, pid: this.pid, mao: on }).catch((e) => this.p.aviso(String(e.message)));
  }

  async passarAPalavra(para: string): Promise<void> {
    await pedir("controle", { sala: this.sala.sala, pid: this.pid, para }).catch((e) => this.p.aviso(String(e.message)));
  }

  conviteInterno(): string {
    return `${location.origin}${location.pathname}#/aovivo/${this.sala.sala}`;
  }

  async conviteExterno(horas = 4): Promise<string> {
    const r = await pedir<{ caminho: string }>("convite", { sala: this.sala.sala, pid: this.pid, horas });
    return `${location.origin}${location.pathname}${r.caminho}`;
  }

  sair(silencioso = false): void {
    if (this.encerrada) return;
    this.encerrada = true;
    const corpo = JSON.stringify({ sala: this.sala.sala, pid: this.pid });
    void fetch(`${location.origin}/api/web/aovivo/sair`, { method: "POST", keepalive: true,
      headers: { ...API.cabecalhos(), "Content-Type": "application/json" }, body: corpo }).catch(() => undefined);
    this.parar();
    if (!silencioso) this.p.aviso(this.souDono ? tr("Sessão ao vivo encerrada.") : tr("Você saiu da sessão ao vivo."));
  }

  // -------------------------------------------------------------- a barra
  private async copiar(texto: string, ok: string): Promise<void> {
    try { await navigator.clipboard.writeText(texto); this.p.aviso(ok); } catch { window.prompt(tr("Copie o endereço:"), texto); }
  }

  desenharBarra(): void {
    const b = this.p.barra;
    if (b.hidden) requestAnimationFrame(() => this.p.g.redimensionar());   // a barra entrou: os quadros encolhem
    b.hidden = false;
    const botao = (t: string, f: () => void, cls = "") => {
      const x = document.createElement("button");
      x.type = "button";
      x.textContent = tr(t);
      if (cls) x.className = cls;
      x.onclick = f;
      return x;
    };
    const span = (t: string, cls = "") => { const x = document.createElement("span"); x.textContent = t; if (cls) x.className = cls; return x; };
    const outros = this.sala.participantes.filter((x) => x.pid !== this.pid);
    const comAPalavra = this.sala.participantes.find((x) => x.pid === this.sala.controlador);
    const itens: HTMLElement[] = [span("●", "aovivo-ponto"), span(this.souDono ? tr("Ao vivo") : `${tr("Ao vivo com")} ${this.sala.dono_nome}`, "aovivo-titulo")];
    itens.push(span(`${outros.length} ${tr(outros.length === 1 ? "participante" : "participantes")}`, "aovivo-n"));
    if (comAPalavra && comAPalavra.pid !== this.sala.dono) itens.push(span(`${tr("Com a palavra")}: ${comAPalavra.pid === this.pid ? tr("você") : comAPalavra.nome}`, "aovivo-palavra"));
    if (this.souDono) {
      itens.push(botao("Copiar convite", () => void this.copiar(this.conviteInterno(), tr("Convite copiado: quem tem login no Ipê abre e entra na sessão."))));
      if (this.p.podeConvidar) {
        itens.push(botao("Link para quem não tem login", () => void this.conviteExterno().then((u) =>
          this.copiar(u, tr("Link de convidado copiado (só ver, vale 4 horas e é revogado quando a sessão termina)."))).catch((e) => this.p.aviso(String(e.message)))));
      }
      const sel = document.createElement("select");
      sel.className = "aovivo-palavra-sel";
      sel.title = tr("Passar a palavra: a pessoa escolhida passa a conduzir e todos seguem a tela dela");
      const op = (v: string, t: string) => { const o = document.createElement("option"); o.value = v; o.textContent = t; return o; };
      sel.append(op(this.pid, tr("Palavra: comigo")), ...outros.map((x) => op(x.pid, `${tr("Palavra")}: ${x.nome}${x.mao ? " ✋" : ""}`)));
      sel.value = this.sala.controlador;
      sel.onchange = () => void this.passarAPalavra(sel.value);
      itens.push(sel);
      itens.push(botao("Encerrar", () => this.sair(), "perigo"));
    } else {
      if (!this.comAPalavra) {
        itens.push(botao(this.modo === "seguir" ? "Seguindo (clique para ficar livre)" : "Livre (clique para seguir)",
          () => this.seguir(this.modo !== "seguir"), this.modo === "seguir" ? "ligado" : ""));
        const eu = this.sala.participantes.find((x) => x.pid === this.pid);
        itens.push(botao(eu?.mao ? "Baixar a mão" : "Pedir a palavra", () => void this.pedirAPalavra(!eu?.mao)));
      }
      itens.push(botao("Sair", () => this.sair()));
    }
    if (outros.length) {
      const lista = span(outros.map((x) => `${x.nome}${x.mao ? " ✋" : ""}`).join(", "), "aovivo-lista");
      itens.push(lista);
    }
    b.replaceChildren(...itens);
  }
}
