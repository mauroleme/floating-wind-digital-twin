// Pede o estado uma vez por segundo e dá à cena o estado interpolado com ~2 s de atraso, para o movimento
// ficar suave entre amostras. O estado vem da fonte (fonte.js): /api/estado, ou a gravação sem API.
//
// O relógio de desenho (tDesenho, em segundos do gerador) anda com o relógio do browser e é puxado
// devagar para «amostra mais recente − 1 s + tempo desde que chegou». Fica assim sempre entre as duas
// últimas amostras; se elas deixarem de chegar, pára na última.

const PERIODO_MS = 1000;
const ATRASO_S = 1.0;          // atrás da amostra mais recente (que já vem ~1 s atrás do relógio)
const SEM_DADOS_S = 10;

export class Dados {
  constructor(config, fonte = null) {
    this.config = config;
    this.fonte = fonte;
    this.amostras = [];        // [{t, estado}] por ordem de t
    this.recebidaEm = 0;       // performance.now() da última amostra nova
    this.tDesenho = null;
    this.erro = null;
    this.pedidos = 0;
    this.falhas = 0;
    this._tipos = {};
    for (const [m, campos] of Object.entries(config.campos)) {
      this._tipos[m] = {};
      for (const [c, d] of Object.entries(campos)) this._tipos[m][c] = d.tipo;
    }
    this._profundidade = Object.fromEntries(Object.entries(config.tags).map(([m, t]) => [m, t.length]));
  }

  iniciar() {
    const ciclo = async () => {
      const inicio = performance.now();
      await this._pedir();
      setTimeout(ciclo, Math.max(50, PERIODO_MS - (performance.now() - inicio)));
    };
    ciclo();
  }

  async _pedir() {
    this.pedidos++;
    try {
      this.receber(this.fonte ? await this.fonte.estado() : await this._api());
      this.erro = null;
    } catch (e) {
      this.falhas++;
      this.erro = String(e.message || e);
    }
  }

  async _api() {
    const ctl = new AbortController();
    const temporizador = setTimeout(() => ctl.abort(), 4000);
    try {
      const r = await fetch('api/estado', { cache: 'no-store', signal: ctl.signal });
      const corpo = await r.json();
      if (!r.ok) throw new Error(corpo.erro || `HTTP ${r.status}`);
      return corpo;
    } catch (e) {
      throw e.name === 'AbortError' ? new Error('a API não respondeu') : e;
    } finally {
      clearTimeout(temporizador);
    }
  }

  // outra gravação: esquece as amostras, para a cena não interpolar entre as duas
  reiniciar() {
    this.amostras = [];
    this.tDesenho = null;
  }

  receber(estado) {
    const ultima = this.amostras[this.amostras.length - 1];
    if (ultima && estado.t <= ultima.t) return;
    this.amostras.push({ t: estado.t, estado });
    if (this.amostras.length > 30) this.amostras.shift();
    this.recebidaEm = performance.now();
    if (this.tDesenho === null || Math.abs(this._alvo() - this.tDesenho) > 5) this.tDesenho = this._alvo();
  }

  _alvo() {
    const u = this.amostras[this.amostras.length - 1];
    return u.t - ATRASO_S + (performance.now() - this.recebidaEm) / 1000;
  }

  get ultima() {
    return this.amostras.length ? this.amostras[this.amostras.length - 1].estado : null;
  }

  get semDados() {
    return !this.amostras.length || (performance.now() - this.recebidaEm) / 1000 > SEM_DADOS_S;
  }

  // Avança o relógio de desenho dt segundos e devolve o estado interpolado nesse instante (ou null).
  avancar(dt) {
    const n = this.amostras.length;
    if (!n) return null;
    const erro = this._alvo() - this.tDesenho;
    this.tDesenho += dt * (1 + Math.max(-0.5, Math.min(0.5, erro)));
    const tMax = this.amostras[n - 1].t;
    if (this.tDesenho > tMax) this.tDesenho = tMax;
    if (this.tDesenho < this.amostras[0].t) this.tDesenho = this.amostras[0].t;
    return this.em(this.tDesenho);
  }

  em(t) {
    const a = this.amostras;
    let i = a.length - 1;
    while (i > 0 && a[i - 1].t > t) i--;
    if (i === 0 || a[i].t <= t) return Object.assign({}, a[i].estado, { tDesenho: t });
    const A = a[i - 1], B = a[i];
    const f = (t - A.t) / (B.t - A.t);
    const out = { t, tDesenho: t, iso: B.estado.iso, completo: A.estado.completo && B.estado.completo };
    for (const m of Object.keys(this._tipos)) {
      if (A.estado[m] && B.estado[m]) out[m] = this._interpolar(A.estado[m], B.estado[m], f, m, this._profundidade[m]);
    }
    return out;
  }

  _interpolar(x, y, f, medida, nivel) {
    const out = {};
    if (nivel > 0) {
      for (const k of Object.keys(x)) if (y[k]) out[k] = this._interpolar(x[k], y[k], f, medida, nivel - 1);
      return out;
    }
    const tipos = this._tipos[medida];
    for (const [c, va] of Object.entries(x)) {
      const vb = y[c];
      if (vb === undefined) { out[c] = va; continue; }
      const tipo = tipos[c];
      if (tipo === 'ang') {
        const d = ((vb - va + 540) % 360) - 180;
        out[c] = (va + f * d + 360) % 360;
      } else if (tipo === 'int' || tipo === 'estado') {
        out[c] = f < 1 ? va : vb;
      } else {
        out[c] = va + f * (vb - va);
      }
    }
    return out;
  }
}
