// 0.100.178: as medidas ortopédicas do Ipê (imaging/ortopedia.py), as mesmas contas no navegador. Pontos guiados: o
// médico clica um de cada vez e o rótulo diz qual é o próximo. Tudo em mm (o espaçamento entra antes do ângulo).

type P2 = [number, number];
type Esp = [number, number] | null;

export const PONTOS: Record<string, string[]> = {
  tttg: ["linha condilar posterior: côndilo medial", "linha condilar posterior: côndilo lateral",
    "fundo do sulco troclear (TG)", "tuberosidade tibial (TT)"],
  membro: ["centro da cabeça femoral", "centro do joelho", "centro do tornozelo (tálus)",
    "linha articular do fêmur: côndilo medial", "linha articular do fêmur: côndilo lateral",
    "platô tibial: borda medial", "platô tibial: borda lateral"],
  hto: ["centro da cabeça femoral", "centro do tornozelo (tálus)", "platô tibial: borda medial",
    "platô tibial: borda lateral", "ponto de dobradiça (lateral)", "início do corte (cortical medial)"],
  arco_pe: ["calcâneo: ponto mais baixo da tuberosidade", "calcâneo: ponto ântero-inferior",
    "ponto mais baixo da articulação talonavicular", "sesamoide do 1º metatarso (ponto mais baixo)"],
  balanco: ["centro do corpo de C7", "S1: canto póstero-superior", "S1: canto ântero-superior",
    "centro das cabeças femorais (ponto médio)"],
};
export const NOMES: Record<string, string> = {
  tttg: "TT-TG", membro: "Eixos do membro inferior", hto: "Osteotomia tibial alta (Miniaci)",
  arco_pe: "Arco do pé (pé plano)", balanco: "Equilíbrio sagital da coluna",
};
/** medidas cujos pontos podem vir de cortes diferentes da mesma série */
export const ENTRE_CORTES = new Set(["tttg"]);
const FUJISAWA = 0.625;

const mm = (p: P2, sp: Esp): P2 => { const [rs, cs] = sp || [1, 1]; return [p[0] * cs, p[1] * rs]; };
const sub = (a: P2, b: P2): P2 => [a[0] - b[0], a[1] - b[1]];
const norma = (v: P2) => Math.hypot(v[0], v[1]);
const cruz = (a: P2, b: P2) => a[0] * b[1] - a[1] * b[0];
function ang(v1: P2, v2: P2): number {
  const n = norma(v1) * norma(v2);
  if (!n) return 0;
  return (Math.acos(Math.max(-1, Math.min(1, (v1[0] * v2[0] + v1[1] * v2[1]) / n))) * 180) / Math.PI;
}
function distReta(p: P2, a: P2, b: P2): number {
  const d = sub(b, a), n = norma(d);
  return n ? Math.abs(cruz(d, sub(p, a))) / n : norma(sub(p, a));
}

export function faltam(kind: string, n: number): string | null {
  const nomes = PONTOS[kind] || [];
  return n < nomes.length ? nomes[n] : null;
}

export function segmentos(kind: string, n: number): [number, number][] {
  const s: Record<string, [number, number][]> = {
    tttg: [[0, 1], [2, 3]], membro: [[0, 1], [1, 2], [0, 2], [3, 4], [5, 6]],
    hto: [[0, 1], [2, 3], [4, 5], [4, 1]], arco_pe: [[0, 2], [2, 3], [0, 3], [0, 1]], balanco: [[1, 2], [3, 1], [3, 2]],
  };
  return (s[kind] || []).filter(([i, j]) => i < n && j < n);
}

export type Resultado = Record<string, number | string | null>;

