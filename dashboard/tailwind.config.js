/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        terminal: {
          bg: '#0B0F17',
          card: '#111827',
          cardHover: '#161F30',
          border: '#1F2937',
          borderSubtle: '#192231',
          accent: '#3B82F6',
          positive: '#10B981',
          negative: '#EF4444',
          warning: '#F59E0B',
          muted: '#9CA3AF',
        }
      },
      fontFamily: {
        mono: ['JetBrains Mono', 'Roboto Mono', 'ui-monospace', 'monospace'],
        sans: ['Inter', '-apple-system', 'BlinkMacSystemFont', 'sans-serif'],
      }
    },
  },
  plugins: [],
}
