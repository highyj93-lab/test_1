// 누르면 그 자리에서 네온 물결이 한 번 퍼지고 1초 안에 사라짐.
// 시안 링 + 바깥쪽 마젠타 잔광, 링이 지나가는 곳은 배경이 살짝 일렁임.
// 마우스를 올려두면 커서 주변에 아주 옅은 보랏빛이 따라다님.
import { clamp, exp, length, min, normalize, picture, pointers, scene, shader, size, still, vec2, vec3, vec4 } from 'claude-code/shader'

export default shader({
  fps: 60,
  passes: [
    picture(p => {
      let offset = vec2(0)
      let glow = vec3(0)

      for (const q of pointers) {
        const d = vec2(p.point - q.at)
        const dist = length(d)

        if (q.down > 0.5) {
          const t = clamp(q.age / 0.9, 0, 1)
          const ease = 1 - (1 - t) * (1 - t)
          const r = 24 + 460 * ease
          const fade = (1 - t) * (1 - t) * (1 - still)
          const core = exp(-((dist - r) * (dist - r)) / 70)
          const trail = exp(-((dist - r + 14) * (dist - r + 14)) / 220)
          glow = vec3(glow + vec3(0.0, 0.9, 1.0) * core * fade * 0.85 + vec3(1.0, 0.24, 0.55) * trail * fade * 0.45)
          offset = vec2(offset + normalize(d + 0.001) * core * fade * 5)
        } else {
          const halo = exp(-(dist * dist) / 52000) * (1 - min(q.gone, 1))
          glow = vec3(glow + vec3(0.5, 0.3, 1.0) * halo * 0.07)
        }
      }

      const base = scene.sample(p.uv - offset / size)
      return vec4(base.rgb + glow, 1)
    }),
  ],
})
