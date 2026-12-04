// Passar o rato realça a peça e mostra um valor; um clique abre um cartão de vidro fosco preso à peça
// por uma linha; «mais» expande-o com os outros campos e mini-gráficos das últimas horas. Clicar no
// vazio fecha os cartões, Esc fecha o último; no máximo 2 abertos (PLANO §2).
//
// O que cada peça mostra vem de userData.dados (extras do GLB, ou as formas simples da unidade.js);
// as etiquetas (turbina, linha, cabo, profundidade) vêm de onde a peça está.
import * as THREE from 'three';
import { rotulo } from './unidade.js';
import { analisar, descricao, etiquetas, formatar, irmaos, valor } from './formato.js';

const MAX_CARTOES = 2;
const HORAS_GRAFICO = 6;
const COR_REALCE = new THREE.Color(0x3fa9ff);

function visivel(o) {
  for (let p = o; p; p = p.parent) if (!p.visible) return false;
  return true;
}

// Casca e peças ocas que os modos da nacelle tornaram translúcidas: o rato passa por elas, para se poder
// apontar ao que está lá dentro (o pitch no cubo, o andar planetário na caixa, o interior da nacelle).
function aberta(o) {
  const a = o.userData.aspeto;
  return Boolean(a && (o.userData.casca || o.userData.oco) && o.material.transparent && !a.transparente);
}

// Sobe da malha atingida até ao primeiro nó com dados, juntando o contexto pelo caminho.
export function alvoDe(obj) {
  let no = null;
  const ctx = {};
  for (let p = obj; p; p = p.parent) {
    const u = p.userData || {};
    if (!no && Array.isArray(u.dados) && u.dados.length) no = p;
    if (u.contexto) for (const [k, v] of Object.entries(u.contexto)) if (!(k in ctx)) ctx[k] = v;
    const m = /^amarracao_(\d)$/.exec(u.name || '');
    if (m && !('linha' in ctx)) ctx.linha = m[1];
    if (u.turbina && !('turbina' in ctx)) ctx.turbina = u.turbina;
  }
  if (!no) return null;
  return { no, ctx, specs: no.userData.dados.filter(s => etiquetas(s, ctx)), titulo: rotulo(no) };
}

function subtitulo(ctx) {
  const partes = [];
  if (ctx.turbina) partes.push(ctx.turbina);
  if (ctx.cabo) partes.push(ctx.cabo === 'exportacao' ? 'exportação' : ctx.cabo);
  return partes.join(' · ');
}

function chave(alvo) {
  return `${alvo.no.uuid}|${JSON.stringify(alvo.ctx)}`;
}

function el(tag, classe, texto) {
  const e = document.createElement(tag);
  if (classe) e.className = classe;
  if (texto !== undefined) e.textContent = texto;
  return e;
}

export class Interacao {
  // historico: (consulta) => Promise do formato de /api/historico (a fonte de dados: API ou gravação);
  // gravado: os mini-gráficos mostram a gravação (até 20 min), não as últimas 6 h
  constructor({ renderer, camera, cena, config, estado, historico = null, gravado = false }) {
    this.fonteHistorico = historico;
    this.gravado = gravado;
    this.renderer = renderer;
    this.camera = camera;
    this.cena = cena;
    this.config = config;
    this.estado = estado;                 // () => estado interpolado atual
    this.preferir = null;                 // (specs) => o campo que a dica mostra (o modo temperatura escolhe)
    this.ray = new THREE.Raycaster();
    this.rato = null;
    this.realcado = null;
    this.cartoes = [];
    this.historicos = new Map();
    this.camada = document.getElementById('cartoes');
    this.svg = document.getElementById('linhas');
    this.dica = document.getElementById('dica');
    this._ultimoRaio = 0;
    this._ultimoTexto = 0;
    this._v = new THREE.Vector3();
    const tela = renderer.domElement;
    let baixo = null;
    tela.addEventListener('pointermove', e => { this.rato = { x: e.clientX, y: e.clientY }; });
    tela.addEventListener('pointerleave', () => { this.rato = null; });
    tela.addEventListener('pointerdown', e => { baixo = { x: e.clientX, y: e.clientY, t: performance.now() }; });
    tela.addEventListener('pointerup', e => {
      if (!baixo) return;
      const mexeu = Math.hypot(e.clientX - baixo.x, e.clientY - baixo.y);
      if (mexeu < 6 && performance.now() - baixo.t < 700) this.clique(e.clientX, e.clientY);
      baixo = null;
    });
    window.addEventListener('keydown', e => { if (e.key === 'Escape') this.fecharUltimo(); });
  }

