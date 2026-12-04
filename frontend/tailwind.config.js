/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: 'var(--bg)',
        elevated: 'var(--bg-elevated)',
        orange: 'var(--orange)',
        amber: 'var(--amber)',
        emerald: 'var(--emerald)',
        muted: 'var(--muted)',
      },
      fontFamily: { sans: ['Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'] },
    },
  },
  plugins: [],
}
