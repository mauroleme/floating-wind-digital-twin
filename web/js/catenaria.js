// A mesma catenária de gerador/catenaria.py (linha inextensível sobre fundo plano), para a forma
// desenhada bater certo com a tensão do sensor. X = distância horizontal fairlead–âncora (m),
// h = desnível âncora–fairlead (m), a = H / w.
//   com troço pousado (a ≤ a_lim): Ls = √(h² + 2ha);  X = L − Ls + a·asinh(Ls / a)
//   toda suspensa (a > a_lim):     √(L² − h²) = 2a·sinh(X / 2a)
// O gerador inverte X(a) por uma tabela; aqui inverte-se por bisseção em log(a) — a diferença fica
// muito abaixo de 1 % (testes/test_pagina.py).

const A_MIN = 2.0, A_MAX = 1.0e4;

export function aLimite(h, L) {
  return (L * L - h * h) / (2 * h);
}

export function xDeA(a, h, L) {
  if (a <= aLimite(h, L)) {
    const ls = Math.sqrt(h * h + 2 * h * a);
    return L - ls + a * Math.asinh(ls / a);
  }
  return 2 * a * Math.asinh(Math.sqrt(L * L - h * h) / (2 * a));
}

export function aDe(X, h, L) {
  let lo = Math.log(A_MIN), hi = Math.log(A_MAX);
  if (X <= xDeA(A_MIN, h, L)) return A_MIN;
  if (X >= xDeA(A_MAX, h, L)) return A_MAX;
  for (let i = 0; i < 56; i++) {
    const m = 0.5 * (lo + hi);
    if (xDeA(Math.exp(m), h, L) < X) lo = m; else hi = m;
  }
  return Math.exp(0.5 * (lo + hi));
}

// Tensão no fairlead (kN), ângulo com a horizontal (graus) e troço pousado (m).
export function grandezas(a, h, L, w) {
  const aLim = aLimite(h, L);
  const pousada = a <= aLim;
  const ls = Math.sqrt(h * h + 2 * h * Math.min(a, aLim));
  const H = w * a;
  let V;
  if (pousada) {
    V = w * ls;
  } else {
    const s = xDeA(a, h, L) / a;
    V = H * Math.sinh(Math.atanh(h / L) + s / 2);
  }
  return { tensao: Math.hypot(H, V) / 1e3, angulo: Math.atan2(V, H) * 180 / Math.PI,
           pousado: pousada ? L - ls : 0, H, V, a };
}

// n + 1 pontos (s, z): s = distância horizontal a partir da âncora, z = altura acima do fundo.
// Com troço pousado, o primeiro ponto é a âncora e o segundo o ponto onde a linha deixa o fundo.
export function forma(X, h, a, L, n, saida = []) {
  saida.length = 0;
  if (a <= aLimite(h, L)) {
    const ls = Math.sqrt(h * h + 2 * h * a);
    const uMax = Math.asinh(ls / a);
    const xToque = X - a * uMax;
    saida.push([0, 0]);
    for (let i = 0; i < n; i++) {
      const u = uMax * i / (n - 1);
      saida.push([xToque + a * u, a * (Math.cosh(u) - 1)]);
    }
  } else {
    const sx = X / a;
    const u1 = Math.atanh(h / L) - sx / 2;
    saida.push([0, 0]);
    for (let i = 1; i < n + 1; i++) {
      const u = u1 + sx * i / n;
      saida.push([a * (u - u1), a * (Math.cosh(u) - Math.cosh(u1))]);
    }
  }
  return saida;
}
