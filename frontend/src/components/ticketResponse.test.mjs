import assert from 'node:assert/strict';
import test from 'node:test';
import { extraerTicketCreado } from './ticketResponse.ts';

test('extrae el ID real del contrato FastAPI y de una respuesta directa', () => {
  assert.deepEqual(extraerTicketCreado({ mensaje: 'ok', ticket: { id: 42, numero: 'TF-42' } }), { id: 42, numero: 'TF-42' });
  assert.deepEqual(extraerTicketCreado({ id: 43, numero: 'TF-43' }), { id: 43, numero: 'TF-43' });
  assert.deepEqual(extraerTicketCreado({ ticket_id: 44 }), { id: 44, numero: null });
});

test('no inventa un ID cuando la respuesta exitosa es inesperada', () => {
  for (const datos of [null, {}, { ticket: {} }, { ticket: { id: '42' } }, { ticket: { id: 0 } }, { ticket: { id: 2.5 } }]) {
    assert.equal(extraerTicketCreado(datos), null);
  }
});
