// Conversões entre o referencial do gerador e o da cena (gerador/parametros.py, cad/MODELO_3D.md).
//
// Gerador: x para leste, y para norte, z para cima. Cena e GLB: X = leste, Y = cima, Z = sul.
//   (X, Y, Z) = (x, z, −y)
// Plataforma: R = Rz(yaw)·Ry(pitch)·Rx(roll) no gerador; na cena fica Ry(yaw)·Rz(−pitch)·Rx(roll),
// que é a ordem 'YZX' das Euler do three.js. Yaw da turbina: azimute para onde o rotor olha; no
// modelo, com a nacelle a 0 o rotor olha para −X (oeste, 270°).
import * as THREE from 'three';

export const RAD = Math.PI / 180;

export function paraCena(x, y, z = 0, alvo = new THREE.Vector3()) {
  return alvo.set(x, z, -y);
}

// Vetor horizontal da cena que aponta PARA o azimute (graus a partir do norte, no sentido dos ponteiros).
export function direcaoAzimute(graus, alvo = new THREE.Vector3()) {
  return alvo.set(Math.sin(graus * RAD), 0, -Math.cos(graus * RAD));
}

// Pose de uma unidade (plataforma) a partir do centro (gerador, m) e dos campos da medida «plataforma».
export function posePlataforma(obj, centro, p) {
  obj.position.set(centro[0] + p.surge, p.heave, -(centro[1] + p.sway));
  obj.rotation.set(p.roll * RAD, p.yaw * RAD, -p.pitch * RAD, 'YZX');
}

// Ângulo da nacelle em torno do Y local: azimute do rotor (absoluto) menos o yaw da plataforma.
export function anguloNacelle(yawTurbina, yawPlataforma) {
  return (270 - yawTurbina - yawPlataforma) * RAD;
}

// Ângulo em torno do Y que leva +X para o azimute dado (setas, cata-vento).
export function anguloParaAzimute(graus) {
  return (90 - graus) * RAD;
}

// Ponto de uma coluna no referencial da unidade: ângulo do gerador (anti-horário a partir de leste).
export function pontoNaUnidade(raio, anguloGerador, y, alvo = new THREE.Vector3()) {
  const a = anguloGerador * RAD;
  return alvo.set(raio * Math.cos(a), y, -raio * Math.sin(a));
}
