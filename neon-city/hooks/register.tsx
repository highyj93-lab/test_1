import type { Register, ThemeMessageRule, ThemeSetArgs } from 'claude-code'

import { makeColors } from './make-colors.js'
import { SCENE } from './scene.js'

// 사이버펑크: 짙은 남보라 바탕, 네온 시안/마젠타 강조, 레트로 태양이 지는 네온 도시 배경.
// 글자는 순백 대신 살짝 보랏빛 도는 밝은 회색이라 눈부심은 덜함.
const { theme, problems } = makeColors({
  label: 'Neon city',
  only: 'dark',
  roles: { accent: '#00e5ff', danger: '#ff3d81', success: '#39ff9f', warning: '#ffd23f', pro: '#c86bff' },
  dark: {
    gray: {
      anchors: {
        'surface-0': '#0b0916',
        'surface-1': '#110e20',
        'surface-2': '#161229',
        'surface-3': '#1b1631',
        'text-primary': '#e4e1f5',
        'text-secondary': '#bab4d8',
        'text-muted': '#9a93bf',
      },
    },
  },
  codeTheme: { dark: 'synthwave-84' },
})

const SCENE_NAME = 'neon-city'

const BASE: ThemeSetArgs = {
  colors: theme,
  backdrop: { scene: SCENE_NAME, glass: { blur: 18, tint: '#0b0916', opacity: 0.72 } },
}

// 메시지 상자: 각진 모서리, 얇은 네온 테두리와 은은한 글로우
const panel: ThemeMessageRule = { radius: 3, borderWidth: 1, paddingX: 14, paddingY: 10 }

const LOOK: ThemeSetArgs = {
  ...BASE,
  style: {
    Heading: { color: '#00e5ff', fontFamily: ['mono'], letterSpacing: 1 },
    UserMessage: {
      ...panel,
      color: '#e4e1f5',
      backgroundColor: '#1a1233f2',
      borderColor: '#ff3d81',
      shadow: { x: 0, y: 0, blur: 14, color: '#ff3d8155' },
    },
    AssistantMessage: {
      ...panel,
      color: '#e4e1f5',
      backgroundColor: '#0e0c1df2',
      borderColor: '#00e5ff66',
      shadow: { x: 0, y: 0, blur: 12, color: '#00e5ff26' },
    },
    ToolUse: { color: '#bab4d8', fontFamily: ['code'], backgroundColor: '#0b0916ee', borderColor: '#c86bff55', borderWidth: 1, radius: 2, paddingX: 8 },
  },
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    const unpainted = problems.find(line => line.startsWith("Desktop won't paint"))

    if (unpainted !== undefined) {
      $.ui.toast(unpainted)
    }
    let set
    try {
      set = await $.theme.set(LOOK)
    } catch (error) {
      // style 를 받지 않는 빌드 등: 메시지 스타일 없이 색과 배경만
      $.ui.log(String(error))
      set = await $.theme.set(BASE)
    }
    if (!set.isDrawn) {
      $.ui.status(set.reason)
    }

    return next(e)
  })

  on('ui.render', { component: 'Backdrop' }, ($, e, next) => {
    if ((e.surface !== 'desktop' && e.surface !== 'mobile') || e.props.scene !== SCENE_NAME) {
      return next(e)
    }
    const { Shader, Svg } = $.ui.resolve(e)

    // 데스크톱은 GPU 셰이더로 누를 때 네온 물결, 그 밖(모바일, 동작 줄이기)은 장면만
    return (
      <Shader module="./ripple.ts">
        <Svg source={SCENE} alt="Retro neon city at night: a striped sunset over a glowing grid, towers and rain" isInteractive />
      </Shader>
    )
  })
}