  // ------------------------------------------------------------------ raio
  atingir(x, y) {
    const r = this.renderer.domElement.getBoundingClientRect();
    const ndc = new THREE.Vector2(((x - r.left) / r.width) * 2 - 1, -((y - r.top) / r.height) * 2 + 1);
    this.ray.setFromCamera(ndc, this.camera);
    for (const hit of this.ray.intersectObjects(this.cena.children, true)) {
      if (!visivel(hit.object) || aberta(hit.object)) continue;
      const alvo = alvoDe(hit.object);
      if (alvo && alvo.specs.length) return Object.assign(alvo, { objeto: hit.object, ponto: hit.point });
    }
    return null;
  }

  clique(x, y) {
    const alvo = this.atingir(x, y);
    if (alvo) this.abrir(alvo);
    else this.fecharTodos();
  }

  // ------------------------------------------------------------------ realce
  _realcar(alvo) {
    if (this.realcado && alvo && this.realcado.no === alvo.no) return;
    if (this.realcado) {
      this.realcado.no.traverse(o => {
        if (o.isMesh && o.userData._original) {
          o.material.dispose();
          o.material = o.userData._original;
          delete o.userData._original;
        }
      });
    }
    this.realcado = alvo;
    if (!alvo) return;
    // cópia nova a cada realce: herda o estado atual (transparência debaixo de água, cor do sensor)
    alvo.no.traverse(o => {
      if (!o.isMesh || !o.material || o.material.isShaderMaterial || Array.isArray(o.material)) return;
      const m = o.material.clone();
      if (m.emissive) m.emissive.copy(COR_REALCE).multiplyScalar(0.45);
      else if (m.color) m.color.lerp(COR_REALCE, 0.5);
      o.userData._original = o.material;
      o.material = m;
    });
  }

  // ------------------------------------------------------------------ cartões
  abrir(alvo) {
    const k = chave(alvo);
    const existente = this.cartoes.find(c => c.chave === k);
    if (existente) {
      existente.div.classList.remove('pisca');
      void existente.div.offsetWidth;
      existente.div.classList.add('pisca');
      return existente;
    }
    while (this.cartoes.length >= MAX_CARTOES) this._fechar(this.cartoes[0]);
    const local = alvo.objeto.worldToLocal(alvo.ponto.clone());
    const c = { chave: k, alvo, objeto: alvo.objeto, local, linhas: {}, aberto: false };
    const div = el('div', 'cartao');
    const cab = el('div', 'cab');
    cab.append(el('span', 'titulo', alvo.titulo), el('span', 'sub', subtitulo(alvo.ctx)));
    const fechar = el('button', 'fechar', '×');
    fechar.title = 'Fechar';
    fechar.addEventListener('click', () => this._fechar(c));
    cab.append(fechar);
    const principais = el('dl', 'valores');
    for (const s of alvo.specs) this._linha(c, principais, s, alvo.ctx);
    const mais = el('button', 'mais', 'mais ▾');
    const extra = el('div', 'extra');
    extra.hidden = true;
    mais.addEventListener('click', () => {
      c.aberto = !c.aberto;
      extra.hidden = !c.aberto;
      mais.textContent = c.aberto ? 'menos ▴' : 'mais ▾';
      if (c.aberto && !extra.childElementCount) this._preencherExtra(c, extra);
    });
    div.append(cab, principais, mais, extra);
    this.camada.append(div);
    const traco = document.createElementNS('http://www.w3.org/2000/svg', 'line');
    const ponto = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
    ponto.setAttribute('r', '4');
    this.svg.append(traco, ponto);
    Object.assign(c, { div, traco, ponto });
    // posição inicial: ao lado da peça, do lado com mais espaço e sem tapar o outro cartão
    this.cartoes.push(c);
    this._atualizarTextos(true);
    const p = this._ecra(c);
    const direita = !(p && p.x > innerWidth * 0.6);
    const opcoes = [[direita ? 60 : -330, -150], [direita ? -330 : 60, -150], [direita ? 60 : -330, 40], [direita ? -330 : 60, 40]];
    c.offset = { x: opcoes[0][0], y: opcoes[0][1] };
    for (const [x, y] of opcoes) {
      c.offset = { x, y };
      this._posicionar(c);
      if (!this.cartoes.some(o => o !== c && this._sobrepoe(o.div, c.div))) break;
    }
    return c;
  }

