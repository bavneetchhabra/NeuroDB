import { useLayoutEffect, useRef, useState } from 'react'

// Red and green encode the horizontal and vertical source offsets.
// Sample toward the centre, then bend more sharply through the outer rim.
function displacement(size: number) {
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = size
  const context = canvas.getContext('2d')
  if (!context) return ''
  const pixels = context.createImageData(size, size)
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const u = (2 * x + 1) / size - 1,
        v = (2 * y + 1) / size - 1
      const r = Math.min(1, Math.hypot(u, v))
      const bend = 255 * (0.3 - 0.12 * r * r + 0.29 * r ** 12)
      const index = (y * size + x) * 4
      pixels.data[index] = 127.5 - u * bend
      pixels.data[index + 1] = 127.5 - v * bend
      pixels.data[index + 3] = 255
    }
  }
  context.putImageData(pixels, 0, 0)
  return canvas.toDataURL()
}

export function Lens() {
  const lens = useRef<HTMLButtonElement>(null)
  const drag = useRef<{ id: number; x: number; y: number } | null>(null)
  const [filter, setFilter] = useState({ size: 0, map: '' })

  function position(x?: number, y?: number) {
    const node = lens.current!
    const hero = node.parentElement!
    const radius = node.offsetWidth / 2
    const heading = hero.querySelector('h1')!
    const top = heading.getBoundingClientRect().top - hero.getBoundingClientRect().top
    const maxY =
      hero.querySelector('.actions')!.getBoundingClientRect().top -
      hero.getBoundingClientRect().top -
      radius -
      6
    const narrow = hero.clientWidth < 1200
    node.classList.toggle('moved', x !== undefined)
    const cx =
      x ?? (narrow ? hero.clientWidth * 0.79 : hero.clientWidth / 2 + heading.offsetWidth * 0.26)
    const cy = y ?? (narrow ? top - radius - 99 : top - 6)
    node.style.left = Math.max(radius + 4, Math.min(hero.clientWidth - radius - 4, cx)) + 'px'
    node.style.top = Math.max(radius + 83, Math.min(maxY, cy)) + 'px'
  }

  useLayoutEffect(() => {
    const node = lens.current!
    const observer = new ResizeObserver(() => {
      position()
      const size = node.offsetWidth
      const supported =
        CSS.supports('backdrop-filter', 'url("#bend")') &&
        'SVGFEDisplacementMapElement' in window &&
        'chrome' in window
      if (supported)
        setFilter((current) => (current.size === size ? current : { size, map: displacement(size) }))
    })
    observer.observe(node.parentElement!)
    observer.observe(node.parentElement!.querySelector('h1')!)
    return () => observer.disconnect()
  }, [])

  return (
    <>
      <svg width="0" height="0" aria-hidden="true" style={{ position: 'absolute' }}>
        <defs>
          <filter id="bend" colorInterpolationFilters="sRGB" x="0" y="0" width="100%" height="100%">
            {filter.map && (
              <feImage href={filter.map} width={filter.size} height={filter.size} result="field" />
            )}
            <feDisplacementMap
              in="SourceGraphic"
              in2="field"
              scale={filter.size / 2}
              xChannelSelector="R"
              yChannelSelector="G"
            />
          </filter>
        </defs>
      </svg>
      <button
        ref={lens}
        className={'lens ' + (filter.map ? 'optical' : 'frosted')}
        aria-label="Move lens with arrow keys. Press Home or Enter to reset."
        onPointerDown={(e) => {
          if (!e.isPrimary || e.button !== 0) return
          const n = e.currentTarget
          n.setPointerCapture(e.pointerId)
          drag.current = { id: e.pointerId, x: e.clientX - n.offsetLeft, y: e.clientY - n.offsetTop }
        }}
        onPointerMove={(e) => {
          const d = drag.current
          if (d && d.id === e.pointerId) position(e.clientX - d.x, e.clientY - d.y)
        }}
        onLostPointerCapture={() => (drag.current = null)}
        onDoubleClick={() => position()}
        onClick={(e) => {
          if (e.detail === 0) position()
        }}
        onKeyDown={(e) => {
          const steps: Record<string, number[]> = {
            ArrowLeft: [-1, 0],
            ArrowRight: [1, 0],
            ArrowDown: [0, 1],
            ArrowUp: [0, -1],
          }
          if (e.key === 'Home') {
            e.preventDefault()
            position()
            return
          }
          if (!steps[e.key]) return
          e.preventDefault()
          const [x, y] = steps[e.key],
            step = e.shiftKey ? 36 : 12
          position(e.currentTarget.offsetLeft + x * step, e.currentTarget.offsetTop + y * step)
        }}
      >
        <span aria-hidden="true">← drag me →</span>
      </button>
    </>
  )
}
