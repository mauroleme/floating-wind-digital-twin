// Cenários da apresentação. Com a API (ao vivo), os botões pedem POST /api/cenario durante N minutos; o que
// está a correr vem com cada /api/estado (campo «cenario»), por isso todas as páginas abertas o mostram, e
// os cenários mudam a simulação para toda a gente (o gerador é um só).
// Sem API (dados gravados), os botões escolhem a gravação que passa em ciclo, só nesta página.
const MINUTOS = [2, 5, 10, 15, 30];

function mmss(s) {
  const n = Math.max(0, Math.round(s));
  return `${Math.floor(n / 60)}:${String(n % 60).padStart(2, '0')}`;
}

export class PainelCenarios {
  constructor(config, fonte = null, dados = null) {
    const c = config.cenarios;
    this.raiz = document.getElementById('cenarios');
    this.texto = document.getElementById('c-estado');
    this.minutos = document.getElementById('c-minutos');
    this.gravacao = fonte && fonte.modo === 'gravado' ? fonte.gravacao : null;
    this.dados = dados;
    this.atual = null;          // o resumo da API: {nome, rotulo, fase, restante_s, ...}, ou null (normal)
    this.em = 0;                // hora (do servidor) a que esse resumo foi lido
    this.erro = null;
    this.pedidos = 0;
    const botao = (nome, rotulo, descricao, acao) => {
      const b = document.createElement('button');
      b.dataset.cenario = nome;
      b.textContent = rotulo;
      b.title = descricao;
      b.addEventListener('click', acao);
      return b;
    };
    if (this.gravacao) {
      const nota = this.raiz.querySelector('.nota');
      nota.textContent = '· dados gravados, em ciclo';
      nota.title = 'sem servidor: ~20 min de cada cenário, gravados com o gerador';
      this.raiz.querySelector('.linha').hidden = true;
      this.raiz.querySelector('.botoes').replaceChildren(...this.gravacao.cenarios.map(d =>
        botao(d.nome, d.rotulo, d.descricao, () => this.escolher(d.nome))));
      this.mostrar();
      return;
    }
    const opcoes = [...new Set([...MINUTOS, c.minutos_padrao])]
      .filter(m => m >= c.minutos[0] && m <= c.minutos[1]).sort((a, b) => a - b);
    this.minutos.replaceChildren(...opcoes.map(m => new Option(String(m), String(m), false, m === c.minutos_padrao)));
    this.raiz.querySelector('.botoes').replaceChildren(...c.disponiveis.map(d =>
      botao(d.nome, d.rotulo, d.descricao, () => this.pedir(d.nome))));
    document.getElementById('c-normal').addEventListener('click', () => this.pedir('normal'));
  }

  // sem API: outra gravação, a partir do início
  async escolher(nome) {
    this.pedidos++;
    this.erro = null;
    try {
      await this.gravacao.escolher(nome);
      if (this.dados) {
        this.dados.reiniciar();
        this.dados.receber(this.gravacao.estado());     // já, para a cena não ficar 1 s sem estado
      }
    } catch (e) {
      this.erro = String(e.message || e);
    }
    this.mostrar();
  }

  async pedir(nome) {
    this.pedidos++;
    this.erro = null;
    try {
      const r = await fetch('api/cenario', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ nome, minutos: Number(this.minutos.value) }),
      });
      const corpo = await r.json();
      if (!r.ok) throw new Error(corpo.erro || `HTTP ${r.status}`);
      this.atualizar(corpo.cenario, corpo.cenario_em);
    } catch (e) {
      this.erro = String(e.message || e);
      this.mostrar();
    }
  }

  // c: o resumo que vem da API, lido pelo servidor à hora «em»; um estado pedido antes de um clique pode
  // chegar depois da resposta ao clique, e esse ignora-se. undefined: ainda não há estado.
  atualizar(c, em) {
    if (this.gravacao) { this.mostrar(); return; }
    if (c === undefined || !(em >= this.em)) return;
    this.atual = c;
    this.em = em;
    this.mostrar();
  }

  mostrar() {
    if (this.gravacao) {
      const g = this.gravacao.atual;
      this.raiz.querySelectorAll('[data-cenario]').forEach(b => b.classList.toggle('ativo', b.dataset.cenario === g.nome));
      const i = this.gravacao.indiceEm(Math.floor(Date.now() / 1000) - 1);
      this.texto.textContent = this.erro ? `não foi possível: ${this.erro}` : `${g.rotulo}: ${mmss(i)} de ${mmss(g.n)}`;
      this.texto.className = this.erro ? 'mal' : 'ativo';
      return;
    }
    const c = this.atual;
    this.raiz.querySelectorAll('[data-cenario]').forEach(b =>
      b.classList.toggle('ativo', Boolean(c) && c.nome === b.dataset.cenario && c.fase !== 'a sair'));
    let texto;
    if (this.erro) texto = `não foi possível: ${this.erro}`;
    else if (!c) texto = 'normal: sem cenário';
    else if (c.fase === 'a sair') texto = `${c.rotulo}: a voltar ao normal`;
    else texto = `${c.rotulo}: ${c.fase === 'a entrar' ? 'a chegar · ' : ''}faltam ${mmss(c.restante_s)}`;
    this.texto.textContent = texto;
    this.texto.className = this.erro ? 'mal' : (c ? 'ativo' : '');
  }
}
