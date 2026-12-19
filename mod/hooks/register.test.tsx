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
const WALK = { ms: 80, scenes: [{ columns: 1, rows: 1, frames: [CELL, CELL, CELL] }] }

const engine = (on: any, stdout: string) => {
  const clock = mock.clock(on)
  const blits: string[] = []
  on('process.hookEnv', () => ({ value: {} }))
  on('process.run', () => ({ value: { exitCode: 0, stdout, stderr: '' } }))
  on('ui.invalidate', () => ({ value: undefined }))
  on('ui.blit', (_: unknown, e: any) => {
    blits.push(e.key)
    return { value: {} }
  })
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
  expect(blits.length >= 4).toBe(true)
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
