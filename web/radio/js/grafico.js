// Gráfico perda × distância (PLANO_RADIO §2): espaço livre e dois raios (com os nulos de interferência),
// a perda máxima que a ligação aguenta, o horizonte rádio (além dele: fora do modelo) e o ponto atual.
// Os pontos vêm de /api/radio/curva; aqui só se desenha.
const COR = { grelha: 'rgba(255,255,255,0.12)', eixo: '#b9c9d1', livre: '#c8d3d8', dois: '#7fd3ff',
              limite: '#ff6b5b', fora: 'rgba(255,107,91,0.10)', ponto: '#ffe066', texto: '#eef4f6' };
const Y_MIN = 80, Y_MAX = 170;            // dB
const X_MAX = 60;                         // km

export class Grafico {
  constructor(canvas) {
    this.canvas = canvas;
    this.curva = null;
    this.balanco = null;
  }

  definir(curva, balanco) {
    if (curva) this.curva = curva;
    if (balanco) this.balanco = balanco;
    this.desenhar();
  }

  desenhar() {
    const cv = this.canvas, dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = cv.clientWidth, h = cv.clientHeight;
    if (!w || !h) return;
    if (cv.width !== Math.round(w * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); }
    const g = cv.getContext('2d');
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, w, h);
    const m = { e: 48, d: 10, c: 10, b: 24 };
    const X = km => m.e + (w - m.e - m.d) * km / X_MAX;
    const Y = db => m.c + (h - m.c - m.b) * (Y_MAX - Math.min(Y_MAX, Math.max(Y_MIN, db))) / (Y_MAX - Y_MIN);
    g.font = '10px system-ui, sans-serif';
    g.lineWidth = 1;
    // grelha e eixos
    g.strokeStyle = COR.grelha;
    g.fillStyle = COR.eixo;
    for (let db = Y_MIN; db <= Y_MAX; db += 10) {
      g.beginPath(); g.moveTo(m.e, Y(db)); g.lineTo(w - m.d, Y(db)); g.stroke();
      g.fillText(String(db), m.e - 24, Y(db) + 3);
    }
    for (let km = 0; km <= X_MAX; km += 10) {
      g.beginPath(); g.moveTo(X(km), m.c); g.lineTo(X(km), h - m.b); g.stroke();
      g.fillText(String(km), X(km) - 5, h - 9);
    }
    g.fillText('km', w - m.d - 14, h - 9);
    g.save(); g.translate(11, m.c + 110); g.rotate(-Math.PI / 2); g.fillText('perda de percurso (dB)', 0, 0); g.restore();
    const c = this.curva;
    if (!c) return;
    // além do horizonte: fora do modelo
    const xh = c.horizonte_m / 1000;
    if (xh < X_MAX) {
      g.fillStyle = COR.fora;
      g.fillRect(X(xh), m.c, X(X_MAX) - X(xh), h - m.c - m.b);
      g.fillStyle = COR.limite;
      g.fillText('fora do modelo', Math.min(X(xh) + 4, w - 80), m.c + 12);
      g.setLineDash([3, 3]); g.strokeStyle = COR.limite;
      g.beginPath(); g.moveTo(X(xh), m.c); g.lineTo(X(xh), h - m.b); g.stroke(); g.setLineDash([]);
    }
    const linha = (ys, cor, tracejado) => {
      g.strokeStyle = cor; g.lineWidth = 1.5; g.setLineDash(tracejado ? [5, 4] : []);
      g.beginPath();
      let dentro = false;
      c.d_m.forEach((d, i) => {
        const v = ys[i];
        if (v === null || v === undefined) { dentro = false; return; }
        if (dentro) g.lineTo(X(d / 1000), Y(v)); else g.moveTo(X(d / 1000), Y(v));
        dentro = true;
      });
      g.stroke(); g.setLineDash([]); g.lineWidth = 1;
    };
    linha(c.espaco_livre_db, COR.livre, true);
    linha(c.dois_raios_db, COR.dois, false);
    const b = this.balanco;
    if (b) {
      // a ligação fecha enquanto a perda fica abaixo desta linha
      g.strokeStyle = COR.limite; g.setLineDash([2, 3]);
      g.beginPath(); g.moveTo(m.e, Y(b.perda_max_db)); g.lineTo(w - m.d, Y(b.perda_max_db)); g.stroke(); g.setLineDash([]);
      g.fillStyle = COR.limite;
      g.fillText(`perda máxima ${b.perda_max_db.toFixed(0)} dB`, m.e + 4, Y(b.perda_max_db) - 4);
      if (b.perda_dois_raios_db !== null) {
        const x = X(b.d_m / 1000), y = Y(b.perda_dois_raios_db);
        g.fillStyle = COR.ponto;
        g.beginPath(); g.arc(x, y, 4, 0, 2 * Math.PI); g.fill();
        g.fillText(`${(b.d_m / 1000).toFixed(0)} km: ${b.perda_dois_raios_db.toFixed(1)} dB`, x + 7, y + 12);
      }
    }
    // legenda
    g.fillStyle = COR.livre; g.fillText('— — espaço livre', w - 150, h - m.b - 22);
    g.fillStyle = COR.dois; g.fillText('—— dois raios (nulos)', w - 150, h - m.b - 9);
  }
}
