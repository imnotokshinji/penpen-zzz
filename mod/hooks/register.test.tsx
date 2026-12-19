import { expect, mock, test } from 'claude-code/testing'

const BAND = {
  plugin: 'penpen',
  component: 'AbovePrompt',
  requestId: 'band',
  surface: 'terminal',
} as const

const props = (isWorking: boolean, bodyColumns = 80) => ({
  hasSurvey: false,
  isCollapsed: false,
  isWorking,
  maxRows: 20,
  bodyColumns,
  scroll: { offset: 0, bodyRows: 20 },
  view: {},
})

const CELL = 'IAAAAAAAAAEAAAAB' // um espaço com as cores do terminal
const cell = (letter: string) => `${letter}${CELL.slice(1)}`
const FRAMES = ['I', 'J', 'K', 'L', 'M'].map(cell) // chegada, fuça, fuça, achou, achou
const WALK = {
  ms: 80,
  scenes: [{ columns: 1, rows: 1, loopStart: 1, loopEnd: 3, order: [0, 1, 2, 3, 4], frames: FRAMES }],
}

const engine = (on: any, ...stdouts: string[]) => {
  let calls = 0
  const clock = mock.clock(on)
  const blits: string[] = []
  on('process.hookEnv', () => ({ value: {} }))
  on('process.run', () => {
    const stdout = stdouts[Math.min(calls++, stdouts.length - 1)]
    return { value: { exitCode: stdout === 'erro' ? 1 : 0, stdout, stderr: '' } }
  })
  on('ui.invalidate', () => ({ value: undefined }))
  on('ui.blit', (_: unknown, e: any) => {
    blits.push(e.cells[0])
    return { value: {} }
  })
  on('turn.complete', (_: unknown, e: any) => ({ text: e.answer }))
  on('turn.start', (_: unknown, e: any) => ({ turnId: e.turnId }))
  on('ui.render', ($: any, e: any) => {
    const { Text } = $.ui.resolve(e)
    return <Text>engine</Text>
  })
  return { clock, blits }
}

test('corre enquanto o Claude pensa', async ($, on) => {
  const { clock, blits } = engine(on, JSON.stringify(WALK))
  await $.turn.start({ text: 'oi', turnId: 't1' })
  await clock.advance(0)

  const ui = await $.ui.mount({ ...BAND, props: props(true) })
  expect(await ui.find({ type: 'Raster' })).toBeDefined()
  await clock.advance(400)
  expect(blits.join('')).toBe('JKJKJ')
  await ui.unmount()
})

const end = (reason: 'answer' | 'aborted') =>
  ({ turnId: 't1', answer: '', durationMs: 1, isAborted: reason === 'aborted', reason }) as const

const other = (letters: string[], ms = 80) =>
  JSON.stringify({ ms, scenes: [{ ...WALK.scenes[0], frames: letters.map(cell) }] })

test('troca de easter egg a cada volta', async ($, on) => {
  const { clock, blits } = engine(
    on,
    JSON.stringify(WALK),
    other(['I', 'N', 'O', 'P', 'Q']),
    other(['I', 'R', 'S', 'T', 'U'], 40),
    'erro',
  )
  await $.turn.start({ text: 'oi', turnId: 't1' })
  await clock.advance(0)
  const ui = await $.ui.mount({ ...BAND, props: props(true) })
  for (let i = 0; i < 5; i++) {
    await clock.advance(80)
  }
  expect(blits.join('')).toBe('JKNOR')
  // O ritmo acompanha a cena nova e, sem outra cena, ela se repete.
  for (let i = 0; i < 4; i++) {
    await clock.advance(40)
  }
  expect(blits.join('')).toBe('JKNORSRSR')
  // A comemoração é a da cena que está na tela.
  await $.turn.complete(end('answer'))
  await clock.advance(40)
  expect(blits.join('')).toBe('JKNORSRSRU')
  await ui.unmount()
})

test('some quando o Claude para, e em terminal estreito', async ($, on) => {
  const { clock } = engine(on, JSON.stringify(WALK))
  await $.turn.start({ text: 'oi', turnId: 't1' })
  await clock.advance(0)

  for (const p of [props(false), props(true, 0)]) {
    const ui = await $.ui.mount({ ...BAND, props: p })
    expect(await ui.find({ type: 'Raster' })).toBeUndefined()
    await ui.unmount()
  }
})

test('não aparece quando ele está dormindo', async ($, on) => {
  const { clock } = engine(on, 'null')
  await $.turn.start({ text: 'oi', turnId: 't1' })
  await clock.advance(0)

  const ui = await $.ui.mount({ ...BAND, props: props(true) })
  expect(await ui.find({ type: 'Raster' })).toBeUndefined()
  await ui.unmount()
})

test('acha a cerveja quando a resposta chega, e depois some', async ($, on) => {
  const { clock, blits } = engine(on, JSON.stringify(WALK))
  await $.turn.start({ text: 'oi', turnId: 't1' })
  await clock.advance(0)
  const ui = await $.ui.mount({ ...BAND, props: props(true) })
  await clock.advance(160)
  await $.turn.complete(end('answer'))
  await clock.advance(800)
  expect(blits.join('')).toBe('JKM')
  await ui.unmount()

  const after = await $.ui.mount({ ...BAND, props: props(false) })
  expect(await after.find({ type: 'Raster' })).toBeUndefined()
  await after.unmount()
})

test('comemora mesmo quando a resposta é rápida', async ($, on) => {
  const { clock, blits } = engine(on, JSON.stringify(WALK))
  await $.turn.start({ text: 'oi', turnId: 't1' })
  await clock.advance(0)
  const ui = await $.ui.mount({ ...BAND, props: props(true) })
  await $.turn.complete(end('answer'))
  await clock.advance(800)
  expect(blits.join('')).toBe('M')
  await ui.unmount()
})

test('não comemora quando o turno é interrompido', async ($, on) => {
  const { clock, blits } = engine(on, JSON.stringify(WALK))
  await $.turn.start({ text: 'oi', turnId: 't1' })
  await clock.advance(0)
  const ui = await $.ui.mount({ ...BAND, props: props(true) })
  await clock.advance(160)
  await $.turn.complete(end('aborted'))
  await clock.advance(800)
  expect(blits.join('')).toBe('JK')
  await ui.unmount()
})
