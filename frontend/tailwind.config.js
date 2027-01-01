/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        ide: {
          bg: '#0B1020',
          panel: '#10172A',
          card: '#131C31',
          border: '#1E293B',
          hover: '#1A2642',
          muted: '#8B9BB4',
          text: '#E2E8F0',
        },
        rust: {
          DEFAULT: '#F97316',
          dim: '#EA580C',
        },
        cyan: {
          accent: '#22D3EE',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['"JetBrains Mono"', '"Fira Code"', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
    },
  },
  plugins: [],
}
