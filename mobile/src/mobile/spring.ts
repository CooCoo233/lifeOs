import { onScopeDispose, ref, watch, type Ref } from 'vue'

export interface Edges { left: number; right: number }

/**
 * 双弹簧：朝目标方向的前缘先到，后缘跟上，途中横向拉长。
 * 减少动态效果时直接落到目标位置。
 */
export function useEdgeSpring(target: Ref<Edges | null>, reduced: Ref<boolean>) {
  const left = ref(0)
  const right = ref(0)
  const settled = ref(true)
  let velocityLeft = 0
  let velocityRight = 0
  let frame = 0
  let previous = 0
  let primed = false

  function stop() {
    if (frame) cancelAnimationFrame(frame)
    frame = 0
    previous = 0
  }

  function snap(edges: Edges) {
    stop()
    left.value = edges.left
    right.value = edges.right
    velocityLeft = 0
    velocityRight = 0
    settled.value = true
    primed = true
  }

  function step(now: number) {
    frame = 0
    const edges = target.value
    if (!edges) return
    if (reduced.value || !primed) {
      snap(edges)
      return
    }
    const dt = Math.min(0.032, previous ? (now - previous) / 1000 : 0.016)
    previous = now
    const goRight = edges.left + edges.right >= left.value + right.value
    /* 前缘快、后缘慢保留拉伸感；整体约 0.3s 落定（真机反馈旧参数约 1s 太拖） */
    ;[left.value, velocityLeft] = damp(left.value, velocityLeft, edges.left, dt, goRight ? 420 : 860, goRight ? 39 : 48)
    ;[right.value, velocityRight] = damp(right.value, velocityRight, edges.right, dt, goRight ? 860 : 420, goRight ? 48 : 39)
    const close = Math.abs(left.value - edges.left) < 1.2 && Math.abs(right.value - edges.right) < 1.2
      && Math.abs(velocityLeft) < 40 && Math.abs(velocityRight) < 40
    if (close) {
      snap(edges)
      return
    }
    settled.value = false
    frame = requestAnimationFrame(step)
  }

  function kick() {
    const edges = target.value
    if (!edges) return
    if (reduced.value || !primed) {
      snap(edges)
      return
    }
    settled.value = false
    if (!frame) {
      previous = 0
      frame = requestAnimationFrame(step)
    }
  }

  watch(target, kick, { immediate: true })
  watch(reduced, (value) => { if (value && target.value) snap(target.value) })
  onScopeDispose(stop)
  return { left, right, settled }
}

function damp(position: number, velocity: number, dest: number, dt: number, stiffness: number, damping: number): [number, number] {
  const acceleration = (dest - position) * stiffness - velocity * damping
  const nextVelocity = velocity + acceleration * dt
  return [position + nextVelocity * dt, nextVelocity]
}
