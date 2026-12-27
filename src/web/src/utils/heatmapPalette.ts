export type HeatmapPalette = readonly [string, string, string, string, string]

export const EMPTY_HEATMAP_CELL_COLOR = '#eef2f7'
export const DEFAULT_HEATMAP_PALETTE: HeatmapPalette = [
  EMPTY_HEATMAP_CELL_COLOR,
  '#dbeafe',
  '#93c5fd',
  '#3b82f6',
  '#1d4ed8',
]

export const DEFAULT_HEATMAP_LOW_COLOR = '#dbeafe'
export const DEFAULT_HEATMAP_HIGH_COLOR = '#1d4ed8'

const HEX_COLOR_PATTERN = /^#[0-9a-fA-F]{6}$/
const ACTIVE_PALETTE_TICKS = [0, 1 / 3, 2 / 3, 1] as const

type RgbChannels = readonly [red: number, green: number, blue: number]

function parseHexColor(color: string): RgbChannels | null {
  if (!HEX_COLOR_PATTERN.test(color)) {
    return null
  }

  return [
    Number.parseInt(color.slice(1, 3), 16),
    Number.parseInt(color.slice(3, 5), 16),
    Number.parseInt(color.slice(5, 7), 16),
  ]
}

function formatHexColor([red, green, blue]: RgbChannels): string {
  return `#${[red, green, blue]
    .map((channel) => Math.round(channel).toString(16).padStart(2, '0'))
    .join('')}`
}

function interpolateChannel(start: number, end: number, t: number): number {
  return start + (end - start) * t
}

export function isValidHeatmapHexColor(color: string): boolean {
  return HEX_COLOR_PATTERN.test(color)
}

export function buildHeatmapPalette(
  lowColor: string | null,
  highColor: string | null,
): HeatmapPalette {
  if (lowColor === null || highColor === null) {
    return DEFAULT_HEATMAP_PALETTE
  }

  const lowRgb = parseHexColor(lowColor)
  const highRgb = parseHexColor(highColor)
  if (!lowRgb || !highRgb) {
    return DEFAULT_HEATMAP_PALETTE
  }

  return [
    EMPTY_HEATMAP_CELL_COLOR,
    ...ACTIVE_PALETTE_TICKS.map(
      (t) =>
        formatHexColor([
          interpolateChannel(lowRgb[0], highRgb[0], t),
          interpolateChannel(lowRgb[1], highRgb[1], t),
          interpolateChannel(lowRgb[2], highRgb[2], t),
        ]),
    ),
  ] as [string, string, string, string, string]
}
