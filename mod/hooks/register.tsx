import type { Register } from 'claude-code'

type Scene = { columns: number; rows: number; frames: string[] }
type Walk = { ms: number; scenes: Scene[] } // da cena mais larga para a mais estreita

// O desenho vem do comando `penpen`; o mod só exibe os quadros enquanto o Claude pensa.
export const register: Register = on => {
  let walk: Walk | null = null
  let frame = 0
  let playing: Scene | null = null
  let timer: { cancel: () => void } | null = null

  const stop = () => {
    timer?.cancel()
    timer = null
    playing = null
  }

  on('turn.start', async ($, e, next) => {
    if (e.agentId === undefined) {
      void (async () => {
        try {
          const env = await $.process.hookEnv()
          const { exitCode, stdout } = await $.process.run(['penpen', '--quadros'], {
            env,
            timeoutMs: 5000,
          })
          walk = exitCode === 0 ? (JSON.parse(stdout) as Walk | null) : null
        } catch {
          walk = null // sem o comando, o rodapé continua funcionando sozinho
        }
        stop()
        $.ui.invalidate('ui.render')
      })()
    }

    return next(e)
  })

  on('ui.render', { component: 'AbovePrompt' }, ($, e, next) => {
    const current = walk
    const { isWorking, hasSurvey, isCollapsed, maxRows, bodyColumns } = e.props

    if (e.surface !== 'terminal' || !isWorking || current === null) {
      stop()
      return next(e)
    }
    const scene = current.scenes.find(s => s.rows <= maxRows && s.columns <= bodyColumns)
    if (hasSurvey || isCollapsed || scene === undefined) {
      stop()
      return next(e)
    }

    const requestId = e.requestId
    if (playing !== scene) {
      stop()
      playing = scene
      frame = 0
      timer = $.clock.every(current.ms, async () => {
        frame = (frame + 1) % scene.frames.length
        await $.ui.blit({ requestId, key: 'penpen', cells: scene.frames[frame] ?? '' })
      })
    }

    const { Raster } = $.ui.resolve(e)

    return (
      <Raster
        key="penpen"
        columns={scene.columns}
        rows={scene.rows}
        cells={scene.frames[frame] ?? ''}
      />
    )
  })
}
