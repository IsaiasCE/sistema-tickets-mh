import assert from 'node:assert/strict';
import test from 'node:test';
import { esAdjunto, esMensaje, esSolucion, extraerLista } from './ticketData.ts';

test('accepts the real message, solution and attachment shapes', () => {
  assert.equal(extraerLista({ mensajes: [{ id: 1, contenido: 'Hola', visibilidad: 'PUBLICO', autor: 'Ana', creado_en: null }] }, 'mensajes', esMensaje).length, 1);
  assert.equal(extraerLista({ soluciones: [{ id: 2, descripcion: 'Reiniciar', estado: 'PENDIENTE', propuesto_por_id: 3 }] }, 'soluciones', esSolucion).length, 1);
  assert.equal(extraerLista({ adjuntos: [{ id: 4, nombre_original: 'archivo.pdf', tipo_mime: 'application/pdf', tamano_bytes: 610 }] }, 'adjuntos', esAdjunto).length, 1);
});

test('rejects malformed rows before rendering instead of crashing the whole app', () => {
  for (const [payload, name, guard] of [
    [{ mensajes: [null] }, 'mensajes', esMensaje],
    [{ mensajes: [{ id: 1, contenido: {}, visibilidad: 'PUBLICO' }] }, 'mensajes', esMensaje],
    [{ soluciones: [{ id: 2, descripcion: 'x', estado: 'PENDIENTE', propuesto_por_id: 3, tecnico: {} }] }, 'soluciones', esSolucion],
    [{ adjuntos: [{ id: 4, nombre_original: 'x.pdf', tipo_mime: 4 }] }, 'adjuntos', esAdjunto],
  ]) assert.throws(() => extraerLista(payload, name, guard), /formato esperado/);
});