export function calcular(kind: string, pts: P2[], sp: Esp, meta: Record<string, unknown> = {}): Resultado | null {
  if (!PONTOS[kind] || pts.length < PONTOS[kind].length) return null;
  const q = pts.map((p) => mm(p, sp));
  if (kind === "tttg") {
    const [c1, c2, tg, tt] = q, u = sub(c2, c1), n = norma(u) || 1, d = sub(tt, tg);
    return { tttg_mm: Math.abs((d[0] * u[0] + d[1] * u[1]) / n) };
  }
  if (kind === "membro") {
    const [h, k, a, fm, fl, tm, tl] = q;
    const desvio = 180 - ang(sub(h, k), sub(a, k));
    const varo = cruz(sub(a, h), sub(k, h)) * cruz(sub(a, h), sub(fl, fm)) > 0;
    const jl = ang(sub(fl, fm), sub(tl, tm));
    return { hka: desvio, hka_tipo: desvio < 0.5 ? "neutro" : varo ? "varo" : "valgo", mad_mm: distReta(k, h, a),
      mad_lado: varo ? "medial" : "lateral", mldfa: ang(sub(h, k), sub(fl, fm)), mmpta: ang(sub(a, k), sub(tm, tl)),
      jlca: Math.min(jl, 180 - jl), femur_mm: norma(sub(k, h)), tibia_mm: norma(sub(a, k)), membro_mm: norma(sub(a, h)) };
  }
  if (kind === "hto") {
    const [h, a, pm, pl, dob, corte] = q;
    const alvo = Number(meta.alvo ?? FUJISAWA);
    const out: Resultado = { alvo_pct: alvo * 100 };
    const d0 = sub(pl, pm), e0 = sub(a, h), den = cruz(d0, e0);
    out.carga_pct = Math.abs(den) < 1e-9 ? null : (cruz(sub(h, pm), e0) / den) * 100;
    const w: P2 = [pm[0] + alvo * d0[0], pm[1] + alvo * d0[1]];
    const r = norma(sub(a, dob)), d = sub(w, h), dn = norma(d) || 1, u: P2 = [d[0] / dn, d[1] / dn];
    const f = sub(h, dob), b = f[0] * u[0] + f[1] * u[1], c = f[0] ** 2 + f[1] ** 2 - r * r, disc = b * b - c;
    if (disc < 0) { out.erro = "a linha pelo alvo não alcança o arco do tornozelo (confira a dobradiça)"; return out; }
    const s = -b + Math.sqrt(disc), a2: P2 = [h[0] + s * u[0], h[1] + s * u[1]];
    const alfa = ang(sub(a, dob), sub(a2, dob));
    out.correcao = alfa;
    out.cunha_mm = 2 * norma(sub(corte, dob)) * Math.sin((alfa * Math.PI) / 360);
    return out;
  }
  if (kind === "arco_pe") {
    const [c, ci, n, s] = q;
    return { costa_bartani: ang(sub(c, n), sub(s, n)), pitch: ang(sub(ci, c), sub(s, c)), altura_mm: distReta(n, c, s),
      comprimento_mm: norma(sub(s, c)) };
  }
  if (kind === "balanco") {
    const [c7, sp_, sa, fh] = q;
    const frente = sa[0] >= sp_[0] ? 1 : -1;
    const m: P2 = [(sp_[0] + sa[0]) / 2, (sp_[1] + sa[1]) / 2], placa = sub(sa, sp_);
    const ss = (Math.atan2(Math.abs(placa[1]), Math.abs(placa[0])) * 180) / Math.PI;
    const pt = fh[1] !== m[1] ? (Math.atan2((fh[0] - m[0]) * frente, fh[1] - m[1]) * 180) / Math.PI : 0;
    let normal: P2 = [-placa[1], placa[0]];
    if (normal[1] < 0) normal = [-normal[0], -normal[1]];
    return { sva_mm: (c7[0] - sp_[0]) * frente, ss, pt, pi: ang(normal, sub(fh, m)) };
  }
  return null;
}

const f1 = (v: unknown) => Number(v).toFixed(1);

/** O texto ao lado da medida: o próximo ponto a clicar ou os resultados (o mesmo do Ipê). */
export function rotulos(kind: string, pts: P2[], sp: Esp, meta: Record<string, unknown> = {}, tr: (s: string) => string = (s) => s): string[] {
  const prox = faltam(kind, pts.length);
  if (prox !== null) return [`${tr(NOMES[kind])}: ${tr("clique")} ${tr(prox)} (${pts.length + 1}/${PONTOS[kind].length})`];
  const r = calcular(kind, pts, sp, meta) || {};
  const un = sp ? "mm" : "px";
  if (kind === "tttg") {
    const v = Number(r.tttg_mm);
    const nota = sp && v >= 20 ? ` (${tr("aumentada: ≥ 20 mm")})` : sp && v >= 15 ? ` (${tr("limítrofe: 15–20 mm")})` : "";
    return [`TT-TG ${f1(v)} ${un}${nota}`];
  }
  if (kind === "membro") {
    return [r.hka_tipo !== "neutro" ? `HKA ${f1(r.hka)}° ${tr(String(r.hka_tipo))}` : `HKA 0° (${tr("neutro")})`,
      `MAD ${f1(r.mad_mm)} ${un} ${tr(String(r.mad_lado))}`,
      `mLDFA ${f1(r.mldfa)}°  mMPTA ${f1(r.mmpta)}°  JLCA ${f1(r.jlca)}°`,
      `${tr("Fêmur")} ${Number(r.femur_mm).toFixed(0)}  ${tr("Tíbia")} ${Number(r.tibia_mm).toFixed(0)}  ${tr("Membro")} ${Number(r.membro_mm).toFixed(0)} ${un}`];
  }
  if (kind === "hto") {
    const out: string[] = [];
    if (r.carga_pct !== null && r.carga_pct !== undefined) out.push(`${tr("Linha de carga hoje")}: ${Number(r.carga_pct).toFixed(0)}% ${tr("do platô (medial → lateral)")}`);
    if (r.erro) return [...out, `HTO: ${tr(String(r.erro))}`];
    out.push(`${tr("Correção")} ${f1(r.correcao)}° (${tr("alvo")} ${f1(r.alvo_pct)}%)`);
    out.push(`${tr("Abertura da cunha")} ${f1(r.cunha_mm)} ${un}`);
    return out;
  }
  if (kind === "arco_pe") {
    const cb = Number(r.costa_bartani);
    const nota = cb > 130 ? ` (${tr("pé plano > 130°")})` : cb < 115 ? ` (${tr("pé cavo < 115°")})` : "";
    return [`Costa-Bartani ${f1(cb)}°${nota}`, `${tr("Inclinação do calcâneo")} ${f1(r.pitch)}°`, `${tr("Altura do arco")} ${f1(r.altura_mm)} ${un}`];
  }
  if (kind === "balanco") {
    const sva = Number(r.sva_mm);
    return [`SVA ${sva >= 0 ? "+" : ""}${f1(sva)} ${un}${sp && sva > 50 ? ` (${tr("desequilíbrio > 50 mm")})` : ""}`,
      `PI ${f1(r.pi)}°  PT ${f1(r.pt)}°  SS ${f1(r.ss)}°`];
  }
  return [];
}
