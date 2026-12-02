import { expect, type Locator } from '@playwright/test'

// Sample what Chromium actually draws, starting on the native submit event.
export async function watchFieldMotion(element: Locator, fields: Locator[], trigger: 'submit' | 'click' = 'submit') {
  const ids = await Promise.all(fields.map(async field => {
    const id = await field.getAttribute('id')
    expect(id).toBeTruthy()
    return id!
  }))
  await element.evaluate((root, { ids, trigger }) => {
    const inputs = ids.map(id => document.getElementById(id)!)
    delete root.dataset.motionSamples
    const positions = () => inputs.map(input => input.getBoundingClientRect().left - root.getBoundingClientRect().left)
    root.addEventListener(trigger, () => {
      const start = performance.now()
      const initial = positions()
      const frames: Array<{ time: number; offsets: number[] }> = []
      const durations = inputs.map(() => new Set<number>())
      const animations = inputs.map(() => new Set<Animation>())
      const finished = inputs.map(() => false)
      const inputStayedMounted = inputs.map(() => true)
      function sample() {
        frames.push({ time: Math.round(performance.now() - start), offsets: positions().map((x, i) => x - initial[i]!) })
        inputs.forEach((input, i) => {
          inputStayedMounted[i] = inputStayedMounted[i]! && input.isConnected && document.getElementById(ids[i]!) === input
          for (let node = input; node && node !== root; node = node.parentElement!) {
            for (const animation of node.getAnimations()) {
              if (animation.effect instanceof KeyframeEffect && animation.effect.getKeyframes().some(frame => 'transform' in frame)) {
                const duration = animation.effect.getTiming().duration
                if (typeof duration === 'number') durations[i]!.add(duration)
                if (animations[i]!.has(animation)) continue
                animations[i]!.add(animation)
                if (animation.playState === 'finished') finished[i] = true
                else animation.addEventListener('finish', () => { finished[i] = true }, { once: true })
              }
            }
          }
        })
        if (performance.now() - start < 300) requestAnimationFrame(sample)
        else root.dataset.motionSamples = JSON.stringify({
          frames, durations: durations.map(values => [...values]), finished, inputStayedMounted,
          browser: navigator.userAgent, visibility: document.visibilityState,
        })
      }
      requestAnimationFrame(sample)
    }, { once: true, capture: true })
  }, { ids, trigger })
  return async () => {
    await expect(element).toHaveAttribute('data-motion-samples', /frames/)
    return JSON.parse((await element.getAttribute('data-motion-samples'))!) as {
      frames: Array<{ time: number; offsets: number[] }>; durations: number[][]
      finished: boolean[]; inputStayedMounted: boolean[]; browser: string; visibility: DocumentVisibilityState
    }
  }
}