  _sobrepoe(a, b) {
    const r = a.getBoundingClientRect(), s = b.getBoundingClientRect();
    return r.left < s.right && s.left < r.right && r.top < s.bottom && s.top < r.bottom;
  }

  _linha(c, dl, spec, ctx) {
    const d = descricao(spec);
    const dt = el('dt', '', d.nome);
    const dd = el('dd', '', '—');
    dl.append(dt, dd);
    c.linhas[spec] = { dd, ctx };
  }

  _preencherExtra(c, extra) {
    const ja = new Set(c.alvo.specs);
    const dl = el('dl', 'valores outros');
    const medidas = new Set();
    for (const s of c.alvo.specs) {
      const { medida } = analisar(s);
      if (medidas.has(medida) && !s.includes('|')) continue;
      medidas.add(medida);
      for (const o of irmaos(s)) if (!ja.has(o)) { ja.add(o); this._linha(c, dl, o, c.alvo.ctx); }
    }
    if (dl.childElementCount) extra.append(el('div', 'seccao', 'Outros valores'), dl);
    extra.append(el('div', 'seccao', this.gravado ? 'Na gravação (em ciclo)' : `Últimas ${HORAS_GRAFICO} h`));
    for (const s of c.alvo.specs.slice(0, 6)) {
      const caixa = el('div', 'grafico');
      const tela = el('canvas');
      caixa.append(el('div', 'nome', descricao(s).nome), tela);
      extra.append(caixa);
      this._historico(s, c.alvo.ctx).then(h => this._desenhar(tela, s, h)).catch(e => {
        caixa.append(el('div', 'erro', `sem histórico (${e.message})`));
      });
    }
    this._atualizarTextos(true);
  }

  async _historico(spec, ctx) {
    const { medida, campo } = analisar(spec);
    const tags = etiquetas(spec, ctx);
    const consulta = { medida, campo, horas: HORAS_GRAFICO, pontos: 240, ...tags };
    const k = new URLSearchParams(consulta).toString();
    const c = this.historicos.get(k);
    if (c && performance.now() - c.quando < 60_000) return c.dados;
    let dados;
    if (this.fonteHistorico) {
      dados = await this.fonteHistorico(consulta);
    } else {
      const r = await fetch(`api/historico?${k}`, { cache: 'no-store' });
      dados = await r.json();
      if (!r.ok) throw new Error(dados.erro || `HTTP ${r.status}`);
    }
    this.historicos.set(k, { quando: performance.now(), dados });
    return dados;
  }

  _desenhar(tela, spec, h) {
    const d = descricao(spec);
    const dpr = window.devicePixelRatio || 1;
    const W = 248, H = 52;
    tela.width = W * dpr; tela.height = H * dpr;
    tela.style.width = W + 'px'; tela.style.height = H + 'px';
    const g = tela.getContext('2d');
    g.scale(dpr, dpr);
    const v = h.v.map(x => x * (d.fator || 1));
    if (!v.length) { g.fillStyle = '#cfd8dc'; g.fillText('sem dados', 4, 28); return; }
    let lo = Math.min(...v), hi = Math.max(...v);
    if (d.tipo === 'ang') { lo = 0; hi = 360; }
    if (d.tipo === 'int') { lo = 0; hi = Math.max(1, hi); }
    if (d.tipo === 'estado') { lo = 0; hi = 4; }
    if (hi - lo < 1e-9) { lo -= 1; hi += 1; }
    const t0 = h.t[0], t1 = h.t[h.t.length - 1] || t0 + 1;
    const X = t => 2 + (W - 4) * (t - t0) / Math.max(1, t1 - t0);
    const Y = y => H - 12 - (H - 18) * (y - lo) / (hi - lo);
    g.strokeStyle = 'rgba(255,255,255,0.15)';
    g.beginPath(); g.moveTo(0, H - 12.5); g.lineTo(W, H - 12.5); g.stroke();
    g.strokeStyle = '#7fd3ff'; g.fillStyle = '#7fd3ff'; g.lineWidth = 1.4;
    if (d.tipo === 'ang') {
      v.forEach((y, i) => g.fillRect(X(h.t[i]) - 1, Y(y) - 1, 2, 2));
    } else {
      g.beginPath();
      v.forEach((y, i) => {
        const x = X(h.t[i]);
        if (i === 0) g.moveTo(x, Y(y));
        else if (d.tipo === 'estado' || d.tipo === 'int') { g.lineTo(x, Y(v[i - 1])); g.lineTo(x, Y(y)); }
        else g.lineTo(x, Y(y));
      });
      g.stroke();
    }
    g.fillStyle = 'rgba(230,240,245,0.75)';
    g.font = '10px system-ui, sans-serif';
    const fmt = x => formatar(spec, x / (d.fator || 1));
    const escala = { estado: '0 = à espera … 4 = falha', int: '0 = não · 1 = sim' }[d.tipo] || `${fmt(lo)} – ${fmt(hi)}`;
    g.fillText(escala, 3, H - 1);
    g.textAlign = 'right';
    g.fillText(`${h.rotulo_curto || `−${HORAS_GRAFICO} h`} → agora`, W - 3, H - 1);
  }

