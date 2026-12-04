// Dados gravados (web/dados/gravados/, feitos por infra/gravar_dados.py): ~20 min de cada cenário, uma amostra
// por segundo, para as páginas funcionarem sem API (GitHub Pages, python -m http.server). A gravação passa em
// ciclo: o segundo t dá a amostra (t − início) mod n, e o estado sai no formato do /api/estado.
// Cada coluna vem em inteiros (valor × escala) e em diferenças sucessivas: aqui soma-se e divide-se.

function descodificar(g) {
  const colunas = g.colunas.map(([medida, caminho, campo, escala, d]) => {
    const v = new Float64Array(d.length);
    let acc = 0;
    for (let i = 0; i < d.length; i++) { acc += d[i]; v[i] = acc / escala; }
    return { medida, tags: caminho ? caminho.split('/') : [], campo, v };
  });
  return { ...g, colunas };
}

const AGREGAR = {
  num: xs => xs.reduce((a, b) => a + b, 0) / xs.length,
  ang: xs => xs[xs.length - 1],
  int: xs => Math.max(...xs),
  estado: xs => xs[xs.length - 1],
};

export class Gravacao {
  constructor(indice, base) {
    this.indice = indice;
    this.base = base;
    this.cache = new Map();
    this.atual = null;
    this.inicio = 0;           // segundo (epoch) em que a gravação atual começou a passar
  }

  static async abrir(base = 'dados/gravados/') {
    const r = await fetch(`${base}indice.json`, { cache: 'no-cache' });
    if (!r.ok) throw new Error(`sem dados gravados (HTTP ${r.status})`);
    return new Gravacao(await r.json(), base);
  }

  get cenarios() { return this.indice.cenarios; }

  // carrega (uma vez) e passa a gravação «nome», a partir do início
  async escolher(nome) {
    const c = this.cenarios.find(x => x.nome === nome) || this.cenarios[0];
    let g = this.cache.get(c.nome);
    if (!g) {
      const r = await fetch(this.base + c.ficheiro, { cache: 'no-cache' });
      if (!r.ok) throw new Error(`gravação ${c.nome}: HTTP ${r.status}`);
      g = descodificar(await r.json());
      this.cache.set(c.nome, g);
    }
    this.atual = g;
    this.inicio = Math.floor(Date.now() / 1000) - 1;
    return g;
  }

  // a amostra que passa no segundo t
  indiceEm(t) {
    const n = this.atual.n;
    return (((t - this.inicio) % n) + n) % n;
  }

  // o estado do segundo t (por omissão o último segundo inteiro, como a API, que vem ~1 s atrás do relógio)
  estado(t = Math.floor(Date.now() / 1000) - 1) {
    const g = this.atual, i = this.indiceEm(t);
    const out = { t, iso: new Date(t * 1000).toISOString().replace('.000Z', 'Z'), completo: true, cenario: null,
                  gravado: { nome: g.nome, rotulo: g.rotulo, segundo: i, n: g.n } };
    for (const c of g.colunas) {
      let alvo = out[c.medida] || (out[c.medida] = {});
      for (const tag of c.tags) alvo = alvo[tag] || (alvo[tag] = {});
      alvo[c.campo] = c.v[i];
    }
    return out;
  }

  // como /api/historico, mas só o que a gravação tem: até uma volta inteira, a acabar no segundo atual
  historico(q, tipos) {
    const g = this.atual;
    const col = g.colunas.find(c => c.medida === q.medida && c.campo === q.campo
      && c.tags.join('/') === ['turbina', 'linha', 'prof', 'cabo'].map(k => q[k]).filter(Boolean).join('/'));
    if (!col) throw new Error('campo desconhecido');
    const t1 = Math.floor(Date.now() / 1000) - 1, i1 = this.indiceEm(t1);
    const total = Math.min(g.n, Math.round(Number(q.horas || 6) * 3600));
    const janela = Math.max(1, Math.floor(total / Number(q.pontos || 300)));
    const agregar = AGREGAR[tipos[q.medida][q.campo]] || AGREGAR.num;
    // a série da mais antiga à mais recente (a amostra j é a do segundo t1 − (total − 1 − j)), por janelas
    const serie = Array.from({ length: total }, (_, j) => col.v[(((i1 - (total - 1 - j)) % g.n) + g.n) % g.n]);
    const t = [], v = [];
    for (let a = 0; a < total; a += janela) {
      const b = Math.min(total, a + janela);
      t.push(t1 - (total - b));
      v.push(agregar(serie.slice(a, b)));
    }
    return { medida: q.medida, campo: q.campo, janela_s: janela, t, v, gravado: true,
             rotulo: `últimos ${Math.round(total / 60)} min da gravação`, rotulo_curto: `−${Math.round(total / 60)} min` };
  }
}
