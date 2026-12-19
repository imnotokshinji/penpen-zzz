import type { Register } from 'claude-code'

// Os quadros antes de loopStart são a chegada; os de loopStart a loopEnd se repetem
// enquanto o Claude pensa; os demais são a comemoração, quando a resposta chega.
type Scene = {
  columns: number
  rows: number
  loopStart: number
  loopEnd: number
  order: number[] // qual quadro mostrar em cada instante
  frames: string[] // sem repetição
}
type Walk = { ms: number; scenes: Scene[] } // da cena mais larga para a mais estreita

// O desenho vem do comando `penpen`; o mod só exibe os quadros.
export const register: Register = on => {
  let walk: Walk | null = null
  let playing: Scene | null = null
  let isEnding = false
  let frame = 0
  let timer: { cancel: () => void } | null = null

  const stop = () => {
    timer?.cancel()
    timer = null
    playing = null
    isEnding = false
  }

  // Só comemora se já estava fuçando a geladeira.
  const finish = () => {
    if (playing === null || isEnding) {
      return
    }
    if (frame < playing.loopStart) {
      stop()
      return
    }
    isEnding = true
    frame = playing.loopEnd
  }

  on('turn.start', async ($, e, next) => {
    if (e.agentId === undefined) {
      stop()
      walk = null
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
        $.ui.invalidate('ui.render')
      })()
    }

    return next(e)
  })

  on('turn.complete', ($, e, next) => {
    if (e.agentId === undefined) {
      if (e.reason === 'answer') {
        finish()
      } else {
        stop() // interrompido ou com erro: não achou nada
      }
      $.ui.invalidate('ui.render')
    }

    return next(e)
  })

  on('ui.render', { component: 'AbovePrompt' }, ($, e, next) => {
    const { isWorking, hasSurvey, isCollapsed, maxRows, bodyColumns } = e.props

    if (!isWorking) {
      finish()
    }
    const scene =
      e.surface === 'terminal' && !hasSurvey && !isCollapsed && (isWorking || isEnding)
        ? walk?.scenes.find(s => s.rows <= maxRows && s.columns <= bodyColumns)
        : undefined
    if (walk === null || scene === undefined || (isEnding && playing !== scene)) {
      stop()
      return next(e)
    }

    const requestId = e.requestId
    if (playing !== scene) {
      stop()
      playing = scene
      frame = 0
      timer = $.clock.every(walk.ms, async () => {
        frame += 1
        if (!isEnding && frame >= scene.loopEnd) {
          frame = scene.loopStart
        }
        const cells = scene.frames[scene.order[frame] ?? -1]
        if (cells === undefined) {
          stop()
          $.ui.invalidate('ui.render')
          return
        }
        await $.ui.blit({ requestId, key: 'penpen', cells })
      })
    }

    const { Raster } = $.ui.resolve(e)

    return (
      <Raster
        key="penpen"
        columns={scene.columns}
        rows={scene.rows}
        cells={scene.frames[scene.order[frame] ?? -1] ?? ''}
      />
    )
  })
}