  _fechar(c) {
    c.div.remove(); c.traco.remove(); c.ponto.remove();
    this.cartoes = this.cartoes.filter(x => x !== c);
  }

  fecharUltimo() {
    if (this.cartoes.length) this._fechar(this.cartoes[this.cartoes.length - 1]);
  }

  fecharTodos() {
    for (const c of [...this.cartoes]) this._fechar(c);
  }

  // ------------------------------------------------------------------ por quadro
  _ecra(c) {
    const p = this._v.copy(c.local);
    c.objeto.localToWorld(p);
    p.project(this.camera);
    if (p.z > 1 || p.z < -1) return null;
    const r = this.renderer.domElement.getBoundingClientRect();
    return { x: r.left + (p.x + 1) / 2 * r.width, y: r.top + (1 - p.y) / 2 * r.height };
  }

  // O cartão fica parado enquanto a peça se mexe pouco (a plataforma está sempre a balançar): só a linha
  // a segue. Se a peça se afastar mais de ZONA px (rodar a câmara), o cartão vai atrás dela.
  _posicionar(c) {
    const ZONA = 80;
    const p = this._ecra(c);
    const w = c.div.offsetWidth, h = c.div.offsetHeight;
    if (!p) { c.traco.style.display = c.ponto.style.display = 'none'; return; }
    c.traco.style.display = c.ponto.style.display = '';
    if (!c.ref) c.ref = { x: p.x, y: p.y };
    const dx = p.x - c.ref.x, dy = p.y - c.ref.y, d = Math.hypot(dx, dy);
    if (d > ZONA) { c.ref.x += dx * (d - ZONA) / d; c.ref.y += dy * (d - ZONA) / d; }
    let x = Math.round(c.ref.x + c.offset.x), y = Math.round(c.ref.y + c.offset.y);
    x = Math.max(8, Math.min(innerWidth - w - 8, x));
    y = Math.max(48, Math.min(innerHeight - h - 8, y));
    c.div.style.transform = `translate(${x}px, ${y}px)`;
    const ax = Math.max(x, Math.min(x + w, p.x)), ay = Math.max(y, Math.min(y + h, p.y));
    c.traco.setAttribute('x1', p.x); c.traco.setAttribute('y1', p.y);
    c.traco.setAttribute('x2', ax); c.traco.setAttribute('y2', ay);
    c.ponto.setAttribute('cx', p.x); c.ponto.setAttribute('cy', p.y);
  }

  _atualizarTextos(ja = false) {
    const agora = performance.now();
    if (!ja && agora - this._ultimoTexto < 250) return;
    this._ultimoTexto = agora;
    const e = this.estado();
    for (const c of this.cartoes) {
      for (const [s, { dd, ctx }] of Object.entries(c.linhas)) dd.textContent = formatar(s, valor(e, s, ctx));
    }
    if (this.realcado && this.rato) {
      const a = this.realcado;
      const s = (this.preferir && this.preferir(a.specs)) || a.specs[0];
      const sub = subtitulo(a.ctx);
      this.dica.textContent = `${a.titulo}${sub ? ' · ' + sub : ''} — ${descricao(s).nome}: ${formatar(s, valor(e, s, a.ctx))}`;
    }
  }

  atualizar() {
    const agora = performance.now();
    if (this.rato && agora - this._ultimoRaio > 60) {
      this._ultimoRaio = agora;
      const alvo = this.atingir(this.rato.x, this.rato.y);
      this._realcar(alvo);
      this.renderer.domElement.style.cursor = alvo ? 'pointer' : '';
      this._atualizarTextos(true);
    } else if (!this.rato && this.realcado) {
      this._realcar(null);
    }
    if (this.realcado && this.rato) {
      this.dica.hidden = false;
      this.dica.style.transform = `translate(${this.rato.x + 16}px, ${this.rato.y + 14}px)`;
    } else {
      this.dica.hidden = true;
    }
    this._atualizarTextos();
    for (const c of this.cartoes) this._posicionar(c);
  }
}
