// De onde vêm os dados das páginas: da API, no servidor, ao vivo; ou, sem ela (GitHub Pages,
// python -m http.server), dos ficheiros gravados em web/dados/. Decide-se uma vez, ao abrir a página: se
// /api/estado responder, é a API; senão, a gravação (e a página diz «dados gravados»).
// Para não pedir /api/... onde não há API (cada 404 é um erro na consola), lê-se primeiro dados/config.json,
// que existe nos dois casos: a API junta-lhe o cabeçalho X-Parque-Api (api/main.py).
import { Gravacao } from './gravacao.js';

async function pedir(url, ms = 4000) {
  const ctl = new AbortController();
  const tm = setTimeout(() => ctl.abort(), ms);
  try {
    const r = await fetch(url, { cache: 'no-store', signal: ctl.signal });
    let corpo = null;
    try { corpo = await r.json(); } catch { /* um 404 do servidor estático vem em HTML */ }
    if (!r.ok || corpo === null) throw new Error((corpo && corpo.erro) || `HTTP ${r.status}`);
    return corpo;
  } catch (e) {
    if (e.name === 'AbortError') throw new Error('a API não respondeu');
    throw e;
  } finally {
    clearTimeout(tm);
  }
}

// cenario: a gravação a passar primeiro (por omissão «normal», ou ?cenario= no endereço)
export async function abrirFonte({ cenario } = {}) {
  const r = await fetch('dados/config.json', { cache: 'no-cache' });
  if (!r.ok) throw new Error(`sem dados/config.json (HTTP ${r.status})`);
  let config = await r.json();
  const api = r.headers.get('x-parque-api') === '1';
  if (api) {
    try { config = await pedir('api/config'); } catch { /* fica a gravada, que é a mesma */ }
    try {
      await pedir('api/estado');
      return { modo: 'api', api, config, estado: () => pedir('api/estado'),
               historico: q => pedir(`api/historico?${new URLSearchParams(q)}`, 15000) };
    } catch { /* sem dados ao vivo: a gravação */ }
  }
  const gravacao = await Gravacao.abrir();
  await gravacao.escolher(cenario || new URLSearchParams(location.search).get('cenario') || 'normal');
  const tipos = {};
  for (const [m, campos] of Object.entries(config.campos)) {
    tipos[m] = Object.fromEntries(Object.entries(campos).map(([c, d]) => [c, d.tipo]));
  }
  return { modo: 'gravado', api, config, gravacao, estado: async () => gravacao.estado(),
           historico: async q => gravacao.historico(q, tipos) };
}
