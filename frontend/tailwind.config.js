/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: { sans: ['Inter', 'Noto Sans Devanagari', 'system-ui', 'sans-serif'] },
      colors: {
        fire: { 50: '#FFF1F0', 100: '#FFE0DD', 200: '#FFC2BC', 300: '#FF968B', 400: '#F7604F', 500: '#E53935', 600: '#C62828', 700: '#A51D1D', 800: '#7F1717', 900: '#5C1111' },
        saffron: { 50: '#FFF8E6', 100: '#FFEDBF', 200: '#FFDB80', 300: '#FFC940', 400: '#FBB21A', 500: '#F59E0B', 600: '#D97F06', 700: '#B45F09' },
        navy: { 50: '#EEF2FA', 100: '#D9E2F3', 200: '#B3C4E6', 400: '#4F6FB3', 500: '#2E4C94', 600: '#1E3A8A', 700: '#172E6E', 800: '#112252', 900: '#0B1636' },
        coast: { 50: '#E8F7F5', 100: '#C6EDE8', 300: '#5FC8BB', 500: '#14A090', 600: '#0F766E', 700: '#0B5C56' },
        cream: '#FFFAF5',
      },
      boxShadow: { card: '0 1px 2px rgba(17,34,82,.06), 0 4px 16px rgba(17,34,82,.06)' },
    },
  },
  plugins: [],
}
